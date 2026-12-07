"""Batch pipeline orchestrator (AD-1): ingest -> canonicalize -> validate -> score.

Runs entirely on the write path (Render Cron Job, AD-13); the daily run also
keeps the Supabase free-tier DB from auto-pausing. `run_issuer` is pure w.r.t.
data source (takes an already-fetched payload), so it is fully testable against
fixtures. `main` performs the live universe run and is gated behind the standing
"ask before live fetch" decision — not exercised by the test suite.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import select

from app.models import Filing, RawFact
from brands.impairment import materialize_brand_impairments
from brands.store import DISCLOSURE_FORMULA_VERSION, materialize_brand_carrying_values
from segments.kinds import materialize_segment_kind
from segments.store import materialize_segment_payloads
from canonicalization.canonicalize import canonicalize_issuer
from canonicalization.mappings import MAPPING_VERSION, seed_concept_mappings
from canonicalization.taxonomies import FINANCIAL_TAXONOMIES, is_amendment, supersedes
from ingestion.company_facts import ParsedFact, parse_company_facts
from ingestion.inline_xbrl import parse_instance
from raw_store.fx_rates import upsert_fx_rate
from raw_store.market_prices import get_fye_close, upsert_fye_close
from ingestion.submissions import FilingDocument, parse_submissions
from raw_store.repository import apply_filing_documents, persist_company_facts, persist_inline_facts
from scoring.facts import load_facts
from scoring.runner import score_altman, score_beneish, score_piotroski, score_sloan
from validation.checks import run_validation
from valuation.store import materialize_reverse_dcf


def _primary_filing_per_year(filings) -> dict:
    """One filing per fiscal year, preferring the original annual filing over any
    amendment — a narrow amendment often doesn't restate the full financial
    statements, so its own fiscal_year_end can be less reliable than the
    original filing's (confirmed live 2026-07-23: CP's 10-K/A rows are
    consistently dated to the amendment's own filing date). Mirrors AD-3's
    existing as-originally-filed-over-restated-comparative principle. Works
    for either ParsedFiling (dataclass) or Filing (DB model) rows — both
    expose .fiscal_year/.form_type. Regime-agnostic via
    canonicalization.taxonomies.supersedes (10-K/A -> 10-K, 40-F/A -> 40-F).

    Keyed the way canonical facts are (Ops 35): an ORIGINAL by the year of its
    fiscal year end, because a canonical fact's fiscal_year is its period_end.year
    and scoring looks filings up by that year. EDGAR's `fy` label is wrong on some
    originals (NVDA's FY2011 10-K is labelled 2010, the same as its FY2010 10-K), so
    keying by it dropped one filing per collision and that year never got a
    year-end price. An AMENDMENT keeps the label: its stored year end is its own
    filing date (CP's 10-K/As), which would move it into the next year. It fills a
    year only when no original claims it."""
    values = list(filings.values() if isinstance(filings, dict) else filings)
    by_year: dict = {}
    for f in values:
        if is_amendment(f.form_type):
            continue
        year = _year_end_year(f.fiscal_year_end)
        existing = by_year.get(year)
        if existing is None or supersedes(f.form_type, existing.form_type):
            by_year[year] = f
    for f in values:
        if is_amendment(f.form_type):
            by_year.setdefault(f.fiscal_year, f)
    return by_year


def _year_end_year(fiscal_year_end) -> int:
    """ParsedFiling carries an ISO string, Filing a date."""
    if isinstance(fiscal_year_end, str):
        return date.fromisoformat(fiscal_year_end).year
    return fiscal_year_end.year


async def scoreable_years(session: AsyncSession, issuer_cik: str) -> list[int]:
    """Fiscal years that have a prior year present (needed for year-over-year signals)."""
    facts = await load_facts(session, issuer_cik, mapping_version=MAPPING_VERSION)
    years = facts.fiscal_years()
    return sorted(y for y in years if (y - 1) in years)


async def score_issuer(session: AsyncSession, issuer_cik: str) -> tuple[list[int], dict[str, list[int]]]:
    """Score every scoreable year for all four models, from what the store holds.

    The ONE scoring loop: the nightly pipeline calls it after ingesting, and
    `make rescore` calls it with no ingestion at all (Ops 13), so the two cannot
    disagree about which years or models get scored. Altman runs only for a year
    with a primary filing and a stored fiscal-year-end close (AD-11/AD-14).
    """
    all_filings = (await session.execute(select(Filing).where(Filing.issuer_cik == issuer_cik))).scalars().all()
    filings = _primary_filing_per_year(all_filings)
    years = await scoreable_years(session, issuer_cik)
    scored: dict[str, list[int]] = {"piotroski": [], "sloan": [], "beneish": [], "altman": []}
    for year in years:
        await score_piotroski(session, issuer_cik, year)
        scored["piotroski"].append(year)
        await score_sloan(session, issuer_cik, year)
        scored["sloan"].append(year)
        await score_beneish(session, issuer_cik, year)
        scored["beneish"].append(year)
        filing = filings.get(year)
        if filing is not None and await get_fye_close(session, issuer_cik, filing.fiscal_year_end):
            await score_altman(session, issuer_cik, year)
            scored["altman"].append(year)
    return years, scored


async def run_issuer(
    session: AsyncSession,
    payload: dict,
    *,
    ticker: str,
    sector: str | None = None,
    is_financial_sector: bool = False,
    is_capital_intensive: bool = False,
    fye_prices: dict[int, tuple[date, float]] | None = None,
    fx_rates: dict[int, tuple[date, float]] | None = None,
    reporting_currency: str | None = None,
    inline_facts: list[ParsedFact] | None = None,
    inline_accession_number: str | None = None,
    inline_filings: list[tuple[str, list[ParsedFact]]] | None = None,
    filing_documents: dict[str, FilingDocument] | None = None,
) -> dict:
    """Full write-path pipeline for one issuer from a Company Facts payload.

    `fye_prices` maps fiscal_year -> `(observed_date, close)` from Tiingo, where
    `observed_date` is the trading day the quote actually came from and NEVER the
    fiscal-year-end; when present for a year, Altman is also scored for that year
    (AD-11/AD-14). `fx_rates` has the analogous dated tuple for the
    USD/`reporting_currency` rate and is only needed for filers that
    report in a non-USD currency (e.g. CP reports in CAD) — see AD-11's currency
    fix (2026-07-23): Tiingo's price is always USD, so a non-USD filer's Altman
    X4 needs this conversion or it would silently divide mismatched currencies.

    `inline_facts` is the backwards-compatible single-filing form of the
    optional dimensional population. `inline_filings` carries one population
    per original US-GAAP annual filing, which is required for per-era member
    aliases and historical member trajectories. They are persisted before
    canonicalization so the same write-path run sees the complete raw store;
    each accession is explicit because a fact's content hash deliberately does
    not include it.
    """
    parsed = parse_company_facts(payload)
    await persist_company_facts(
        session,
        parsed,
        ticker=ticker,
        sector=sector,
        is_financial_sector=is_financial_sector,
        is_capital_intensive=is_capital_intensive,
    )
    if inline_filings is not None and (inline_facts is not None or inline_accession_number is not None):
        raise ValueError("inline_filings cannot be combined with inline_facts")
    if inline_filings is None and inline_facts is not None:
        if inline_accession_number is None:
            raise ValueError("inline_accession_number is required when inline_facts are supplied")
        inline_filings = [(inline_accession_number, inline_facts)]
    for accession_number, facts in inline_filings or []:
        await persist_inline_facts(session, facts, accession_number=accession_number)
    # Each filing's main document (Ops 18a): applied right after the filings exist, so a
    # filing first seen in this run gets its document in the same run. None = not fetched.
    documents = (
        await apply_filing_documents(session, parsed.cik, filing_documents)
        if filing_documents is not None
        else None
    )
    await seed_concept_mappings(session)
    await canonicalize_issuer(session, parsed.cik)

    # Validate stage (AD-17): accounting-identity checks over the canonical facts,
    # between canonicalize and score per the spine's stage order. Advisory only —
    # a violation writes a needs_review data_quality_issues row that the read API
    # surfaces (FR-8); it never blocks scoring, because a single bad identity for
    # one year should not suppress every other year's valid scores.
    validation = await run_validation(session, parsed.cik)

    # Persist any provided FYE market prices at the date they were OBSERVED.
    #
    # The (date, value) pair is now required. It used to be optional — a bare float
    # dated the observation to the filer's fiscal-year-end — and that fallback was
    # the entire mechanism behind the weekend-dated rows: six of seven filers ended
    # a year on a Saturday or Sunday and so carried quotes on days the market was
    # shut. Nothing tested the bare form and live ingestion had already stopped
    # using it, so it is removed rather than left as a documented way to
    # reintroduce the defect. `upsert_*` now refuses a weekend date outright.
    fye_prices = fye_prices or {}
    all_filings = (await session.execute(select(Filing).where(Filing.issuer_cik == parsed.cik))).scalars().all()
    filings = _primary_filing_per_year(all_filings)
    for fy, (price_date, close) in fye_prices.items():
        if fy in filings:
            await upsert_fye_close(
                session, issuer_cik=parsed.cik, price_date=price_date, close_price=close
            )

    if reporting_currency and reporting_currency != "USD":
        for fy, (rate_date, rate) in (fx_rates or {}).items():
            if fy in filings:
                await upsert_fx_rate(
                    session,
                    currency_pair=f"USD{reporting_currency}",
                    rate_date=rate_date,
                    rate=rate,
                )

    years, scored = await score_issuer(session, parsed.cik)

    # Reverse DCF (AD-1). Runs AFTER scoring because it reads the same canonical
    # facts and the market/FX rows persisted above — and because it belongs on the
    # write path at all: it was previously solved on every page load, 35 sensitivity
    # cells at a time, which is the computation AD-1 forbids a read from triggering.
    # Upserts, so the daily cron leaves exactly one row.
    reverse_dcf_year = await materialize_reverse_dcf(
        session, parsed.cik, is_capital_intensive=is_capital_intensive
    )

    # Per-brand carrying value (Story 13.4c, AD-1). Reads only the member store
    # canonicalization just wrote; a filer with no brand members writes nothing.
    brands = await materialize_brand_carrying_values(session, parsed.cik)
    # Impairment at the level the filing supports (Story 13.4d). AFTER carrying
    # value: its row set is the brand-years that stage just wrote.
    brand_impairments = await materialize_brand_impairments(session, parsed.cik)
    # CPB's 10%-or-less disclosure, as the filer's own statement (Story 13.4e): the
    # same stage under its own spec, figure and stale-delete scope.
    brand_disclosures = await materialize_brand_carrying_values(
        session, parsed.cik, formula_version=DISCLOSURE_FORMULA_VERSION
    )
    # Per-segment payloads (Story 13.5b): the filed segment rows canonicalization
    # just wrote, keyed per segment. A filer with no declared segments writes nothing.
    segments = await materialize_segment_payloads(session, parsed.cik)
    # What this filer's "segment" means (Story 13.5c). EVERY issuer gets a row.
    segment_kind = await materialize_segment_kind(session, parsed.cik)

    await session.commit()
    return {
        "cik": parsed.cik,
        "ticker": ticker,
        "scored_years": years,
        "scored": scored,
        "validation": validation,
        "reverse_dcf_year": reverse_dcf_year,
        "brands": brands,
        "brand_impairments": brand_impairments,
        "brand_disclosures": brand_disclosures,
        "segments": segments,
        "segment_kind": segment_kind,
        "documents": documents,
    }


async def _filing_documents_for(cik: str, ticker: str, fetch=None) -> dict[str, FilingDocument] | None:
    """Each filing's main document from EDGAR submissions (Ops 18a), or None.

    Never raises: like the Inline XBRL fetch, a failure here must not block the filer's
    primary ingestion. None (not {}) so run_issuer skips the write entirely and leaves
    any documents already stored untouched. `fetch` is injectable for tests."""
    if fetch is None:
        from ingestion.edgar import fetch_submissions as fetch
    try:
        return parse_submissions(await fetch(cik))
    except Exception as exc:  # noqa: BLE001 — primary ingestion still proceeds
        print(f"WARN {ticker}: submissions fetch skipped: {exc}")
        return None


async def _fye_prices_for(payload: dict, ticker: str) -> dict[int, tuple[date, float]]:
    """Fetch Tiingo EOD prices covering every filed fiscal-year-end and resolve
    the FYE close per year (AD-11, AD-14). Returns {} — never raises — when
    TIINGO_API_KEY is unset, so Altman degrades to insufficient_data rather
    than blocking Piotroski/Beneish/Sloan for the whole company."""
    from datetime import timedelta

    from app.config import get_settings
    from ingestion.tiingo import fetch_eod_prices, select_fye_close

    if not get_settings().tiingo_api_key:
        print(f"  (no TIINGO_API_KEY — {ticker} Altman will show insufficient_data)")
        return {}

    parsed = parse_company_facts(payload)
    primary = _primary_filing_per_year(parsed.filings)
    fye_dates = sorted({f.fiscal_year_end for f in primary.values()})
    if not fye_dates:
        return {}
    from datetime import date as _date

    start = _date.fromisoformat(fye_dates[0]) - timedelta(days=10)
    end = _date.fromisoformat(fye_dates[-1])
    prices = await fetch_eod_prices(ticker, start, end)

    fye_prices: dict[int, tuple[date, float]] = {}
    for fy, f in primary.items():
        fye = _date.fromisoformat(f.fiscal_year_end)
        row = select_fye_close(prices, fye)
        if row is not None:
            fye_prices[fy] = (date.fromisoformat(row["date"][:10]), row["close"])
    return fye_prices


def _payload_reporting_currency(payload: dict) -> str | None:
    """The currency unit the issuer's own Assets fact is reported in (e.g. 'USD',
    'CAD') — confirmed live 2026-07-23 that this varies (CP reports entirely in
    CAD). None if no financial taxonomy carries Assets at all.

    READS EVERY FINANCIAL TAXONOMY, not just `us-gaap`. Both use the concept name
    `Assets`, but a 40-F/IFRS filer has no `us-gaap` block whatsoever, so the
    original us-gaap-only lookup returned None for all three IFRS filers and no FX
    rate was ever fetched for them (observed live 2026-08-05: CCJ, BCE and SU each
    reported `currency=None` while every one of their canonical facts carries
    `unit=CAD`).

    That was masked rather than harmless. `scoring/runner.py` derives the currency
    from the CANONICAL facts instead of the payload, so it correctly asked for a
    USDCAD rate and found one — but only because CP had already stored rates for
    the same Dec-31 fiscal-year ends. Remove CP from the universe, give an IFRS
    filer a non-Dec-31 year end, or build a database IFRS-first, and Altman's X4
    would silently divide a USD market cap by CAD liabilities, which is the exact
    failure AD-11's currency fix exists to prevent.

    Sorted for determinism: a payload carrying both taxonomies (a filer mid-
    transition) must not resolve its currency by set-iteration order.
    """
    facts = payload.get("facts", {})
    for taxonomy in sorted(FINANCIAL_TAXONOMIES):
        units = facts.get(taxonomy, {}).get("Assets", {}).get("units", {})
        for unit in units:
            return unit
    return None


async def _persisted_inline_accessions(session: AsyncSession, cik: str) -> frozenset[str]:
    """Accessions of this issuer whose Inline XBRL facts are already stored.

    Read before the network step so the fetch can skip them; see
    `_inline_facts_for`. Keyed on `source` rather than on mere filing existence,
    because every filing already has Company Facts rows.
    """
    return frozenset(
        (
            await session.execute(
                select(RawFact.accession_number)
                .join(Filing, Filing.accession_number == RawFact.accession_number)
                .where(Filing.issuer_cik == cik, RawFact.source == "inline_xbrl")
                .distinct()
            )
        ).scalars()
    )


async def _inline_facts_for(
    payload: dict,
    cik: str,
    *,
    already_ingested: frozenset[str] = frozenset(),
) -> list[tuple[str, list[ParsedFact]]] | None:
    """Fetch and parse each original US-GAAP annual filing's instance.

    Inline XBRL is an augmentation to the successful Company Facts fetch, not a
    reason to block that primary path. All originals are needed because member
    aliases are per-era: fetching only the newest instance silently loses the
    historical names and therefore the historical member facts. A failed
    filing is warned and omitted independently, so one bad instance does not
    hide the other eras or block the Company Facts path.

    `already_ingested` holds the accessions whose instance facts this database
    already carries, and they are NOT re-fetched. `pipeline/run.py` is a daily
    cron, an original filing's instance document is immutable, and
    `persist_inline_facts` is idempotent on `content_hash` — so without this the
    run re-downloads every historical instance every night to write zero rows.
    That is 72 multi-MB documents across the current universe, growing by one
    permanent nightly fetch per filing year, against a free public service.
    Correctness never depended on it; EDGAR fair-access and the cost ceiling do.

    An instance that parses to zero facts leaves no trace and is therefore
    re-fetched nightly. Left deliberately: tracking it would need a new table,
    and a real 10-K instance is never empty — a genuinely empty parse is a
    defect worth the repeated warning rather than something to memoize.
    """
    if "us-gaap" not in payload.get("facts", {}):
        return None  # Epic 13 is scoped to US-GAAP 10-K filers.

    from ingestion.edgar import fetch_instance_document

    parsed = parse_company_facts(payload)
    originals = sorted(
        (
            accession_number,
            filing,
        )
        for accession_number, filing in parsed.filings.items()
        # EXACT match — '10-K/A' must never match. An amendment's XBRL instance
        # carries only the amended portion (typically 12-13 KB, ~7 contexts),
        # which is visually indistinguishable from a failed download and makes a
        # filer look like it reports no segments or intangibles at all. The trap
        # bit twice in one session on 2026-09-08 (SHOP and CP). Do not "widen"
        # this to a prefix match to pick up amendments.
        if filing.form_type == "10-K" and accession_number not in already_ingested
    )
    results: list[tuple[str, list[ParsedFact]]] = []
    for accession_number, filing in originals:
        try:
            document = await fetch_instance_document(cik, accession_number)
            results.append(
                (
                    accession_number,
                    parse_instance(
                        document,
                        accession_number=accession_number,
                        fiscal_year=filing.fiscal_year,
                    ),
                )
            )
        except Exception as exc:  # noqa: BLE001 — one filing must not hide other eras
            print(f"WARN {cik}: Inline XBRL fetch skipped for {accession_number}: {exc}")
    return results


async def _fx_rates_for(payload: dict, reporting_currency: str | None) -> dict[int, tuple[date, float]]:
    """Fetch USD/{reporting_currency} rates covering every filed fiscal-year-end
    (AD-11 currency fix). Only Bank of Canada USD/CAD is supported; any other
    non-USD currency returns {} and Altman degrades to insufficient_data for
    that filer rather than silently mixing currencies."""
    if not reporting_currency or reporting_currency == "USD":
        return {}
    if reporting_currency != "CAD":
        print(f"  (no FX source for USD/{reporting_currency} — Altman X4 will show insufficient_data)")
        return {}

    from datetime import date as _date
    from datetime import timedelta

    from ingestion.fx import fetch_usd_cad_rates, select_rate_on_or_before

    parsed = parse_company_facts(payload)
    primary = _primary_filing_per_year(parsed.filings)
    fye_dates = sorted({f.fiscal_year_end for f in primary.values()})
    if not fye_dates:
        return {}

    start = _date.fromisoformat(fye_dates[0]) - timedelta(days=10)
    end = _date.fromisoformat(fye_dates[-1])
    rates = await fetch_usd_cad_rates(start, end)

    fx_rates: dict[int, tuple[date, float]] = {}
    for fy, f in primary.items():
        fye = _date.fromisoformat(f.fiscal_year_end)
        row = select_rate_on_or_before(rates, fye)
        if row is not None:
            fx_rates[fy] = (date.fromisoformat(row["date"]), row["rate"])
    return fx_rates


async def main(entries=None) -> None:  # pragma: no cover — live path, gated
    """Live universe run for the Render Cron Job. Requires network + EDGAR_CONTACT.

    `entries` defaults to the whole PHASE1_UNIVERSE. A trial passes candidates
    that are not in the universe yet (`scripts/trial_filers.py`), so the filers
    already in it are not re-fetched.

    Gated: performs live SEC EDGAR fetches. Only entries with a confirmed CIK run;
    others are reported as skipped so coverage gaps are explicit. Tiingo (AD-11)
    is fetched per company and passed through so Altman is scored wherever a
    market price resolves; if TIINGO_API_KEY is unset, everything else still
    scores and Altman degrades to insufficient_data rather than failing the run.
    """
    from app.db import get_sessionmaker
    from ingestion.edgar import fetch_company_facts
    from pipeline.universe import PHASE1_UNIVERSE

    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        raise RuntimeError("DATABASE_URL is not configured.")

    failed: list[str] = []
    for entry in PHASE1_UNIVERSE if entries is None else entries:
        if entry.cik is None:
            print(f"SKIP {entry.ticker}: CIK not yet confirmed against EDGAR")
            continue
        try:
            payload = await fetch_company_facts(entry.cik)
            fye_prices = await _fye_prices_for(payload, entry.ticker)
            reporting_currency = _payload_reporting_currency(payload)
            fx_rates = await _fx_rates_for(payload, reporting_currency)
            inline_filings = None
            if "us-gaap" in payload.get("facts", {}):
                try:
                    # Short read-only session, closed before the network step: a
                    # DB connection must not be held open across many multi-MB
                    # EDGAR fetches.
                    async with sessionmaker() as probe:
                        already_ingested = await _persisted_inline_accessions(probe, entry.cik)
                    inline_filings = await _inline_facts_for(
                        payload, entry.cik, already_ingested=already_ingested
                    )
                except Exception as exc:  # noqa: BLE001 — primary ingestion still proceeds
                    print(f"WARN {entry.ticker}: Inline XBRL fetch skipped: {exc}")
            filing_documents = await _filing_documents_for(entry.cik, entry.ticker)
            async with sessionmaker() as session:
                summary = await run_issuer(
                    session,
                    payload,
                    ticker=entry.ticker,
                    is_financial_sector=entry.is_financial_sector,
                    is_capital_intensive=entry.capital_intensive,
                    fye_prices=fye_prices,
                    fx_rates=fx_rates,
                    reporting_currency=reporting_currency,
                    inline_filings=inline_filings,
                    filing_documents=filing_documents,
                )
        except Exception as exc:  # noqa: BLE001 — one filer's failure must not stop the run
            # parse_company_facts can now fail closed (ValueError) rather than guess a
            # fiscal_year_end when no financial period ends on or before the filing date
            # (Story 12.2). Before this, nothing in this loop could raise for a data
            # shape problem — it always resolved SOME candidate, possibly a wrong one.
            # Failing loud is correct for the parser; silently orphaning every filer
            # AFTER the failing one in PHASE1_UNIVERSE for the whole night is not. Each
            # entry is isolated so one filer's bad data is visible without starving the
            # rest of the nightly run.
            print(f"FAIL {entry.ticker}: {exc}")
            failed.append(entry.ticker)
            continue
        v = summary["validation"]
        flagged = (
            f", validation: {v['issues_raised']} new / {v['issues_existing']} open"
            if v["issues_raised"] or v["issues_existing"]
            else ""
        )
        b = summary["brands"]
        branded = (
            f", brands: {b['written']} written / {b['removed']} removed"
            f" / {b['unresolved']} unresolved / {b['insufficient']} insufficient"
            if any(b.values())
            else ""
        )
        i = summary["brand_impairments"]
        impaired = (
            f", impairment: {i['written']} written / {i['removed']} removed"
            f" / {i['unresolved']} unresolved / {i['insufficient']} insufficient"
            if any(i.values())
            else ""
        )
        s = summary["segments"]
        segmented = (
            f", segments: {s['written']} written / {s['removed']} removed"
            f" / {s['insufficient']} insufficient"
            if any(s.values())
            else ""
        )
        print(
            f"OK {entry.ticker}: scored {summary['scored_years']} "
            f"(altman: {summary['scored']['altman']}){flagged}{branded}{impaired}{segmented}"
        )

    # Every filer still ran (one failure never starves the rest), but the run as a
    # whole must not report success: the scheduled GitHub Actions run is the only
    # place anyone sees this output, and a zero exit would mark it green.
    if failed:
        raise SystemExit(f"Pipeline finished with failures: {', '.join(failed)}")


def select_entries(universe, tickers: list[str]):
    """The universe entries for `tickers`, in universe order; all of them when empty.

    So a live run fetches exactly what was named (`make pipeline ARGS="NVDA SHOP"`).
    An unknown ticker stops the run before any fetch rather than being skipped.
    """
    if not tickers:
        return list(universe)
    wanted = {t.upper() for t in tickers}
    unknown = wanted - {e.ticker for e in universe}
    if unknown:
        raise SystemExit(f"Not in the universe: {', '.join(sorted(unknown))}")
    return [e for e in universe if e.ticker in wanted]


if __name__ == "__main__":  # pragma: no cover
    import sys

    from pipeline.universe import PHASE1_UNIVERSE

    asyncio.run(main(select_entries(PHASE1_UNIVERSE, sys.argv[1:])))

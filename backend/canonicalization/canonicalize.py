"""Deterministic canonical-fact selection (AD-2, AD-3).

For each (issuer, canonical_concept, fiscal_year), choose one raw_fact by the
ordered rules:
  1. as-originally-filed  (fact from the filing whose own reported period ends in
     the figure's year, from its statements, not EDGAR's `fy` label — see
     `_filing_period_years`) over a restated comparative carried in a later filing;
  1a. within that tier, a same-year amendment (10-K/A or 40-F/A) over the original
     it amends; competing amendments remain ambiguous;
  1b. in every tier, an amendment replaces the filing it amends for every year that
     filing carries, not only its own (D-33-1, Ops 33): that filing's candidates are
     dropped only for the same source concept, unit and exact period shown in the
     amendment. A fallback measurement does not restate a preferred concept.
     "The filing it amends" is the
     one original of the same form family and reporting period filed before it
     (`_amended_originals`); an amendment showing no figure (Part III) drops nothing;
  2. concept priority (when several source XBRL concepts map to one canonical
     concept — e.g. shares_outstanding's CommonStockSharesOutstanding-first,
     WeightedAverageNumberOfSharesOutstandingBasic-fallback chain — the lower
     priority number wins outright rather than being compared for ambiguity
     against a fundamentally different measurement);
  2a. with no original (every candidate a comparative), the earliest annual report
     showing the figure, by filing date (D-33-2, Ops 33). An amendment takes the date
     of the filing it amends. Never applies within the originally-filed tier;
  3. higher `decimals` precision;
  4. earliest `fetched_at` as a stable final tiebreak.
Ambiguity (distinct values tied through rule 2a — including a Company-Facts-vs-
Inline-XBRL conflict on the *same* source concept, AD-4) writes a
`data_quality_issues` row with status needs_review — never a defaulted guess
(AD-3). Canonical facts are derived, never mutated in place; a mapping-version
change produces new rows (AD-2).

Both the source-concept mappings and the derivations this module applies are DATA,
loaded from `canonicalization/mappings/specs/*.yaml` — this module owns the
selection algorithm, not the rules it runs on.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CanonicalFact,
    CanonicalMemberFact,
    DataQualityIssue,
    Filing,
    IssueStatus,
    RawFact,
)
from canonicalization.mappings import (
    DERIVATION_RULES,
    DIMENSIONED_RULES,
    EQUITY_COMPONENT_SOURCES,
    EQUITY_COMPONENTS_AXIS,
    MAPPING_VERSION,
    MEMBER_PERIOD_POLICIES,
    MEMBER_RESOLUTION,
    MEMBER_SOURCE_PRIORITY,
    NON_NEGATIVE_CONCEPTS,
    SOURCE_CONSTRAINTS,
    SOURCE_EXCLUDED_ACCESSIONS,
    SOURCE_EXCLUDED_ISSUERS,
    SOURCE_PRIORITY,
    SOURCE_TO_CANONICAL,
    is_excluded,
)
from canonicalization.taxonomies import (
    AMENDMENT_TO_ORIGINAL,
    ANNUAL_FORM_TYPES,
    FINANCIAL_TAXONOMIES,
    ORIGINAL_ANNUAL_FORM_TYPES,
    is_amendment,
)

_COVER_SHARE_SOURCE = ("dei", "EntityCommonStockSharesOutstanding")
_SHARE_DERIVATION = "shares_issued_minus_treasury"
_SHARE_OPERANDS = ("shares_issued", "treasury_shares")

# A 10-K's own accession routinely tags BOTH the true annual duration figure
# AND quarterly sub-periods under the exact same (fy, fp="FY") label — e.g. a
# "selected quarterly financial data" footnote disclosure. Confirmed live
# 2026-07-23 against CP's us-gaap:Revenues, fy=2016: the accession carries
# Q1-Q4 facts (~90-day spans) alongside the genuine full-year fact (~365-day
# span), all sharing fy=2016/fp=FY/form=10-K — grouping by period_end.year
# alone can't tell them apart and both land in the same candidate pool.
# Filtering to full-year spans before grouping resolves the true annual figure
# cleanly instead of flagging it ambiguous_selection against a quarter.
_MIN_FULL_YEAR_DAYS = 300  # excludes quarterly (~90d) and half-year (~180d) spans
# How far before a filing's stored year end its real statement period may end (Ops 32).
# Measured late by 5-43 days; a comparative year ends ~365 days earlier.
_LATE_YEAR_END_WINDOW = 180

# A new-accounting-standard adoption (e.g. ASC 606/842) is commonly disclosed
# with a cumulative-effect balance "as of the beginning of the year" — an
# instantaneous fact dated the FIRST day of the fiscal year, alongside the true
# closing balance dated the LAST day, both under the same fy/calendar year.
# Confirmed live 2026-07-23: QSR's FY2018 10-K tags us-gaap:Assets at both
# end=2018-01-01 (val=21,308,000,000, the Jan-1 opening/adjusted balance) and
# end=2018-12-31 (val=20,141,000,000, the true closing balance) — grouping by
# period_end.year alone puts both in fiscal_year=2018 and neither AD-3 tiebreak
# can separate them, spuriously flagging a cleanly resolvable case as
# ambiguous_selection. A fact only belongs in the annual bucket if its
# period_end actually falls near the issuer's own recognized fiscal-year-end
# day-of-year (tolerant of the odd few-day shift — e.g. OTEX's 2011 10-K FYE
# landed on 2011-07-07, not its usual June 30).
_FYE_DAY_TOLERANCE = 10


def _is_full_year_duration(rf: RawFact) -> bool:
    """True for instantaneous facts (no period_start — balance-sheet items like
    total_assets, unaffected by this filter) and for duration facts whose span
    is a genuine fiscal year rather than a quarterly/partial-period breakdown."""
    if rf.period_start is None or rf.period_end is None:
        return True
    return (rf.period_end - rf.period_start).days >= _MIN_FULL_YEAR_DAYS


def _day_of_year(month: int, day: int) -> int:
    # Leap-year anchor permits February 29 and makes month/day distances use a
    # real calendar rather than throwing for a valid leap-day fiscal year end.
    return date(2000, month, day).toordinal() - date(2000, 1, 1).toordinal()


def _issuer_fye_day(filings: dict[str, Filing]) -> int | None:
    """The most common day-of-year among this issuer's own ORIGINAL annual
    fiscal-year-ends (never an amendment — its own fiscal_year_end can be
    unreliable, per the collision fix in pipeline.run._primary_filing_per_year).
    Regime-agnostic: 10-K for us-gaap filers, 40-F for IFRS filers."""
    counts = Counter(
        _day_of_year(f.fiscal_year_end.month, f.fiscal_year_end.day)
        for f in filings.values()
        if f.form_type in ORIGINAL_ANNUAL_FORM_TYPES
    )
    return counts.most_common(1)[0][0] if counts else None


def _issuer_fye_dates(filings: dict[str, Filing]) -> frozenset[date]:
    """Return exact fiscal-year-end dates declared by original annual filings.

    The common month/day heuristic is useful for the legacy duration path, but
    it is too permissive for instant member facts from a 52/53-week filer: the
    first day of the next fiscal year is often one day after the prior close and
    would otherwise be admitted into the prior calendar-year bucket. Member
    balances must match a real annual close; event-dated members use a separate
    policy and do not consult this set.
    """
    return frozenset(
        f.fiscal_year_end
        for f in filings.values()
        if f.form_type in ORIGINAL_ANNUAL_FORM_TYPES
    )


def _filing_period_ends(
    filings: dict[str, Filing], raw_facts: list[RawFact]
) -> dict[str, date | None]:
    """The period each filing actually reports, from its own facts (Ops 32).

    AD-3's "as originally filed" compares a figure's year (`period_end.year`) with its
    filing's year, so both must be measured the same way. `Filing.fiscal_year` is
    EDGAR's `fy` label, which is wrong on real filings: NVDA's 10-K for the year ending
    2014-01-26 is labelled 2013, SHOP's FY2023 40-F is labelled 2022.

    The stored `fiscal_year_end` (ingestion's own derivation) is the base. It was wrong
    on 5 of 211 annual filings (Ops 32 T1), every time 1-6 weeks LATE: a
    subsequent-event date picked up after the real year end (BCE's FY2019 40-F carries
    2020-02-05). So it is corrected to the latest full-year statement period ending on
    or before it and no more than `_LATE_YEAR_END_WINDOW` days earlier. The window
    separates the two cases with a wide margin: a late-dated year end sits within a
    filing deadline of the real one, a comparative year about 365 days before it. A
    filing carrying only comparatives (a narrow amendment) keeps its stored year end.

    Only filed financial-taxonomy periods are evidence, as in ingestion's period
    derivation; cover-page facts and forward guidance cannot establish a statement
    year. Full-year periods only: QSR's 10-Ks tag February dividends as a one-day
    duration, which would otherwise move all eight forward.
    """
    statement_ends: dict[str, date] = {}
    for rf in raw_facts:
        if rf.taxonomy not in FINANCIAL_TAXONOMIES:
            continue
        if rf.period_end is None or rf.period_start is None:
            continue
        if (rf.period_end - rf.period_start).days < _MIN_FULL_YEAR_DAYS:
            continue  # quarterly, half-year or one-day: not the filing's period
        filing = filings.get(rf.accession_number)
        if filing is None or filing.fiscal_year_end is None:
            continue
        if rf.period_end > filing.filing_date:
            continue
        stored = filing.fiscal_year_end
        if not (stored - timedelta(days=_LATE_YEAR_END_WINDOW) <= rf.period_end <= stored):
            continue  # a comparative year, or guidance ending after the year end
        if rf.period_end > statement_ends.get(rf.accession_number, date.min):
            statement_ends[rf.accession_number] = rf.period_end
    return {
        accession: statement_ends.get(accession) or filing.fiscal_year_end
        for accession, filing in filings.items()
    }


def _filing_period_years(
    filings: dict[str, Filing], raw_facts: list[RawFact]
) -> dict[str, int | None]:
    """Calendar-year buckets for AD-3, derived from the actual statement periods."""
    return {
        accession: end.year if end is not None else None
        for accession, end in _filing_period_ends(filings, raw_facts).items()
    }


def _amended_originals(
    filings: dict[str, Filing], period_ends: dict[str, date | None]
) -> dict[str, str]:
    """Each amendment's accession -> the one original filing it amends (D-33-1).

    An amendment (10-K/A, 40-F/A) amends the same filer's original form (10-K, 40-F)
    for the same reporting period (Ops 32's derived period), filed before it. The match
    must be exactly one filing: with none, or with two originals for one period, the
    amendment is left unmatched and replaces nothing.
    """
    matched: dict[str, str] = {}
    for accession, filing in filings.items():
        original_form = AMENDMENT_TO_ORIGINAL.get(filing.form_type)
        end = period_ends.get(accession)
        if original_form is None or end is None:
            continue
        originals = [
            other.accession_number
            for other in filings.values()
            if other.form_type == original_form
            and period_ends.get(other.accession_number) == end
            and other.filing_date < filing.filing_date
        ]
        if len(originals) == 1:
            matched[accession] = originals[0]
    return matched


def _plain_amount(value: Decimal) -> str:
    """7060000000.000000 -> '7,060,000,000'; 0.25 stays '0.25'. Never rounds."""
    text = format(value, ",f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _resolve_ambiguity(issue: DataQualityIssue, value: Decimal, filing: Filing) -> None:
    """Close an open ambiguity the selection rules now decide (Ops 32).

    Marked `resolved`, never deleted: the API serves only `needs_review` rows, so the
    page stops showing it while the record stays. `resolution` is reader-facing
    (plain language, no story numbers); a hand-written disposition it replaces is
    kept under `previous_disposition`.
    """
    detail = dict(issue.detail or {})
    if "disposition" in detail:
        detail["previous_disposition"] = {
            "disposition": detail.pop("disposition"),
            "resolution": detail.get("resolution"),
        }
    detail["resolution"] = (
        f"Resolved: ThesisTrace's source-selection rules now choose {_plain_amount(value)} "
        f"from the {filing.form_type} filed {filing.filing_date.isoformat()}."
    )
    detail["disposition"] = {
        "verdict": "resolved",
        "by": "canonicalization",
        "decided": date.today().isoformat(),
        "accession_number": filing.accession_number,
    }
    issue.detail = detail
    issue.status = IssueStatus.resolved


def _matches_fiscal_year_end(rf: RawFact, fye_day: int | None) -> bool:
    if fye_day is None or rf.period_end is None:
        return True
    actual = _day_of_year(rf.period_end.month, rf.period_end.day)
    return abs(actual - fye_day) <= _FYE_DAY_TOLERANCE


def _effective_value(canonical_concept: str, value) -> Decimal:
    """The value a concept selects/compares with — abs() for a concept declared
    `non_negative` in the mapping spec (otex_capex_sign_error_fy2007_fy2009).

    Applied BEFORE the ambiguity check, not just at the final write: a filer's own
    sign-convention error can produce a lone candidate with no competitor (wrong
    value sails through untouched) or two candidates that agree on magnitude but
    disagree on sign (previously flagged unresolvable, when they are in fact the
    same filed number). Normalizing first fixes both shapes with one rule, since
    both are really the same "a magnitude concept is not what its raw sign says"
    problem, not two different bugs."""
    decimal_value = Decimal(str(value))
    return abs(decimal_value) if canonical_concept in NON_NEGATIVE_CONCEPTS else decimal_value


def _compatible_share_operands(issued: CanonicalFact, treasury: CanonicalFact) -> bool:
    return (
        issued.period_end == treasury.period_end
        and issued.unit == treasury.unit == "shares"
        and issued.value >= treasury.value >= 0
    )


def _equity_component_source(rf: RawFact) -> tuple[str, int] | None:
    """(canonical concept, priority) when this dimensioned fact falls under AD-3
    rule 0's one exception, else None.

    Admitted only when the fact's dimensions are EXACTLY one pair, the
    equity-components axis with a member declared for this tag. A second axis
    (NKE's per-class counts also carry StatementClassOfStockAxis) makes it a
    part of the company, not the whole, and it stays out.
    """
    if not rf.dimensions or len(rf.dimensions) != 1:
        return None
    ((axis, member),) = rf.dimensions.items()
    if axis != EQUITY_COMPONENTS_AXIS:
        return None
    return EQUITY_COMPONENT_SOURCES.get((rf.taxonomy, rf.concept, member))


def _at_fiscal_year_end(
    period_end: date, fye_dates: frozenset[date], fye_day: int | None, statement_ends: set[date]
) -> bool:
    """True when an instant is dated exactly at a fiscal year end (Ops 38).

    A year with an original annual filing in the store has its declared date, and
    nothing else qualifies, so a 52/53-week filer's next-year opening balance (one
    day after the close) stays out. A year with NO stored original, typically the
    earliest comparative, can use a full-year statement period in the same filing.
    When neither is available, require the issuer's usual year-end day exactly.
    """
    if period_end in fye_dates:
        return True
    if any(d.year == period_end.year for d in fye_dates):
        return False
    if any(d.year == period_end.year for d in statement_ends):
        return period_end in statement_ends
    return fye_day is not None and _day_of_year(period_end.month, period_end.day) == fye_day


def _source_priority(rf: RawFact) -> int:
    """The fact's place in its concept's fallback chain (AD-3 rule 2)."""
    if rf.dimensions:
        equity_source = _equity_component_source(rf)
        if equity_source is not None:
            return equity_source[1]
    return SOURCE_PRIORITY.get((rf.taxonomy, rf.concept), 0)


def _dimension_identity(
    dimensions: dict | None, *, mapped_axis: str | None = None, member_key: str | None = None
) -> tuple[tuple[str, str], ...]:
    """Return a stable context identity, normalizing the mapped member alias.

    The raw dimensions retain the filer's spelling for provenance, but that
    spelling is not identity: an amendment can rename a member within the same
    fiscal year. Other axes remain verbatim because they distinguish separate
    XBRL contexts.
    """
    if not dimensions:
        return ()
    return tuple(
        sorted(
            (
                str(axis),
                (member_key if axis == mapped_axis and member_key is not None else str(member)),
            )
            for axis, member in dimensions.items()
        )
    )


async def canonicalize_issuer(
    session: AsyncSession, issuer_cik: str, *, mapping_version: str = MAPPING_VERSION
) -> dict[str, int]:
    """Build canonical_facts for one issuer. Returns counts (facts, ambiguities).

    Idempotent across passes, and amendment-aware across passes: a key already
    written is skipped only while the same raw fact still wins its selection.
    When a later pass finds a different winner with a different figure — the
    production shape being a 10-K/A restating a year the daily pipeline
    canonicalized months earlier — the old row is SUPERSEDED (never mutated or
    deleted) and the restated value becomes current, so the next scoring pass
    references the new fact and the prior run's inputs still resolve to the
    old one (AD-2, AD-6, AD-19). Tracked as `canonical_facts_amendment_gap`.
    """
    counts = {
        "canonical_facts_added": 0,
        "canonical_facts_superseded": 0,
        "ambiguities_flagged": 0,
        "ambiguities_resolved": 0,
        # Member-scoped facts are counted separately: they land in a different
        # table under a different key, and a caller reading "canonical_facts_added"
        # must not silently include facts that never reached canonical_facts.
        "member_facts_added": 0,
        "member_facts_superseded": 0,
        "member_ambiguities_flagged": 0,
        "member_unmapped_flagged": 0,
    }

    filings = {
        f.accession_number: f
        for f in (
            await session.execute(select(Filing).where(Filing.issuer_cik == issuer_cik))
        ).scalars()
    }
    accns = list(filings)
    if not accns:
        return counts

    raw_facts = (
        await session.execute(select(RawFact).where(RawFact.accession_number.in_(accns)))
    ).scalars().all()
    raw_by_id = {fact.id: fact for fact in raw_facts}
    period_ends = _filing_period_ends(filings, raw_facts)
    period_years = {
        accession: end.year if end is not None else None
        for accession, end in period_ends.items()
    }
    amended_original = _amended_originals(filings, period_ends)

    # (concept, fiscal_year) ambiguities THIS module has already recorded for the
    # issuer. Without this the insert below has no idempotency key, which is the
    # anti-pattern `run_validation` was given a dedup for in PR #22 — the one
    # writer that was missed. It does not bite in daily operation, because an
    # already-canonicalized issuer is skipped wholesale before reaching here; it
    # bites on a MAPPING-VERSION BUMP, which re-resolves every concept and so
    # re-flags every unresolvable one. Found 2026-08-21 by rendering SHOP's page
    # after the concepts_v9 bump: 24 identical "Ambiguous source selection" rows
    # for SHOP and 18 for CP, with BCE's and OTEX's four apiece doubled to eight.
    #
    # Preserve manual decisions, including dismissed rows. Automatic resolutions are
    # historical decisions about a formerly decidable candidate set, not permission
    # to hide a NEW conflict: a later pass may add a fresh needs_review row for it.
    existing_ambiguities = {
        (d.get("canonical_concept"), d.get("fiscal_year"))
        for d, status in (
            await session.execute(
                select(DataQualityIssue.detail, DataQualityIssue.status)
                .join(Filing, Filing.accession_number == DataQualityIssue.accession_number)
                .where(
                    Filing.issuer_cik == issuer_cik,
                    DataQualityIssue.raised_by == "canonicalization",
                    DataQualityIssue.issue_type == "ambiguous_selection",
                )
            )
        ).all()
        if d and not (
            status == IssueStatus.resolved
            and (d.get("disposition") or {}).get("by") == "canonicalization"
        )
    }
    # The OPEN ones, so a warning the rules now decide closes itself (Ops 32). Without
    # this a warning stayed on the page after its figure was selected, and the only way
    # to close it was a hand-written disposition per row.
    open_ambiguities: dict[tuple[str, int], list[DataQualityIssue]] = defaultdict(list)
    for issue in (
        await session.execute(
            select(DataQualityIssue)
            .join(Filing, Filing.accession_number == DataQualityIssue.accession_number)
            .where(
                Filing.issuer_cik == issuer_cik,
                DataQualityIssue.raised_by == "canonicalization",
                DataQualityIssue.issue_type == "ambiguous_selection",
                DataQualityIssue.status == IssueStatus.needs_review,
            )
        )
    ).scalars():
        detail = issue.detail or {}
        open_ambiguities[(detail.get("canonical_concept"), detail.get("fiscal_year"))].append(issue)

    # Group candidate raw_facts by (canonical_concept, fiscal_year).
    fye_day = _issuer_fye_day(filings)
    fye_dates = _issuer_fye_dates(filings)
    statement_fye_dates = frozenset(
        end for accession, end in period_ends.items()
        if end is not None and filings[accession].form_type in ORIGINAL_ANNUAL_FORM_TYPES
    )
    annual_statement_ends: dict[str, set[date]] = defaultdict(set)
    for rf in raw_facts:
        if (
            rf.taxonomy in FINANCIAL_TAXONOMIES
            and rf.period_start is not None
            and rf.period_end is not None
            and rf.period_end <= filings[rf.accession_number].filing_date
            and _is_full_year_duration(rf)
            and _matches_fiscal_year_end(rf, fye_day)
        ):
            annual_statement_ends[rf.accession_number].add(rf.period_end)
    grouped: dict[tuple[str, int], list[RawFact]] = defaultdict(list)
    # Dimensioned facts are not discarded — rule 0 keeps them out of THIS
    # selection, and `_canonicalize_members` selects them into their own store.
    dimensioned: list[RawFact] = []
    for rf in raw_facts:
        # Rule 0 is applied BEFORE the undimensioned lookup, and the order is
        # load-bearing: a brand concept is mapped only as a DIMENSIONED rule, so
        # a SOURCE_TO_CANONICAL miss would drop the fact here and
        # `_canonicalize_members` would receive nothing — the path would exist
        # and never write a row. Caught by test_member_canonicalization.py on
        # its first run, which is the reason that file asserts rows LAND rather
        # than only that the mapping resolves.
        #
        # AD-3 rule 0: a DIMENSIONED fact is a different fact from its
        # undimensioned counterpart, and is never a candidate for an
        # undimensioned canonical concept.
        #
        # Without this, a segment-level us-gaap:Revenues row joins the SAME
        # candidate group as consolidated revenue — every filter below passes it
        # — and then either raises a spurious `ambiguous_selection` (when it
        # disagrees) or silently BECOMES the canonical consolidated value (when
        # it is the sole candidate for a filer-year, sits in a preferred filing
        # tier, or ties on value and wins on tie-break metadata). The second mode
        # is the dangerous one: "it would just get flagged" is not true.
        #
        # Not reachable today — the only production source, Company Facts, is
        # dimensionless — which is exactly why AD-3's original rule (2)
        # ("least-dimensioned/most-specific member") was never implemented and
        # read as enforced for over a year. Story 13.2 makes it reachable, so
        # this guard lands BEFORE the first dimensioned row is ever written.
        # The current `canonical_facts` key cannot represent multiple member
        # facts for one issuer/concept/year/mapping_version — CPB impaired three
        # brands in FY2025 alone. Story 13.3 builds the member-aware store those
        # facts land in (moved there from 13.4 on 2026-09-11); this guard stays
        # exactly as it is either way, because a dimensioned fact is never a
        # candidate for an UNDIMENSIONED canonical concept.
        #
        # ONE exception (Ops 38, AD-3 as amended): a share count whose ONLY
        # dimension is StatementEquityComponentsAxis with a member the spec
        # declares as an `equity_component` source. That fact is the company's
        # own share count in the statement of equity, and for KO FY2016-25 and
        # SHOP FY2021-25 it is the only year-end count filed. It still goes to
        # `dimensioned` as before; it is ALSO a candidate here, ranked after the
        # plain tag, only when dated exactly at a fiscal year end, and only from
        # that year's own annual report (decision 8: a later report's statement of
        # equity restates earlier balances for a split, SHOP FY2021).
        if rf.dimensions:
            dimensioned.append(rf)
            equity_source = _equity_component_source(rf)
            if equity_source is None:
                continue
            canonical = equity_source[0]
            exact_fye, only_forms, own_report_only = True, frozenset(), True
        else:
            canonical = SOURCE_TO_CANONICAL.get((rf.taxonomy, rf.concept))
            constraint = SOURCE_CONSTRAINTS.get((rf.taxonomy, rf.concept))
            exact_fye = constraint is not None and constraint.exact_fiscal_year_end
            only_forms = constraint.only_forms if constraint is not None else frozenset()
            own_report_only = constraint is not None and constraint.originally_filed_only
        if canonical is None or rf.period_end is None:
            continue
        source = (rf.taxonomy, rf.concept)
        is_cover_count = source == _COVER_SHARE_SOURCE
        is_share_count = (
            canonical in {"shares_outstanding", "shares_issued", "treasury_shares"}
            and rf.concept != "NumberOfSharesIssued"  # Preserve Suncor's existing source.
        )
        filing = filings[rf.accession_number]
        if own_report_only or is_cover_count:
            # A year bucket cannot distinguish an opening instant from the close
            # or two reporting periods that end in one calendar year.
            if filing.form_type not in ANNUAL_FORM_TYPES or period_ends[rf.accession_number] != rf.period_end:
                continue
        elif exact_fye or is_share_count:
            if not _at_fiscal_year_end(
                rf.period_end, statement_fye_dates, fye_day, annual_statement_ends[rf.accession_number]
            ):
                continue
        elif not _matches_fiscal_year_end(rf, fye_day):
            continue
        if not _is_full_year_duration(rf) or (is_share_count and rf.period_start is not None):
            continue
        if only_forms and filing.form_type not in only_forms:
            continue
        if issuer_cik in SOURCE_EXCLUDED_ISSUERS.get((rf.taxonomy, rf.concept), frozenset()):
            continue
        if rf.accession_number in SOURCE_EXCLUDED_ACCESSIONS.get((rf.taxonomy, rf.concept), frozenset()):
            continue
        grouped[(canonical, rf.period_end.year)].append(rf)

    # CURRENT canonical rows for this version. Keyed to the row, not just the
    # key, because idempotency is "the same raw fact still wins", not "the key
    # exists": the latter froze whichever value was written first and dropped
    # every later restatement (`canonical_facts_amendment_gap`).
    existing: dict[tuple[str, str, int], CanonicalFact] = {
        (f.issuer_cik, f.canonical_concept, f.fiscal_year): f
        for f in (
            await session.execute(
                select(CanonicalFact).where(
                    CanonicalFact.issuer_cik == issuer_cik,
                    CanonicalFact.mapping_version == mapping_version,
                    CanonicalFact.superseded.is_(False),
                )
            )
        ).scalars()
    }

    share_operands: dict[int, dict[str, CanonicalFact]] = defaultdict(dict)
    share_derivation_years: set[int] = set()
    share_cover_overrides: set[int] = set()
    # Resolve the operands before shares_outstanding so the cover fallback can
    # yield to the derivation without first writing a cover row on each rerun.
    groups = sorted(grouped.items(), key=lambda group: group[0][0] == "shares_outstanding")
    for (canonical, fiscal_year), candidates in groups:
        current = existing.get((issuer_cik, canonical, fiscal_year))
        if canonical == "shares_outstanding" and fiscal_year in share_derivation_years:
            candidates = [c for c in candidates if (c.taxonomy, c.concept) != _COVER_SHARE_SOURCE]
            if not candidates:
                share_cover_overrides.add(fiscal_year)
                continue
        # D-33-1: an amendment replaces the filing it amends, for every year that
        # filing carries. Only an amendment that itself shows this figure displaces
        # anything, so a Part III amendment (no financial facts) leaves the original's
        # figure in place, and the amendment is never left without a candidate.
        def measurement(rf: RawFact) -> tuple:
            return (rf.taxonomy, rf.concept, rf.unit, rf.period_start, rf.period_end)

        replaced = {
            (amended_original[c.accession_number], measurement(c))
            for c in candidates
            if c.accession_number in amended_original
        }
        candidates = [
            c for c in candidates if (c.accession_number, measurement(c)) not in replaced
        ]

        def report_date(rf: RawFact) -> date:
            # D-33-2's "earliest report". An amendment stands in the place of the
            # filing it amends, so two amendments of one filing tie on date and a
            # disagreement between them stays flagged.
            accession = amended_original.get(rf.accession_number, rf.accession_number)
            return filings[accession].filing_date

        def rank(rf: RawFact) -> tuple:
            filing = filings[rf.accession_number]
            # The period the filing reports, never EDGAR's `fy` label (Ops 32).
            originally_filed = period_years[rf.accession_number] == fiscal_year
            # Within the originally-filed tier an amendment of THAT year (10-K/A,
            # 40-F/A) outranks the original it amends: the filer has explicitly
            # restated the figure, and AD-6 requires the restated value to be the
            # one a new score_run references. This is the filer's own
            # supersession, not a guess — two competing amendments of the same
            # year still fall through to the ambiguity flag below. A restated
            # COMPARATIVE inside a later year's filing stays in the lower tier
            # (AD-3 rule 1) regardless of that filing's form type.
            amends_this_year = originally_filed and is_amendment(filing.form_type)
            concept_priority = _source_priority(rf)
            return (
                0 if originally_filed else 1,  # originally filed first
                0 if amends_this_year else 1,  # ...and its amendment over the original
                concept_priority,  # lower-priority source concept wins outright
                # D-33-2: with no original, the earliest annual report showing the
                # figure. Constant in the originally-filed tier, so it never decides
                # between originals and never lifts a comparative above one.
                date.min if originally_filed else report_date(rf),
                -(rf.decimals if rf.decimals is not None else -9),  # higher decimals first
                rf.fetched_at,  # stable
            )

        candidates.sort(key=rank)
        best = candidates[0]
        best_value = _effective_value(canonical, best.value)
        # Tie tier = (originally_filed, amends_this_year, concept_priority, report
        # date) — D-33-2's date is part of the tie, so only reports filed the SAME
        # day still contend for "ambiguous" when no original exists. A
        # lower-priority concept never contends for "ambiguous" against a
        # higher-priority one (they measure different things); decimals/fetched_at
        # remain pure tiebreaks within a genuinely tied tier, so two same-priority
        # facts with different values (incl. a company_facts-vs-inline_xbrl conflict
        # on the same concept, AD-4) are still correctly flagged. Compared through
        # `_effective_value` so a non_negative concept's sign convention never turns
        # two identical filed magnitudes into a spurious conflict (or, for a lone
        # candidate below, a silently wrong-signed selection).
        top_tier = [c for c in candidates if rank(c)[:4] == rank(best)[:4]]
        distinct_values = {_effective_value(canonical, c.value) for c in top_tier}

        if len(distinct_values) > 1:
            # Rules cannot separate conflicting values — flag, do not guess (AD-3).
            # A previously resolved row stays current: superseding it with a
            # guess would be worse than leaving the flagged conflict for review.
            if (canonical, fiscal_year) in existing_ambiguities:
                continue
            existing_ambiguities.add((canonical, fiscal_year))
            session.add(
                DataQualityIssue(
                    accession_number=best.accession_number,
                    issue_type="ambiguous_selection",
                    detail={
                        "canonical_concept": canonical,
                        "fiscal_year": fiscal_year,
                        "values": sorted(str(v) for v in distinct_values),
                    },
                    status=IssueStatus.needs_review,
                    raised_by="canonicalization",
                )
            )
            counts["ambiguities_flagged"] += 1
            continue

        # Decide which row the idempotency policy retains before describing its
        # provenance in a resolution. An equal re-filed figure does not rewrite
        # history; a directly filed figure still replaces a derived one (AD-3).
        current_raw = raw_by_id.get(current.selected_from_raw_fact_id) if current else None
        retain_current = current is not None and (
            current.selected_from_raw_fact_id == best.id or (
                current.derivation is None
                and Decimal(str(current.value)) == best_value
                and current.unit == best.unit
                and current.period_end == best.period_end
                and current_raw is not None
                and (current_raw.taxonomy, current_raw.concept) == (best.taxonomy, best.concept)
                and (current_raw.dimensions or {}) == (best.dimensions or {})
            )
        )
        selected_accession = current.accession_number if retain_current else best.accession_number
        selected_value = Decimal(str(current.value)) if retain_current else best_value
        # Close BEFORE the shortcut: a previously selected figure still closes its
        # warning, and the resolution must cite the row that will actually remain.
        for issue in open_ambiguities.pop((canonical, fiscal_year), []):
            _resolve_ambiguity(issue, selected_value, filings[selected_accession])
            counts["ambiguities_resolved"] += 1
        if retain_current:
            selected = current
        else:
            selected = CanonicalFact(
                issuer_cik=issuer_cik,
                accession_number=best.accession_number,
                canonical_concept=canonical,
                fiscal_year=fiscal_year,
                period_end=best.period_end,
                value=best_value,
                unit=best.unit,
                mapping_version=mapping_version,
                selected_from_raw_fact_id=best.id,
            )
            if current is not None:
                await _supersede(session, current, selected)
                counts["canonical_facts_superseded"] += 1
            else:
                session.add(selected)
            counts["canonical_facts_added"] += 1
        if canonical in _SHARE_OPERANDS:
            share_operands[fiscal_year][canonical] = selected
            _record_share_derivation_year(fiscal_year, share_operands[fiscal_year], share_derivation_years)

    await session.flush()
    # A filing metadata correction can make a previously selected raw-fact
    # group disappear (most notably when its fiscal-year-end is corrected).
    # Retire direct facts that no longer have any eligible source candidate;
    # otherwise current-fact readers would keep scoring a row the selector can
    # no longer justify. Derived rows are reconciled below, after operands have
    # been refreshed.
    grouped_keys = set(grouped)
    for (_existing_issuer, canonical, fiscal_year), current in existing.items():
        if current.derivation is None and (canonical, fiscal_year) not in grouped_keys:
            await _retire_current_fact(session, current)
            counts["canonical_facts_superseded"] += 1

    await _canonicalize_members(
        session,
        issuer_cik,
        dimensioned=dimensioned,
        filings=filings,
        period_years=period_years,
        fye_dates=fye_dates,
        mapping_version=mapping_version,
        counts=counts,
    )

    counts["derived_facts_added"] = await _apply_derivations(
        session, issuer_cik, mapping_version=mapping_version, counts=counts,
        share_derivation_years=share_derivation_years, share_cover_overrides=share_cover_overrides,
    )
    await session.flush()
    return counts


def _record_share_derivation_year(
    year: int, operands: dict[str, CanonicalFact], eligible_years: set[int]
) -> None:
    issued, treasury = (operands.get(concept) for concept in _SHARE_OPERANDS)
    if issued is not None and treasury is not None and _compatible_share_operands(issued, treasury):
        eligible_years.add(year)


async def _apply_derivations(
    session: AsyncSession, issuer_cik: str, *, mapping_version: str,
    share_derivation_years: set[int], share_cover_overrides: set[int],
    counts: dict[str, int] | None = None,
) -> int:
    """Compute canonical concepts a filer never tagged directly, per the rules
    declared in `canonicalization/mappings/specs/derivations_v1.yaml`. Returns the
    number of derived facts added.

    A rule fires only when its target concept is genuinely absent for that fiscal
    year and every operand resolved. A directly tagged value takes priority
    (AD-3), with the 40-F cover share count reserved as the final fallback.
    Each derived row records `derivation=<rule name>` rather than a bare
    flag, so the read API can say WHAT was computed and the UI never implies a
    filed line item. Its accession_number/period_end are anchored to the rule's
    `provenance_from` operand: the same balance-sheet date, a faithful provenance
    root for a value with no single source line.

    A derived row is only as current as its operands. When an amendment
    supersedes an operand (see `canonicalize_issuer`), the rule is re-evaluated
    and a derived row whose value or provenance anchor moved is superseded by a
    fresh one — never edited in place — so it carries the same append-only
    guarantee as a filed fact. Supersessions are tallied into `counts`.

    Rules are applied against the facts as SELECTED, not against each other's
    output — a derivation never consumes another derivation's result. Chaining
    would compound weak provenance invisibly, so it stays a deliberate decision
    rather than an emergent one."""
    if not DERIVATION_RULES:
        return 0

    needed = {c for r in DERIVATION_RULES for c in (r.canonical_concept, *r.operands)}
    facts = (
        await session.execute(
            select(CanonicalFact).where(
                CanonicalFact.issuer_cik == issuer_cik,
                CanonicalFact.mapping_version == mapping_version,
                CanonicalFact.superseded.is_(False),
                CanonicalFact.canonical_concept.in_(needed),
            )
        )
    ).scalars().all()

    by_year: dict[int, dict[str, CanonicalFact]] = defaultdict(dict)
    for f in facts:
        by_year[f.fiscal_year][f.canonical_concept] = f

    # Which source concept each selected fact actually came from, for rules whose
    # operands are only valid when they measure the right thing (see requires_source).
    source_of = await _source_concepts(session, facts) if any(r.requires_source for r in DERIVATION_RULES) else {}

    added = 0
    for rule in DERIVATION_RULES:
        for fiscal_year, concepts in by_year.items():
            target = concepts.get(rule.canonical_concept)
            is_share_derivation = rule.rule == _SHARE_DERIVATION
            cover_yields = is_share_derivation and fiscal_year in share_cover_overrides
            if target is not None and target.derivation is None and not cover_yields:
                continue
            operands = [concepts.get(name) for name in rule.operands]
            if any(operand is None for operand in operands):
                if target is not None:
                    # A previously derived target is no longer valid when an
                    # operand disappears after supersession. Do not leave the
                    # old value in the current-facts view; there is no
                    # replacement row because the rule cannot be evaluated.
                    await _retire_current_fact(session, target)
                    if counts is not None:
                        counts["canonical_facts_superseded"] += 1
                continue
            if not _sources_satisfy(rule, concepts, source_of) or (
                is_share_derivation and fiscal_year not in share_derivation_years
            ):
                if target is not None:
                    # An amendment can deliberately move an operand from an
                    # allowed source tag to a disallowed one. The derivation
                    # must then disappear from current facts rather than
                    # continue exposing the value computed from the old
                    # measurement basis.
                    await _retire_current_fact(session, target)
                    if counts is not None:
                        counts["canonical_facts_superseded"] += 1
                continue

            left, right = operands
            if rule.operation == "subtract":
                value = Decimal(str(left.value)) - Decimal(str(right.value))
            elif rule.operation == "add":
                value = Decimal(str(left.value)) + Decimal(str(right.value))
            else:  # pragma: no cover - load_mapping_spec rejects unknown operations
                raise ValueError(f"unsupported derivation operation: {rule.operation!r}")

            anchor = concepts[rule.provenance_from]
            if (
                target is not None
                and target.derivation == rule.rule
                and Decimal(str(target.value)) == value
                and target.accession_number == anchor.accession_number
                and target.period_end == anchor.period_end
            ):
                continue  # operands unchanged since this row was derived

            derived = CanonicalFact(
                issuer_cik=issuer_cik,
                accession_number=anchor.accession_number,
                canonical_concept=rule.canonical_concept,
                fiscal_year=fiscal_year,
                period_end=anchor.period_end,
                value=value,
                unit=anchor.unit,
                mapping_version=mapping_version,
                derivation=rule.rule,
                selected_from_raw_fact_id=None,
            )
            if target is not None:
                await _supersede(session, target, derived)
                if counts is not None:
                    counts["canonical_facts_superseded"] += 1
            else:
                session.add(derived)
            added += 1
    return added


async def _supersede(session: AsyncSession, old: CanonicalFact, new: CanonicalFact) -> None:
    """Retire `old` in favour of `new` without ever holding two CURRENT rows.

    The uniqueness guard is a partial index over `NOT superseded`, checked per
    statement, and SQLAlchemy's unit of work emits INSERTs before UPDATEs within
    one flush — so the retirement must reach the database BEFORE the insert,
    and the back-reference (an FK to the new row's id) only after it. Three
    small flushes on a rare path, in exchange for the invariant never being
    false even transiently."""
    old.superseded = True
    await session.flush()
    session.add(new)
    await session.flush()
    old.superseded_by = new.id


async def _retire_current_fact(session: AsyncSession, fact: CanonicalFact) -> None:
    """Remove an invalid current fact from the current view without inventing a
    replacement.

    ``superseded_by`` remains NULL intentionally: the fact lost its eligible
    source or its derivation stopped being valid, so there is no new canonical
    row to point at. The prior row remains queryable for historical provenance.
    """
    fact.superseded = True
    await session.flush()


async def _supersede_member(
    session: AsyncSession, old: CanonicalMemberFact, new: CanonicalMemberFact
) -> None:
    """`_supersede` for member facts — same three-flush ordering, same reason.

    `uq_canonical_member_facts_key` is a partial index over NOT superseded and is
    checked per statement, and SQLAlchemy emits INSERTs before UPDATEs within one
    flush, so the retirement has to reach the database before the insert.
    """
    old.superseded = True
    await session.flush()
    session.add(new)
    await session.flush()
    old.superseded_by = new.id


async def _retire_current_member_fact(session: AsyncSession, fact: CanonicalMemberFact) -> None:
    """Retire a member fact that no longer has an eligible source candidate."""
    fact.superseded = True
    await session.flush()


async def _canonicalize_members(
    session: AsyncSession,
    issuer_cik: str,
    *,
    dimensioned: list[RawFact],
    filings: dict[str, Filing],
    period_years: dict[str, int | None],  # each filing's reported year (Ops 32)
    fye_dates: frozenset[date],  # exact dates from original annual filings
    mapping_version: str,
    counts: dict[str, int],
) -> None:
    """Select one canonical fact per (concept, member, context, fiscal year) into
    `canonical_member_facts` (Story 13.3).

    These are the facts AD-3 rule 0 keeps out of `canonical_facts`, where they
    would collide: CPB impaired three brands in FY2025 and that table's key
    carries no member. A fact is admitted only when the mapping spec resolves its
    (issuer, taxonomy, concept, axis, member-as-filed). An unknown member on an
    otherwise applicable mapped source is not guessed at: it is surfaced as an
    `unmapped_member` issue and withheld until the spec is extended and
    live-verified. Silence is reserved for an actual DECISION: a member the spec
    excludes wholesale, or a concept that member's own routing declines. A mapped
    member appearing on an applicable concept its routing never ruled on is flagged,
    because "this alias is known somewhere" is not the same claim as "the spec knows
    what this fact means" — the difference is the first impairment a filer tags
    against an aggregate or residual bucket.

    A context can carry more than the mapped member axis. Those qualifiers are
    part of the raw fact identity, so they are retained in the member store and
    in its current-row key rather than silently collapsed.

    Annual instant facts use exact fiscal-year-end dates rather than only the
    common month/day heuristic. That matters for CPB's 52/53-week calendar: a
    first-day opening balance can be one day after the prior close and otherwise
    look like a valid annual fact. Event-dated acquisition facts opt out of this
    check in the mapping spec. Duration facts still pass the full-year guard.
    """
    existing: dict[
        tuple[str, str, int, tuple[tuple[str, str], ...]], CanonicalMemberFact
    ] = {
        (
            f.canonical_concept,
            f.member_key,
            f.fiscal_year,
            _dimension_identity(f.context_key),
        ): f
        for f in (
            await session.execute(
                select(CanonicalMemberFact).where(
                    CanonicalMemberFact.issuer_cik == issuer_cik,
                    CanonicalMemberFact.mapping_version == mapping_version,
                    CanonicalMemberFact.superseded.is_(False),
                )
            )
        ).scalars()
    }

    # Silence is reserved for a member the spec EXCLUDES on the axis (and, where
    # declared, the concept) it was verified on — `is_excluded`, Story 13.4b. The
    # same member anywhere else has been ruled on by nobody and is flagged.
    # Mapped members are NOT excluded. A mapped member turning up on an applicable
    # concept its routing does not map is still FLAGGED: `maps_to` answers "where
    # does this member's carrying value go", not "this member can never be impaired",
    # and the first impairment a filer tags against an aggregate or residual bucket
    # is a question for a human, not a fact to drop.
    applicable_rule_sources = {
        (rule.source_taxonomy, rule.source_concept, rule.axis)
        for rule in DIMENSIONED_RULES
        if not rule.issuers or issuer_cik in rule.issuers
    }
    existing_unmapped_members = {
        (
            detail.get("taxonomy"),
            detail.get("source_concept"),
            detail.get("axis"),
            detail.get("member_as_filed"),
            detail.get("fiscal_year"),
        )
        for detail in (
            await session.execute(
                select(DataQualityIssue.detail)
                .join(Filing, Filing.accession_number == DataQualityIssue.accession_number)
                .where(
                    Filing.issuer_cik == issuer_cik,
                    DataQualityIssue.raised_by == "canonicalization",
                    DataQualityIssue.issue_type == "unmapped_member",
                )
            )
        ).scalars()
        if detail
    }

    grouped: dict[
        tuple[str, str, int, tuple[tuple[str, str], ...]], list[tuple[RawFact, str, str, int]]
    ] = defaultdict(list)
    for rf in dimensioned:
        if rf.period_end is None or not rf.dimensions or rf.value is None:
            continue
        for axis, member in rf.dimensions.items():
            resolution_key = (issuer_cik, rf.taxonomy, rf.concept, axis, member)
            resolved = MEMBER_RESOLUTION.get(resolution_key)
            if resolved is None:
                unmapped_key = (
                    rf.taxonomy,
                    rf.concept,
                    axis,
                    member,
                    rf.period_end.year,
                )
                if (
                    not is_excluded(issuer_cik, rf.concept, axis, member)
                    and (rf.taxonomy, rf.concept, axis) in applicable_rule_sources
                    and unmapped_key not in existing_unmapped_members
                ):
                    existing_unmapped_members.add(unmapped_key)
                    session.add(
                        DataQualityIssue(
                            accession_number=rf.accession_number,
                            issue_type="unmapped_member",
                            detail={
                                "taxonomy": rf.taxonomy,
                                "source_concept": rf.concept,
                                "axis": axis,
                                "member_as_filed": member,
                                "fiscal_year": rf.period_end.year,
                                "period_end": rf.period_end.isoformat(),
                            },
                            status=IssueStatus.needs_review,
                            raised_by="canonicalization",
                        )
                    )
                    counts["member_unmapped_flagged"] += 1
                continue
            period_policy = MEMBER_PERIOD_POLICIES[resolution_key]
            if period_policy == "fiscal_year_end":
                if rf.period_end not in fye_dates:
                    continue
                if rf.period_start is not None and not _is_full_year_duration(rf):
                    continue
            elif period_policy != "event":  # pragma: no cover - spec loader validates this
                raise ValueError(f"unsupported dimensioned period policy: {period_policy!r}")
            canonical_concept, member_key = resolved
            grouped[
                (
                    canonical_concept,
                    member_key,
                    rf.period_end.year,
                    _dimension_identity(rf.dimensions, mapped_axis=axis, member_key=member_key),
                )
            ].append((rf, axis, member, MEMBER_SOURCE_PRIORITY[resolution_key]))

    if not grouped:
        await session.flush()
        for current in existing.values():
            await _retire_current_member_fact(session, current)
            counts["member_facts_superseded"] += 1
        return

    # Idempotency key for the ambiguity writer, for the reason the undimensioned
    # path carries one: a mapping-version bump re-resolves every concept and so
    # re-flags every unresolvable one, and `pipeline/run.py` is a daily cron.
    # Ignores status, so a dismissed issue is not resurrected.
    existing_member_ambiguities: set[tuple[str, str, int, tuple[tuple[str, str], ...]]] = set()
    # Keep the old three-field key readable during the transition. Before the
    # full context was stored, an ambiguity had no dimension payload; treating
    # that historical issue as a wildcard prevents a version bump from adding
    # another copy of the same warning.
    legacy_member_ambiguities: set[tuple[str, str, int]] = set()
    for detail in (
        await session.execute(
            select(DataQualityIssue.detail)
            .join(Filing, Filing.accession_number == DataQualityIssue.accession_number)
            .where(
                Filing.issuer_cik == issuer_cik,
                DataQualityIssue.raised_by == "canonicalization",
                DataQualityIssue.issue_type == "ambiguous_member_selection",
            )
        )
    ).scalars():
        if not detail:
            continue
        key = (detail.get("canonical_concept"), detail.get("member_key"), detail.get("fiscal_year"))
        if "context_key" in detail:
            existing_member_ambiguities.add((*key, _dimension_identity(detail["context_key"])))
        elif "dimensions" in detail:
            # Transitional compatibility with the first member-context issue
            # shape, which carried raw dimensions but not the normalized key.
            axis = detail.get("axis")
            if axis is None:
                axis = next(
                    (
                        candidate_axis
                        for candidate_axis, candidate_member in detail["dimensions"].items()
                        if candidate_member == detail.get("member_as_filed")
                    ),
                    None,
                )
            existing_member_ambiguities.add(
                (
                    *key,
                    _dimension_identity(
                        detail["dimensions"],
                        mapped_axis=axis,
                        member_key=detail.get("member_key"),
                    ),
                )
            )
        else:
            legacy_member_ambiguities.add(key)

    for (canonical_concept, member_key, fiscal_year, dimensions), candidates in grouped.items():

        def rank(entry: tuple[RawFact, str, str, int]) -> tuple:
            rf = entry[0]
            filing = filings[rf.accession_number]
            originally_filed = period_years[rf.accession_number] == fiscal_year
            return (
                0 if originally_filed else 1,
                0 if originally_filed and is_amendment(filing.form_type) else 1,
                entry[3],  # lower-priority source wins within the filed tier
                -(rf.decimals if rf.decimals is not None else -9),
                rf.fetched_at,
            )

        candidates.sort(key=rank)
        best, best_axis, best_member, _best_priority = candidates[0]
        top_tier = [c for c in candidates if rank(c)[:3] == rank(candidates[0])[:3]]
        distinct_values = {Decimal(str(c[0].value)) for c in top_tier}

        if len(distinct_values) > 1:
            # Flag, do not guess (AD-3), one member deeper.
            if (
                canonical_concept,
                member_key,
                fiscal_year,
                dimensions,
            ) in existing_member_ambiguities:
                continue
            if (canonical_concept, member_key, fiscal_year) in legacy_member_ambiguities:
                continue
            existing_member_ambiguities.add(
                (canonical_concept, member_key, fiscal_year, dimensions)
            )
            session.add(
                DataQualityIssue(
                    accession_number=best.accession_number,
                    issue_type="ambiguous_member_selection",
                    detail={
                        "canonical_concept": canonical_concept,
                        "member_key": member_key,
                        "member_as_filed": best_member,
                        "axis": best_axis,
                        "fiscal_year": fiscal_year,
                        "dimensions": best.dimensions,
                        "context_key": dict(dimensions),
                        "values": sorted(str(v) for v in distinct_values),
                    },
                    status=IssueStatus.needs_review,
                    raised_by="canonicalization",
                )
            )
            counts["member_ambiguities_flagged"] += 1
            continue

        current = existing.get((canonical_concept, member_key, fiscal_year, dimensions))
        if current is not None and current.selected_from_raw_fact_id == best.id:
            continue  # same winner as the last pass — nothing to do

        replacement = CanonicalMemberFact(
            issuer_cik=issuer_cik,
            accession_number=best.accession_number,
            canonical_concept=canonical_concept,
            member_key=member_key,
            member_as_filed=best_member,
            axis_as_filed=best_axis,
            dimensions=best.dimensions,
            context_key=dict(dimensions),
            fiscal_year=fiscal_year,
            period_end=best.period_end,
            value=Decimal(str(best.value)),
            unit=best.unit,
            mapping_version=mapping_version,
            selected_from_raw_fact_id=best.id,
        )
        if current is not None:
            await _supersede_member(session, current, replacement)
            counts["member_facts_superseded"] += 1
        else:
            session.add(replacement)
        counts["member_facts_added"] += 1

    await session.flush()
    for key, current in existing.items():
        if key not in grouped:
            await _retire_current_member_fact(session, current)
            counts["member_facts_superseded"] += 1


async def _source_concepts(
    session: AsyncSession, facts: list[CanonicalFact]
) -> dict[uuid.UUID, str]:
    """canonical_fact.id -> the source XBRL concept it was selected from.

    A derived fact has no source concept (selected_from_raw_fact_id is None) and is
    simply absent from the mapping, so it can never satisfy a requires_source
    constraint — correct, since a rule constrained to a specific filed tag must not
    be fed another computed value."""
    raw_ids = {f.selected_from_raw_fact_id: f.id for f in facts if f.selected_from_raw_fact_id}
    if not raw_ids:
        return {}
    rows = (
        await session.execute(select(RawFact.id, RawFact.concept).where(RawFact.id.in_(raw_ids)))
    ).all()
    return {raw_ids[raw_id]: concept for raw_id, concept in rows}


def _sources_satisfy(
    rule, concepts: dict[str, CanonicalFact], source_of: dict[uuid.UUID, str]
) -> bool:
    """True when every constrained operand resolved from an allowed source concept.

    Guards against an operand that is canonically correct but measures the wrong
    thing — Suncor's inventories-only cogs would overstate a derived gross profit.
    """
    for operand, allowed in rule.requires_source:
        if source_of.get(concepts[operand].id) not in allowed:
            return False
    return True

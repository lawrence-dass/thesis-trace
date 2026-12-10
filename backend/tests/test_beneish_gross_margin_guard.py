"""Beneish GMI's gross-margin basis (beneish_v2 `gross_margin_basis`, Ops 42).

Beneish defines gross margin as (Sales - COGS) / Sales. A filed gross profit is the
filer's own statement of that margin, so GMI uses it when both years have one. When
neither year has one, GMI rebuilds both margins from revenue and cogs, and the run is
annotated (never altered). Gross profit in only one year leaves the two margins on
different bases, so GMI is unavailable. Decided per pair of years: v1's any-year filer
test let QSR's FY2012-2014 gross profit validate its FY2017-2020 franchisor margins.
"""

from __future__ import annotations

import json
from decimal import Decimal as D
from pathlib import Path

from sqlalchemy import select

from app.models import Applicability, Model, ScoreRun, SignalStatus
from formulas.engine import load_spec
from pipeline.run import run_issuer
from scoring.beneish import compute_beneish
from scoring.facts import FactLookup
from tests.conftest import requires_db

FIXTURES = Path(__file__).parent / "fixtures"
MARGIN_REASON = "reports no gross profit for these two years"

# Cameco (CIK 0001009001), CAD, FY2016-2018 as stored from its 40-F filings. FY2016 and
# FY2017 CostOfSales leaves out depreciation the statement deducts above gross profit
# (FY2017: C$330.345M; filed gross profit C$436.274M, revenue - cogs C$766.619M).
CCJ = {
    2016: dict(cash_from_operations=312380000, cogs=1596235000, current_assets=2041833000,
               current_liabilities=469255000, depreciation=371689000, gross_profit=463480000,
               long_term_debt=1493327000, net_income=-59879000, ppe_net=4655586000,
               receivables=242482000, revenue=2431404000, sga=206652000, total_assets=8249198000),
    2017: dict(cash_from_operations=596050000, cogs=1390233000, current_assets=2135579000,
               current_liabilities=410994000, depreciation=330345000, gross_profit=436274000,
               long_term_debt=1494471000, net_income=-204718000, ppe_net=4191892000,
               receivables=396824000, revenue=2156852000, sga=163095000, total_assets=7778727000),
    2018: dict(cash_from_operations=667516000, cogs=1795913000, current_assets=2082726000,
               current_liabilities=875875000, depreciation=327973000, gross_profit=295748000,
               long_term_debt=996072000, net_income=166235000, ppe_net=3881926000,
               receivables=402350000, revenue=2091661000, sga=141552000, total_assets=8018636000),
}


def _lookup(rows: dict[int, dict], drop: tuple[tuple[str, int], ...] = ()) -> FactLookup:
    values = {(c, y): D(str(v)) for y, row in rows.items() for c, v in row.items()}
    for key in drop:
        values.pop(key, None)
    return FactLookup(values, {}, {})


def _beneish(rows, year, version="beneish_v2", drop=()):
    return compute_beneish(_lookup(rows, drop), year, load_spec(version), is_financial_sector=False)


def _gmi(result):
    return next(c for c in result.components if c.key == "gmi")


# --- Cameco: filed gross profit in both years -----------------------------------------

def test_ccj_fy2018_uses_filed_gross_margins_in_both_years() -> None:
    """Literals from independent arithmetic on the stored statement figures:
    GM2017 = 436,274 / 2,156,852 = 0.202273; GM2018 = 295,748 / 2,091,661 = 0.141394."""
    result = _beneish(CCJ, 2018)
    assert _gmi(result).value == 1.430563
    assert result.m_score == -2.353301
    assert result.band == "No manipulation flag"
    assert result.applicability is Applicability.computed
    assert set(_gmi(result).inputs) == {("gross_profit", 2018), ("revenue", 2018),
                                        ("gross_profit", 2017), ("revenue", 2017)}


def test_ccj_fy2017_uses_filed_gross_margins_in_both_years() -> None:
    """GM2016 = 463,480 / 2,431,404 = 0.190622; GM2017 = 0.202273."""
    result = _beneish(CCJ, 2017)
    assert _gmi(result).value == 0.9424
    assert result.m_score == -2.308201


def test_beneish_v1_still_reproduces_its_stored_runs() -> None:
    """A stored v1 run stays reproducible from its own spec (AD-5): v1 rebuilt both
    margins, which is what put FY2018 at -1.78136, a hair under the -1.78 flag."""
    fy2018 = _beneish(CCJ, 2018, "beneish_v1")
    assert (_gmi(fy2018).value, fy2018.m_score) == (2.513784, -1.78136)
    fy2017 = _beneish(CCJ, 2017, "beneish_v1")
    assert (_gmi(fy2017).value, fy2017.m_score) == (0.966402, -2.295528)


# --- Gross profit in neither year: rebuilt, annotated, unchanged ----------------------

def test_no_gross_profit_in_either_year_rebuilds_and_annotates() -> None:
    """QSR's shape. The margin is rebuilt exactly as v1 did, so M does not move; the
    run gains the caveat. Cameco's FY2017 rows without gross profit reproduce v1's
    rebuilt FY2017 result to the digit."""
    result = _beneish(CCJ, 2017, drop=(("gross_profit", 2016), ("gross_profit", 2017), ("gross_profit", 2018)))
    assert _gmi(result).value == 0.966402
    assert result.m_score == -2.295528
    assert result.applicability is Applicability.computed_with_caveat
    assert MARGIN_REASON in result.caveat_reason
    assert set(_gmi(result).inputs) == {("cogs", 2017), ("revenue", 2017), ("cogs", 2016), ("revenue", 2016)}


def test_gross_profit_in_an_unrelated_year_does_not_validate_this_pair() -> None:
    """v1's gap: QSR's FY2012-2014 gross profit validated its FY2017-2020 margins. Under
    v2, FY2016's gross profit says nothing about the FY2017/FY2018 pair."""
    result = _beneish(CCJ, 2018, drop=(("gross_profit", 2017), ("gross_profit", 2018)))
    assert result.m_score == -1.78136  # rebuilt, as v1
    assert MARGIN_REASON in result.caveat_reason


# --- Gross profit in only one year: no common basis --------------------------------

def test_gross_profit_in_only_one_year_makes_gmi_unavailable() -> None:
    for missing in (("gross_profit", 2017), ("gross_profit", 2018)):
        result = _beneish(CCJ, 2018, drop=(missing,))
        assert _gmi(result).status is SignalStatus.insufficient_data, missing
        assert _gmi(result).inputs == ()
        assert result.m_score is None and result.band is None


def test_zero_revenue_with_filed_gross_profit_is_insufficient() -> None:
    rows = {y: dict(r) for y, r in CCJ.items()}
    rows[2018]["revenue"] = 0
    result = _beneish(rows, 2018)
    assert _gmi(result).status is SignalStatus.insufficient_data
    assert result.m_score is None


def test_zero_filed_gross_profit_in_the_current_year_is_insufficient() -> None:
    """GM_t is GMI's denominator: a zero filed gross profit cannot be divided into."""
    rows = {y: dict(r) for y, r in CCJ.items()}
    rows[2018]["gross_profit"] = 0
    assert _gmi(_beneish(rows, 2018)).status is SignalStatus.insufficient_data


# --- Unaffected filers ---------------------------------------------------------------

def test_a_filer_whose_gross_profit_equals_revenue_less_cogs_is_unchanged() -> None:
    """Cameco from FY2018 on: CostOfSales includes depreciation, so filed gross profit
    and the rebuilt margin agree. Same FY2019 GMI under v1 and v2: 0.141394 / 0.129702
    (FY2019: 241,625 / 1,862,925)."""
    rows = {2018: CCJ[2018], 2019: dict(CCJ[2018], revenue=1862925000, cogs=1621300000, gross_profit=241625000)}
    assert _gmi(_beneish(rows, 2019)).value == _gmi(_beneish(rows, 2019, "beneish_v1")).value == 1.090145


def test_both_guards_accumulate_rather_than_overwrite() -> None:
    """A run can be both out of calibration and built on a rebuilt margin, and one
    explanation must never silently replace the other. Constructed facts: no live filer
    hits both."""
    base = {
        "revenue": 1000, "receivables": 100, "current_assets": 500, "ppe_net": 300,
        "total_assets": 1000, "depreciation": 50, "sga": 100, "current_liabilities": 200,
        "long_term_debt": 300, "net_income": 50, "cash_from_operations": 40,
    }
    # Gross margin collapses 10% -> 0.1%, so GMI = 100, far past the bound of 10.
    rows = {2022: dict(base, cogs=900), 2023: dict(base, cogs=999)}
    result = _beneish(rows, 2023)
    assert result.m_score is not None
    assert result.applicability is Applicability.computed_with_caveat
    assert "far outside its normal range" in result.caveat_reason, "calibration reason lost"
    assert MARGIN_REASON in result.caveat_reason, "margin reason lost"


# --- End to end on the trimmed fixtures ---------------------------------------------

async def _beneish_runs(db_session, cik: str) -> list[ScoreRun]:
    return list(
        (
            await db_session.execute(
                select(ScoreRun).where(ScoreRun.issuer_cik == cik, ScoreRun.model == Model.beneish)
            )
        ).scalars()
    )


def _margin_caveats(runs: list[ScoreRun]) -> list[ScoreRun]:
    return [r for r in runs if r.caveat_reason and MARGIN_REASON in r.caveat_reason]


@requires_db
async def test_zts_beneish_is_flagged_for_a_rebuilt_gross_margin(db_session) -> None:
    """ZTS never files a gross profit line (Story 12.1 finding 2)."""
    payload = json.loads((FIXTURES / "zts_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="ZTS")

    resolved = [r for r in await _beneish_runs(db_session, "0001555280") if r.aggregate_value is not None]
    assert resolved, "ZTS should produce an M-score"
    flagged = _margin_caveats(resolved)
    assert flagged == resolved
    assert all(r.applicability is Applicability.computed_with_caveat for r in flagged)


@requires_db
async def test_the_caveat_annotates_without_altering_the_m_score(db_session) -> None:
    """ZTS's hand-verified golden M-score must survive the caveat untouched."""
    payload = json.loads((FIXTURES / "zts_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="ZTS")

    runs = await _beneish_runs(db_session, "0001555280")
    fy2025 = [r for r in runs if r.fiscal_year == 2025 and r.aggregate_value is not None]
    assert fy2025, "expected a resolved FY2025 M-score for ZTS"
    assert _margin_caveats(fy2025), "the caveat must have fired on the score it leaves unaltered"
    assert float(fy2025[0].aggregate_value) == -2.447666, "golden M-score changed"


@requires_db
async def test_qsr_beneish_is_insufficient_without_a_whole_sga(db_session) -> None:
    """Ops 5. QSR's fixture years resolve SG&A from nothing: from FY2021 QSR reports
    G&A and advertising as separate lines, and G&A alone is not SG&A (us-gaap_v20).
    Insufficient, never a partial figure (AD-16), until QSR's own story."""
    payload = json.loads((FIXTURES / "qsr_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="QSR")

    runs = await _beneish_runs(db_session, "0001618756")
    assert runs, "QSR's Beneish runs must exist, so their emptiness means something"
    assert all(r.aggregate_value is None for r in runs)


@requires_db
async def test_shop_is_not_flagged_because_it_reports_gross_profit(db_session) -> None:
    payload = json.loads((FIXTURES / "shop_real_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="SHOP")

    runs = await _beneish_runs(db_session, "0001594805")
    assert not _margin_caveats(runs), [(r.fiscal_year, r.caveat_reason) for r in _margin_caveats(runs)]
    assert [r for r in runs if r.aggregate_value is not None], "SHOP should produce an M-score"


@requires_db
async def test_otex_is_not_flagged_because_it_reports_gross_profit(db_session) -> None:
    payload = json.loads((FIXTURES / "otex_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="OTEX")

    runs = await _beneish_runs(db_session, "0001002638")
    assert [r for r in runs if r.aggregate_value is not None], "OTEX should produce an M-score"
    assert not _margin_caveats(runs), [(r.fiscal_year, r.caveat_reason) for r in _margin_caveats(runs)]


@requires_db
async def test_suncor_beneish_does_not_resolve_at_all(db_session) -> None:
    """Suncor reports expenses by nature and tags no SG&A line, so SGAI never resolves
    and no M-score is produced. Its rebuilt margin is real but never reaches a score."""
    payload = json.loads((FIXTURES / "suncor_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="SU", is_capital_intensive=True)

    runs = await _beneish_runs(db_session, "0000311337")
    assert runs, "expected Beneish runs to exist even though none resolve"
    assert all(r.aggregate_value is None for r in runs)


@requires_db
async def test_rescore_brings_a_stale_first_year_beneish_run_onto_v2(db_session) -> None:
    """After Ops 42's dev rescore, seven first years (no prior year, so the scoreable-year
    loop never reaches them) were still current beneish_v1 runs. Only beneish_v1 is
    repaired: another version may belong to a newer deployment on the same database."""
    from datetime import date

    from app.models import CanonicalFact, Filing, Issuer
    from canonicalization.mappings import MAPPING_VERSION
    from scoring.rescore import _restore_stale_beneish

    cik, accession = "9999904201", "9999904201-15-000001"
    db_session.add(Issuer(cik=cik, ticker="STLB", name="Stale Beneish example"))
    db_session.add(Filing(accession_number=accession, issuer_cik=cik, form_type="40-F",
                          filing_date=date(2016, 3, 1), fiscal_year=2015, fiscal_year_end=date(2015, 12, 31)))
    await db_session.flush()
    old = ScoreRun(issuer_cik=cik, model=Model.beneish, fiscal_year=2015, formula_version="beneish_v1",
                   accession_number=accession, applicability=Applicability.computed)
    other = ScoreRun(issuer_cik=cik, model=Model.beneish, fiscal_year=2014, formula_version="beneish_newer_test",
                     accession_number=accession, applicability=Applicability.computed)
    db_session.add_all([old, other])
    for year in (2014, 2015):
        db_session.add(CanonicalFact(issuer_cik=cik, accession_number=accession, canonical_concept="revenue",
                                     fiscal_year=year, period_end=date(year, 12, 31), value=D("100"),
                                     unit="USD", mapping_version=MAPPING_VERSION))
    await db_session.commit()

    assert await _restore_stale_beneish(db_session, cik, scored_years=[]) == [2015]
    await db_session.commit()
    await db_session.refresh(old)
    await db_session.refresh(other)
    assert old.superseded is True and other.superseded is False
    current = (await db_session.execute(select(ScoreRun).where(
        ScoreRun.issuer_cik == cik, ScoreRun.model == Model.beneish, ScoreRun.fiscal_year == 2015,
        ScoreRun.superseded.is_(False)))).scalar_one()
    assert (current.formula_version, current.aggregate_value) == ("beneish_v2", None)
    assert await _restore_stale_beneish(db_session, cik, scored_years=[]) == []


@requires_db
async def test_rescore_command_repairs_a_genuinely_unscoreable_beneish_year(db_session, monkeypatch) -> None:
    """The command must wire the repair in: this issuer has only FY2015 facts, so
    normal scoring skips it. A helper-only test cannot catch a disconnected call.
    A second invocation must not add another repair or touch the other issuer/model.
    """
    from datetime import date

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models import CanonicalFact, Filing, Issuer
    from canonicalization.mappings import MAPPING_VERSION
    import scoring.rescore as rescore

    monkeypatch.setattr(rescore, "get_sessionmaker", lambda: async_sessionmaker(db_session.bind, expire_on_commit=False))
    cik, other_cik = "9999904202", "9999904203"
    old_runs = []
    for issuer_cik, ticker, model, version in (
        (cik, "SKIP", Model.beneish, "beneish_v1"),
        (other_cik, "KEEP", Model.beneish, "beneish_v1"),
    ):
        accession = f"{issuer_cik}-15-000001"
        db_session.add(Issuer(cik=issuer_cik, ticker=ticker, name=ticker))
        await db_session.flush()
        db_session.add(Filing(accession_number=accession, issuer_cik=issuer_cik, form_type="40-F",
                              filing_date=date(2016, 3, 1), fiscal_year=2015, fiscal_year_end=date(2015, 12, 31)))
        await db_session.flush()
        db_session.add(CanonicalFact(issuer_cik=issuer_cik, accession_number=accession, canonical_concept="revenue",
                                    fiscal_year=2015, period_end=date(2015, 12, 31), value=D("100"),
                                    unit="USD", mapping_version=MAPPING_VERSION))
        run = ScoreRun(issuer_cik=issuer_cik, model=model, fiscal_year=2015, formula_version=version,
                       accession_number=accession, applicability=Applicability.computed)
        db_session.add(run)
        old_runs.append(run)
    sloan = ScoreRun(issuer_cik=cik, model=Model.sloan, fiscal_year=2015, formula_version="sloan_v1",
                     accession_number=f"{cik}-15-000001", applicability=Applicability.computed)
    db_session.add(sloan)
    await db_session.commit()

    assert await rescore.rescore([cik]) == 1
    for run in [*old_runs, sloan]:
        await db_session.refresh(run)
    assert old_runs[0].superseded is True
    assert old_runs[1].superseded is False and sloan.superseded is False
    current = (await db_session.execute(select(ScoreRun).where(
        ScoreRun.issuer_cik == cik, ScoreRun.model == Model.beneish, ScoreRun.superseded.is_(False)
    ))).scalar_one()
    assert current.formula_version != "beneish_v1"
    assert current.aggregate_value is None
    before_ids = set((await db_session.execute(select(ScoreRun.id))).scalars())
    assert await rescore.rescore([cik]) == 0
    assert set((await db_session.execute(select(ScoreRun.id))).scalars()) == before_ids

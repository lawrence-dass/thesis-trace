"""Ops 37: an incomplete Piotroski year reaches the API as a range, never as a number.

Literal expectations throughout. The verdict test guards the regression this story
could have introduced: with no aggregate on the latest year, the old "newest year with
an aggregate" selection would have promoted an older complete year to the headline.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from api.repository import _spec_raw, get_company_changes, get_company_overview, score_evidence
from api.schemas import LensScoreOut, ScoreRangeOut
from api.score_history import histories_for_scores
from app.models import (
    Applicability, CanonicalFact, Filing, Issuer, Model, ScoreResult, ScoreRun, SignalStatus,
)
from canonicalization.mappings import MAPPING_VERSION
from explanation.template import _lens_sentences
from scoring.rescore import _restore_stale_piotroski
from sqlalchemy import select
from tests.conftest import requires_db
from trajectory.engine import trajectories_for_scores

P, F, U = SignalStatus.pass_, SignalStatus.fail, SignalStatus.insufficient_data
KEYS = (
    "roa_positive", "cfo_positive", "roa_increasing", "accruals", "leverage_decreasing",
    "current_ratio_increasing", "shares_not_diluted", "gross_margin_increasing",
    "asset_turnover_increasing",
)


def _results(*statuses, band=None):
    return [
        ScoreResult(model=Model.piotroski, signal_key=k, status=s,
                    band_label=band if k == "roa_positive" else None)
        for k, s in zip(KEYS, statuses, strict=True)
    ]


ZTS_2025 = (P, P, P, P, P, F, F, U, F)  # 5 met, 3 failed, gross margin unavailable


def test_range_for_partial_year_is_counted_from_stored_results():
    assert score_evidence("piotroski", None, _results(*ZTS_2025))[1] == ScoreRangeOut(
        low=5, high=6, passed=5, failed=3, unavailable=1,
        unavailable_signals=["Rising Gross Margin"],
    )


def test_no_range_for_complete_nothing_known_or_other_models():
    for value, statuses, expected in [
        (Decimal("6"), (P, P, P, P, P, P, F, F, F), (6, 3, 0)),
        (None, (U,) * 9, (0, 0, 9)),
    ]:
        coverage, score_range = score_evidence("piotroski", value, _results(*statuses))
        assert (coverage.passed, coverage.failed, coverage.unavailable) == expected
        assert score_range is None
    assert score_evidence("altman", None, _results(*ZTS_2025)) == (None, None)


def _range(low, high, unavailable=1):
    return ScoreRangeOut(low=low, high=high, passed=low, failed=9 - high, unavailable=unavailable,
                         unavailable_signals=["Rising Gross Margin"] * unavailable)


def _score(year, *, value=None, band=None, score_range=None):
    return LensScoreOut(
        model="piotroski", category="quality_health", fiscal_year=year,
        formula_version="piotroski_v2", aggregate_value=value,
        display_value=None if value is None else str(value), score_range=score_range,
        band_label=band, applicability="computed", signals=[],
    )


def test_history_counts_a_range_as_scored_and_continues_a_certain_band():
    history, = histories_for_scores([
        _score(2025, band="Middle", score_range=_range(5, 6)),
        _score(2024, value=6, band="Middle"),
        _score(2023, value=4, band="Middle"),
    ], _spec_raw)
    assert (history.latest_scored_fiscal_year, history.scored_count) == (2025, 3)
    assert history.reading == "Middle for 3 consecutive years through FY2025."
    latest = history.years[0]
    assert (latest.aggregate_value, latest.display_value, latest.missing_reason) == (None, None, None)
    assert (latest.score_range.low, latest.score_range.high) == (5, 6)


def test_history_streak_ends_at_a_range_whose_band_is_uncertain():
    history, = histories_for_scores([
        _score(2025, value=8, band="Strong"),
        _score(2024, band=None, score_range=_range(7, 8)),
        _score(2023, value=9, band="Strong"),
    ], _spec_raw)
    # FY2024 could be 7 (Middle) or 8 (Strong): it must not extend a Strong streak.
    assert history.reading == "Latest available score is from FY2025."


def test_history_nothing_known_year_is_a_gap_not_zero_weak():
    history, = histories_for_scores([_score(2015)], _spec_raw)
    year, = history.years
    assert (year.aggregate_value, year.band_label, year.score_range) == (None, None, None)
    assert year.missing_reason == "Insufficient data."
    assert history.scored_count == 0


def test_no_trend_arrow_on_either_side_of_a_range():
    traj = trajectories_for_scores([
        _score(2026, value=7, band="Middle"),
        _score(2025, band="Middle", score_range=_range(5, 6)),
        _score(2024, value=6, band="Middle"),
        _score(2023, value=4, band="Middle"),
    ])
    # Not "No prior year" (FY2025 and FY2026 both have one), and never a direction
    # computed from a bound.
    assert ("piotroski", 2025) not in traj
    assert ("piotroski", 2026) not in traj
    assert traj[("piotroski", 2024)].direction.value == "improving"


def test_explanation_states_the_bounds_and_whether_the_band_holds():
    certain, uncertain = (
        _lens_sentences(_score(2025, band="Middle", score_range=_range(5, 6)))[0],
        _lens_sentences(_score(2024, score_range=_range(7, 8)))[0],
    )
    assert certain.startswith(
        "Piotroski F-Score for FY2025 is between 5 and 6: 1 signal could not be evaluated, "
        "classified Middle whichever way the missing signal resolves."
    )
    assert uncertain.startswith(
        "Piotroski F-Score for FY2024 is between 7 and 8: 1 signal could not be evaluated, "
        "which could fall in more than one band."
    )


@requires_db
async def test_changes_print_a_range_not_a_drop_to_nothing(db_session):
    cik, accession = "9999903702", "9999903702-26-000001"
    db_session.add(Issuer(cik=cik, ticker="RCHG", name="Range change example"))
    db_session.add(Filing(accession_number=accession, issuer_cik=cik, form_type="10-K",
                          filing_date=date(2026, 2, 1), fiscal_year=2025, fiscal_year_end=date(2025, 12, 31)))
    await db_session.flush()
    since = datetime(2026, 1, 1, tzinfo=timezone.utc)
    runs = []
    for version, value, at in [("piotroski_v1", Decimal("5"), since - timedelta(days=1)),
                               ("piotroski_v2", None, since + timedelta(days=1))]:
        run = ScoreRun(issuer_cik=cik, model=Model.piotroski, fiscal_year=2025,
                       formula_version=version, accession_number=accession,
                       aggregate_value=value, applicability=Applicability.computed,
                       computed_at=at, superseded=False)
        db_session.add(run)
        await db_session.flush()
        for r in _results(*ZTS_2025, band="Middle"):
            r.score_run_id = run.id
            db_session.add(r)
        runs.append(run)
    runs[0].superseded, runs[0].superseded_by = True, runs[1].id
    await db_session.commit()

    changes = await get_company_changes(db_session, "RCHG", since=since)
    change, = [c for c in changes.run_changes if c.model == "piotroski"]
    assert (change.prior_display, change.current_display) == ("5", None)
    assert change.prior_coverage.unavailable == change.current_coverage.unavailable == 1
    assert "score_coverage_change" in change.kinds
    assert "aggregate_change" not in change.kinds
    assert change.prior_range is None
    assert (change.current_range.low, change.current_range.high) == (5, 6)
    assert change.version_caveat == (
        "Comparison spans a rule change (formula_version piotroski_v1 -> piotroski_v2), so a "
        "difference here may reflect a change in how ThesisTrace computes this score rather "
        "than a change in the company's filings."
    )


@requires_db
async def test_rescore_brings_a_stale_v1_run_onto_v2(db_session):
    """The seven '0, Weak' years were v1 runs the scoreable-year loop no longer reached."""
    cik, accession = "9999903703", "9999903703-15-000001"
    db_session.add(Issuer(cik=cik, ticker="STAL", name="Stale run example"))
    db_session.add(Filing(accession_number=accession, issuer_cik=cik, form_type="40-F",
                          filing_date=date(2016, 3, 1), fiscal_year=2015, fiscal_year_end=date(2015, 12, 31)))
    await db_session.flush()
    old = ScoreRun(issuer_cik=cik, model=Model.piotroski, fiscal_year=2015,
                   formula_version="piotroski_v1", accession_number=accession,
                   aggregate_value=Decimal("0"), applicability=Applicability.computed)
    db_session.add(old)
    await db_session.flush()
    for r in _results(U, U, U, U, U, U, U, U, U, band="Weak"):
        r.score_run_id = old.id
        db_session.add(r)
    # One current-year fact and no prior year: the shape of the seven first years.
    db_session.add(CanonicalFact(issuer_cik=cik, accession_number=accession, canonical_concept="net_income",
                                 fiscal_year=2015, period_end=date(2015, 12, 31), value=Decimal("100"),
                                 unit="USD", mapping_version=MAPPING_VERSION))
    await db_session.commit()

    # An overlapping newer deployment can leave a current run on another version.
    # It has canonical evidence too, so an overbroad selection would overwrite it.
    other = ScoreRun(issuer_cik=cik, model=Model.piotroski, fiscal_year=2014,
                     formula_version="piotroski_newer_test", accession_number=accession,
                     aggregate_value=Decimal("5"), applicability=Applicability.computed)
    db_session.add(other)
    db_session.add(CanonicalFact(issuer_cik=cik, accession_number=accession, canonical_concept="net_income",
                                 fiscal_year=2014, period_end=date(2014, 12, 31), value=Decimal("90"),
                                 unit="USD", mapping_version=MAPPING_VERSION))
    await db_session.commit()

    assert await _restore_stale_piotroski(db_session, cik, scored_years=[]) == [2015]
    await db_session.refresh(other)
    assert other.superseded is False
    await db_session.commit()
    await db_session.refresh(old)
    current = (await db_session.execute(select(ScoreRun).where(
        ScoreRun.issuer_cik == cik, ScoreRun.fiscal_year == 2015, ScoreRun.superseded.is_(False)))).scalar_one()
    assert old.superseded is True
    assert (current.formula_version, current.aggregate_value) == ("piotroski_v2", None)
    # A second pass finds nothing stale: the step is idempotent.
    assert await _restore_stale_piotroski(db_session, cik, scored_years=[]) == []


@requires_db
async def test_verdict_headlines_the_incomplete_latest_year_not_an_older_complete_one(db_session):
    cik, accession = "9999903701", "9999903701-26-000001"
    db_session.add(Issuer(cik=cik, ticker="RNGE", name="Range example"))
    db_session.add(Filing(accession_number=accession, issuer_cik=cik, form_type="10-K",
                          filing_date=date(2026, 2, 1), fiscal_year=2025, fiscal_year_end=date(2025, 12, 31)))
    await db_session.flush()
    for year, value, statuses, band in [
        (2025, None, ZTS_2025, "Middle"),
        (2024, Decimal("6"), (P, P, P, P, P, P, F, F, F), "Middle"),
    ]:
        run = ScoreRun(issuer_cik=cik, model=Model.piotroski, fiscal_year=year,
                       formula_version="piotroski_v2", accession_number=accession,
                       aggregate_value=value, applicability=Applicability.computed)
        db_session.add(run)
        await db_session.flush()
        for r in _results(*statuses, band=band):
            r.score_run_id = run.id
            db_session.add(r)
    await db_session.commit()

    overview = await get_company_overview(db_session, "RNGE")
    verdict, = [v for v in overview.verdict if v.model == "piotroski"]
    assert (verdict.fiscal_year, verdict.aggregate_value, verdict.display_value) == (2025, None, None)
    assert (verdict.score_range.low, verdict.score_range.high, verdict.band_label) == (5, 6, "Middle")
    assert verdict.missing_signals == ["gross_margin_increasing"]
    assert verdict.signal_coverage.unavailable == 1
    history, = [h for h in overview.model_histories if h.model == "piotroski"]
    assert [(y.signal_coverage.passed, y.signal_coverage.failed, y.signal_coverage.unavailable)
            for y in history.years] == [(5, 3, 1), (6, 3, 0)]

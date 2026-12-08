"""Ops 37: an incomplete Piotroski year reaches the API as a range, never as a number.

Literal expectations throughout. The verdict test guards the regression this story
could have introduced: with no aggregate on the latest year, the old "newest year with
an aggregate" selection would have promoted an older complete year to the headline.
"""

from datetime import date
from decimal import Decimal

from api.repository import _spec_raw, get_company_overview, score_range_for
from api.schemas import LensScoreOut, ScoreRangeOut
from api.score_history import histories_for_scores
from app.models import Applicability, Filing, Issuer, Model, ScoreResult, ScoreRun, SignalStatus
from tests.conftest import requires_db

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
    assert score_range_for("piotroski", None, _results(*ZTS_2025)) == ScoreRangeOut(
        low=5, high=6, passed=5, failed=3, unavailable=1,
        unavailable_signals=["Rising Gross Margin"],
    )


def test_no_range_for_complete_nothing_known_or_other_models():
    assert score_range_for("piotroski", Decimal("6"), _results(P, P, P, P, P, P, F, F, F)) is None
    assert score_range_for("piotroski", None, _results(U, U, U, U, U, U, U, U, U)) is None
    assert score_range_for("altman", None, _results(*ZTS_2025)) is None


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

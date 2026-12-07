"""Ops 21: literal history examples, including absent runs and stored versions."""

from datetime import date
from decimal import Decimal

from api.repository import _spec_raw, get_company_overview
from api.schemas import LensScoreOut, SignalOut
from app.models import Applicability, Filing, Issuer, Model, ScoreResult, ScoreRun, SignalStatus
from tests.conftest import requires_db
from api.score_history import histories_for_scores


def score(year, value, shown, *, model="altman", band="Grey", **overrides):
    return LensScoreOut(
        model=model, category="integrity" if model in ("beneish", "sloan") else "quality_health",
        fiscal_year=year, formula_version=overrides.pop("formula_version", f"{model}_v1"),
        aggregate_value=value, display_value=shown, band_label=band,
        applicability=overrides.pop("applicability", "computed"),
        signals=overrides.pop("signals", []), **overrides,
    )


def test_latest_scored_year_is_not_latest_observed_and_gaps_are_explicit():
    old = score(2022, 2.987, "2.987")
    missing = score(2025, None, None, band=None, signals=[SignalOut(
        signal_key="x4_market_value_equity", status="insufficient_data", value=None,
        band_label=None, provenance=[],
    )])
    history, = histories_for_scores([missing, old], _spec_raw)
    assert history.latest_scored_fiscal_year == 2022
    assert history.latest_observed_fiscal_year == 2025
    assert history.reading == "No score since FY2022; the most recent year, FY2025, has no score."
    assert (history.scored_count, history.total_count) == (1, 4)
    assert [(y.fiscal_year, y.aggregate_value, y.display_value, y.missing_reason) for y in history.years] == [
        (2025, None, None, "Insufficient data: missing Market Value of Equity."),
        (2024, None, None, "No stored run for this fiscal year."),
        (2023, None, None, "No stored run for this fiscal year."),
        (2022, 2.987, "2.987", None),
    ]
    assert history.years[-1].band_label == "Grey"
    assert [(b.label, b.above, b.min, b.max, b.below) for b in history.bands] == [
        ("Safe", 2.99, None, None, None), ("Grey", None, 1.81, 2.99, None),
        ("Distress", None, None, None, 1.81),
    ]


def test_zero_is_scored_and_caveat_never_alters_it():
    zero = score(2025, 0, "0", model="piotroski", band="Weak",
                 applicability="computed_with_caveat", caveat_reason="Filed costs are approximate.")
    # The positive control keeps a broken zero filter on an assertion path,
    # instead of mistaking a crash in the all-empty branch for a test verdict.
    prior = score(2024, 1, "1", model="piotroski", band="Weak")
    history, = histories_for_scores([zero, prior], _spec_raw)
    assert (history.latest_scored_fiscal_year, history.scored_count, history.total_count) == (2025, 2, 2)
    assert (history.years[0].aggregate_value, history.years[0].display_value) == (0, "0")
    assert history.years[0].applicability == "computed_with_caveat"
    assert zero.caveat_reason == "Filed costs are approximate."


def test_never_scored_and_excluded_have_no_invented_scored_fy():
    histories = histories_for_scores([
        score(2025, None, None, band=None),
        score(2024, None, None, model="beneish", band=None, applicability="excluded_out_of_scope"),
    ], _spec_raw)
    altman, beneish = histories
    assert altman.latest_scored_fiscal_year is None
    assert altman.reading == "No scored year is available. FY2025: Insufficient data."
    assert beneish.latest_scored_fiscal_year is None
    assert (beneish.scored_count, beneish.total_count) == (0, 2)
    assert beneish.years[0].missing_reason == "No stored run for this fiscal year."
    assert beneish.years[1].missing_reason == "Excluded from this model's scope."
    assert beneish.years[1].applicability == "excluded_out_of_scope"
    assert beneish.years[1].formula_version == "beneish_v1"
    assert beneish.years[0].formula_version is None
    assert beneish.years[0].applicability is None
    assert beneish.reading == "No scored year is available. FY2024: Excluded from this model's scope. No stored run for the most recent year, FY2025."


def test_band_streak_breaks_at_null_absent_year_or_changed_stored_band():
    history, = histories_for_scores([
        score(2025, 2.4, "2.40"), score(2024, 2.2, "2.20"),
        score(2023, None, None, band=None), score(2021, 2.1, "2.10"),
    ], _spec_raw)
    assert history.reading == "Grey for 2 consecutive years through FY2025."
    assert (history.scored_count, history.total_count) == (3, 5)
    changed, = histories_for_scores([
        score(2025, 2.4, "2.40"), score(2024, 4, "4.00", band="Safe"),
    ], _spec_raw)
    assert changed.reading == "Latest available score is from FY2025."


def test_historical_versions_keep_their_bands_and_disable_shared_shading():
    def versions(version):
        return {"bands": {"citation": "Published model", "classes": [
            {"label": "Grey", "min": 1.81 if version == "altman_v1" else 2.0, "max": 2.99}
        ]}}

    history, = histories_for_scores([
        score(2025, 2.4, "2.40"),
        score(2024, 1.95, "1.95", band="Historical distress", formula_version="altman_old"),
    ], versions)
    assert [(y.formula_version, y.band_label) for y in history.years] == [
        ("altman_v1", "Grey"), ("altman_old", "Historical distress"),
    ]
    assert history.bands == []
    assert history.bands_citation is None
    assert history.bands_unavailable_reason == "Shared band shading is omitted because historical formula versions use different band definitions."
    assert history.reading == "Latest available score is from FY2025."


def test_different_versions_with_identical_definitions_can_share_bands():
    history, = histories_for_scores([
        score(2025, 2.4, "2.40"), score(2024, 2.2, "2.20", formula_version="altman_equivalent"),
    ], lambda _: _spec_raw("altman_v1"))
    assert len(history.bands) == 3
    assert history.reading == "Grey for 2 consecutive years through FY2025."


def test_unknown_historical_spec_omits_shading_and_streak_without_losing_score():
    history, = histories_for_scores([
        score(2025, 2.987, "2.987", formula_version="altman_missing"),
        score(2024, 2.2, "2.20"),
    ], _spec_raw)
    assert history.years[0].display_value == "2.987"
    assert history.bands == []
    assert history.bands_unavailable_reason == "Shared band shading is unavailable because a historical formula's published bands are unavailable."
    assert history.reading == "Latest available score is from FY2025."
    assert histories_for_scores([], _spec_raw) == []


@requires_db
async def test_overview_history_uses_stored_decimal_formatter_and_preserves_yearly_content(db_session):
    cik, accession = "9999900206", "9999900206-25-000001"
    db_session.add(Issuer(cik=cik, ticker="HIST", name="History example"))
    db_session.add(Filing(accession_number=accession, issuer_cik=cik, form_type="10-K",
                          filing_date=date(2025, 3, 1), fiscal_year=2024, fiscal_year_end=date(2024, 12, 31)))
    await db_session.flush()
    for year, value, band in [(2025, None, None), (2023, Decimal("2.987"), "Grey"),
                              (2021, Decimal("10000000000.014999"), "Safe")]:
        run = ScoreRun(issuer_cik=cik, model=Model.altman, fiscal_year=year,
                       formula_version="altman_v1", accession_number=accession,
                       aggregate_value=value, applicability=Applicability.computed_with_caveat,
                       caveat_reason=f"Stored caveat FY{year}")
        db_session.add(run)
        await db_session.flush()
        db_session.add(ScoreResult(score_run_id=run.id, model=Model.altman,
                                  signal_key="x4_market_value_equity", value=value,
                                  status=SignalStatus.insufficient_data if value is None else SignalStatus.pass_,
                                  band_label=band))
    await db_session.commit()
    overview = await get_company_overview(db_session, "HIST")
    assert overview is not None
    history, = overview.model_histories
    assert (history.latest_scored_fiscal_year, history.latest_observed_fiscal_year) == (2023, 2025)
    assert (history.scored_count, history.total_count) == (2, 5)
    assert [(y.fiscal_year, y.display_value) for y in history.years] == [
        (2025, None), (2024, None), (2023, "2.987"), (2022, None), (2021, "10000000000.01"),
    ]
    assert len(overview.scores) == 3
    assert [(s.fiscal_year, s.display_value, s.caveat_reason) for s in overview.scores] == [
        (2025, None, "Stored caveat FY2025"), (2023, "2.987", "Stored caveat FY2023"),
        (2021, "10000000000.01", "Stored caveat FY2021"),
    ]
    assert all(s.signals[0].signal_key == "x4_market_value_equity" for s in overview.scores)
    assert all(s.trajectory is not None for s in overview.scores)

"""Story 5.2 — score-run diff engine (FR-22; AD-1, AD-6, AD-16, AD-19).

Builds score runs directly rather than through `scoring.runner`, so each test
pins exact values and `computed_at` instants. That independence is the point:
a diff engine verified by running the scorer would only prove the two agree,
not that the diff reports what actually changed.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.models import (
    Applicability,
    CanonicalFact,
    DataQualityIssue,
    Filing,
    IssueStatus,
    Issuer,
    Model,
    ScoreInput,
    ScoreResult,
    ScoreRun,
    SignalStatus,
)
from diff.engine import ChangeKind, _computed_without_inputs, diff_company_since
from tests.conftest import requires_db

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)   # prior endpoint
SINCE = datetime(2026, 2, 1, tzinfo=timezone.utc)  # the "last looked" pivot
T1 = datetime(2026, 3, 1, tzinfo=timezone.utc)   # current endpoint

ACC_OLD = "0000000000-24-000001"
ACC_NEW = "0000000000-25-000001"


async def _seed_issuer(session) -> str:
    cik = "0001594805"
    session.add(Issuer(cik=cik, ticker="TEST", name="Test Corp"))
    for acc, fy in ((ACC_OLD, 2024), (ACC_NEW, 2025)):
        session.add(
            Filing(
                accession_number=acc,
                issuer_cik=cik,
                form_type="10-K",
                filing_date=date(fy + 1, 2, 1),
                fiscal_year=fy,
                fiscal_year_end=date(fy, 12, 31),
            )
        )
    await session.flush()
    return cik


async def _add_run(
    session,
    cik: str,
    *,
    model: Model = Model.altman,
    fiscal_year: int = 2024,
    aggregate: Decimal | None = Decimal("2.5"),
    band: str | None = "Grey",
    computed_at: datetime = T0,
    superseded: bool = False,
    formula_version: str = "altman_v1",
    accession: str = ACC_OLD,
    applicability: Applicability = Applicability.computed,
    signals: dict[str, tuple[SignalStatus, Decimal | None]] | None = None,
) -> ScoreRun:
    run = ScoreRun(
        id=uuid.uuid4(),
        issuer_cik=cik,
        model=model,
        fiscal_year=fiscal_year,
        formula_version=formula_version,
        accession_number=accession,
        aggregate_value=aggregate,
        applicability=applicability,
        superseded=superseded,
        computed_at=computed_at,
    )
    session.add(run)
    await session.flush()
    # `_run_band_label` takes the first non-null band over signal_key order, so
    # the band-carrying signal is named to sort first.
    session.add(
        ScoreResult(
            score_run_id=run.id,
            model=model,
            signal_key="aggregate",
            value=aggregate,
            status=SignalStatus.pass_ if aggregate is not None else SignalStatus.insufficient_data,
            band_label=band,
        )
    )
    for key, (status, value) in (signals or {}).items():
        session.add(
            ScoreResult(
                score_run_id=run.id,
                model=model,
                signal_key=key,
                value=value,
                status=status,
                band_label=None,
            )
        )
    await session.flush()
    return run


async def _add_fact_input(
    session, cik: str, run: ScoreRun, *, signal_key: str, concept: str,
    value: Decimal, accession: str, fiscal_year: int = 2024,
    mapping_version: str = "concepts_v5",
) -> CanonicalFact:
    fact = CanonicalFact(
        id=uuid.uuid4(),
        issuer_cik=cik,
        accession_number=accession,
        canonical_concept=concept,
        fiscal_year=fiscal_year,
        period_end=date(fiscal_year, 12, 31),
        value=value,
        unit="USD",
        mapping_version=mapping_version,
    )
    session.add(fact)
    await session.flush()
    session.add(
        ScoreInput(score_run_id=run.id, signal_key=signal_key, canonical_fact_id=fact.id)
    )
    await session.flush()
    return fact


@requires_db
async def test_band_change_is_reported_separately_from_within_band_movement(db_session) -> None:
    """Crossing Grey -> Distress is a different event from moving inside Grey."""
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), band="Grey",
                   computed_at=T0, superseded=True)
    await _add_run(db_session, cik, aggregate=Decimal("1.2"), band="Distress", computed_at=T1)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    rd = diff.run_diffs[0]
    assert ChangeKind.band_change in rd.kinds
    assert ChangeKind.aggregate_change in rd.kinds
    assert rd.prior_band_label == "Grey"
    assert rd.current_band_label == "Distress"


@requires_db
async def test_within_band_movement_does_not_report_a_band_change(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), band="Grey",
                   computed_at=T0, superseded=True)
    await _add_run(db_session, cik, aggregate=Decimal("2.7"), band="Grey", computed_at=T1)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    rd = diff.run_diffs[0]
    assert ChangeKind.aggregate_change in rd.kinds
    assert ChangeKind.band_change not in rd.kinds


@requires_db
async def test_insufficient_to_value_is_coverage_gained_not_an_improvement(db_session) -> None:
    """AD-16: data arriving is not the company improving."""
    cik = await _seed_issuer(db_session)
    await _add_run(
        db_session, cik, computed_at=T0, superseded=True,
        signals={"roa": (SignalStatus.insufficient_data, None)},
    )
    await _add_run(
        db_session, cik, computed_at=T1,
        signals={"roa": (SignalStatus.pass_, Decimal("0.12"))},
    )
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    change = next(c for c in diff.run_diffs[0].signal_changes if c.signal_key == "roa")
    assert change.kind is ChangeKind.coverage_gained
    assert change.kind is not ChangeKind.signal_status_change


@requires_db
async def test_value_to_insufficient_is_coverage_lost_not_a_decline(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(
        db_session, cik, computed_at=T0, superseded=True,
        signals={"roa": (SignalStatus.pass_, Decimal("0.12"))},
    )
    await _add_run(
        db_session, cik, computed_at=T1,
        signals={"roa": (SignalStatus.insufficient_data, None)},
    )
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    change = next(c for c in diff.run_diffs[0].signal_changes if c.signal_key == "roa")
    assert change.kind is ChangeKind.coverage_lost


@requires_db
async def test_ordinary_pass_to_fail_is_a_status_change(db_session) -> None:
    """The coverage checks must not swallow a genuine pass -> fail."""
    cik = await _seed_issuer(db_session)
    await _add_run(
        db_session, cik, computed_at=T0, superseded=True,
        signals={"roa": (SignalStatus.pass_, Decimal("0.12"))},
    )
    await _add_run(
        db_session, cik, computed_at=T1,
        signals={"roa": (SignalStatus.fail, Decimal("-0.03"))},
    )
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    change = next(c for c in diff.run_diffs[0].signal_changes if c.signal_key == "roa")
    assert change.kind is ChangeKind.signal_status_change


@requires_db
async def test_newly_scored_year_is_its_own_kind(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, fiscal_year=2024, computed_at=T0)
    await _add_run(db_session, cik, fiscal_year=2025, computed_at=T1, accession=ACC_NEW)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    added = [rd for rd in diff.run_diffs if rd.fiscal_year == 2025]
    assert len(added) == 1
    assert added[0].kinds == [ChangeKind.scored_year_added]
    assert added[0].prior_run_id is None
    # FY2024 was current at `since` and is still the same row — not a change.
    assert not [rd for rd in diff.run_diffs if rd.fiscal_year == 2024]


@requires_db
async def test_no_prior_state_is_distinct_from_an_empty_diff(db_session) -> None:
    """FR-22: 'nothing to compare' must never render as 'nothing changed'."""
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T1)  # only run postdates `since`
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.no_prior_state is True
    assert diff.has_changes is False


@requires_db
async def test_unchanged_company_reports_no_changes_but_has_prior_state(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.no_prior_state is False
    assert diff.has_changes is False


@requires_db
async def test_nightly_rescore_with_identical_values_reports_nothing(db_session) -> None:
    """The daily cron supersedes every night; identical values are not news."""
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), band="Grey",
                   computed_at=T0, superseded=True)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), band="Grey", computed_at=T1)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.has_changes is False


@requires_db
async def test_formula_version_change_raises_a_caveat(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), formula_version="altman_v1",
                   computed_at=T0, superseded=True)
    await _add_run(db_session, cik, aggregate=Decimal("2.9"), formula_version="altman_v2",
                   computed_at=T1)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    caveat = diff.run_diffs[0].version_caveat
    assert caveat is not None
    assert "altman_v1 -> altman_v2" in caveat


@requires_db
async def test_mapping_version_change_raises_a_caveat(db_session) -> None:
    """mapping_version lives on canonical_facts, not on the run — still caveated."""
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, aggregate=Decimal("2.5"),
                           computed_at=T0, superseded=True)
    await _add_fact_input(db_session, cik, prior, signal_key="x1", concept="total_assets",
                          value=Decimal("100"), accession=ACC_OLD, mapping_version="concepts_v4")
    current = await _add_run(db_session, cik, aggregate=Decimal("2.9"), computed_at=T1)
    await _add_fact_input(db_session, cik, current, signal_key="x1", concept="total_assets",
                          value=Decimal("100"), accession=ACC_OLD, mapping_version="concepts_v5")
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    caveat = diff.run_diffs[0].version_caveat
    assert caveat is not None
    assert "concepts_v4 -> concepts_v5" in caveat


@requires_db
async def test_fact_change_carries_both_endpoints_with_provenance(db_session) -> None:
    """AD-19: a reported change must be auditable to both source filings.

    The two facts differ by `mapping_version` — one of the two ways a run's
    canonical inputs can differ; the other is an amendment superseding a fact
    under ONE mapping version, covered by
    `test_restatement_under_one_mapping_version_is_a_fact_change`.
    """
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True)
    await _add_fact_input(db_session, cik, prior, signal_key="x1", concept="total_assets",
                          value=Decimal("1000"), accession=ACC_OLD,
                          mapping_version="concepts_v4")
    current = await _add_run(db_session, cik, computed_at=T1, accession=ACC_NEW)
    await _add_fact_input(db_session, cik, current, signal_key="x1", concept="total_assets",
                          value=Decimal("1250"), accession=ACC_NEW,
                          mapping_version="concepts_v5")
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    fc = next(f for f in diff.run_diffs[0].fact_changes if f.canonical_concept == "total_assets")
    assert fc.prior_value == Decimal("1000")
    assert fc.current_value == Decimal("1250")
    assert fc.prior_provenance.accession_number == ACC_OLD
    assert fc.current_provenance.accession_number == ACC_NEW
    assert fc.prior_provenance.source_filing_form == "10-K"


@requires_db
async def test_restatement_under_one_mapping_version_is_a_fact_change(db_session) -> None:
    """The former `canonical_facts_amendment_gap`, now closed.

    Until 2026-09-02 this test pinned the OPPOSITE: `canonical_facts` was UNIQUE
    on (issuer, concept, fiscal_year, mapping_version) and the canonicalizer
    skipped any existing key, so a 10-K/A's restated value could never be
    inserted and `fact_change` was unreachable within one mapping version.

    Canonicalization now supersedes the prior row (AD-6's score_runs pattern,
    one layer down): the old fact stays, marked `superseded`, still referenced
    by the prior run's inputs; the restated fact takes the key. This engine
    must therefore report the restatement as a fact_change with BOTH endpoints
    auditable to their own filings (AD-19).
    """
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True)
    old_fact = await _add_fact_input(db_session, cik, prior, signal_key="x1",
                                     concept="total_assets", value=Decimal("1000"),
                                     accession=ACC_OLD)
    old_fact.superseded = True  # the amendment's pass supersedes before it inserts
    await db_session.flush()

    current = await _add_run(db_session, cik, computed_at=T1, accession=ACC_NEW)
    new_fact = await _add_fact_input(db_session, cik, current, signal_key="x1",
                                     concept="total_assets", value=Decimal("1250"),
                                     accession=ACC_NEW)  # same mapping_version
    old_fact.superseded_by = new_fact.id
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    fc = next(f for f in diff.run_diffs[0].fact_changes if f.canonical_concept == "total_assets")
    assert fc.prior_value == Decimal("1000")
    assert fc.current_value == Decimal("1250")
    assert fc.prior_provenance.accession_number == ACC_OLD
    assert fc.current_provenance.accession_number == ACC_NEW


@requires_db
async def test_a_second_current_fact_for_one_key_is_still_rejected(db_session) -> None:
    """The partial unique index holds the invariant the full constraint used to:
    exactly one NON-superseded fact per (issuer, concept, year, mapping_version).
    Supersession is the only way a second row gets in."""
    cik = await _seed_issuer(db_session)
    run = await _add_run(db_session, cik, computed_at=T1)
    await _add_fact_input(db_session, cik, run, signal_key="x1", concept="total_assets",
                          value=Decimal("1000"), accession=ACC_OLD)
    with pytest.raises(Exception) as excinfo:
        await _add_fact_input(db_session, cik, run, signal_key="x1", concept="total_assets",
                              value=Decimal("1250"), accession=ACC_NEW)
    assert "uq_canonical_facts_key" in str(excinfo.value)


@requires_db
async def test_data_quality_opened_and_closed_are_distinguished(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0)
    db_session.add(
        DataQualityIssue(
            accession_number=ACC_NEW, issue_type="identity_violation",
            status=IssueStatus.needs_review, raised_by="validation",
            created_at=T1, updated_at=T1,
        )
    )
    db_session.add(
        DataQualityIssue(
            accession_number=ACC_OLD, issue_type="ambiguous_selection",
            status=IssueStatus.resolved, raised_by="canonicalization",
            created_at=T0, updated_at=T1,
        )
    )
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    kinds = {c.issue_type: c.kind for c in diff.data_quality_changes}
    assert kinds["identity_violation"] is ChangeKind.data_quality_opened
    assert kinds["ambiguous_selection"] is ChangeKind.data_quality_closed


@requires_db
async def test_data_quality_untouched_since_the_pivot_is_not_reported(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0)
    db_session.add(
        DataQualityIssue(
            accession_number=ACC_OLD, issue_type="source_conflict",
            status=IssueStatus.needs_review, raised_by="validation",
            created_at=T0, updated_at=T0,
        )
    )
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.data_quality_changes == []


@requires_db
async def test_unknown_ticker_returns_none(db_session) -> None:
    await _seed_issuer(db_session)
    await db_session.commit()
    assert await diff_company_since(db_session, "NOPE", SINCE) is None


@requires_db
async def test_engine_band_matches_what_the_overview_page_shows(db_session) -> None:
    """Pins `_run_band_label` against the repository's own rule.

    Both derive the run's headline band as 'first non-null band_label over
    signal_key order'. If the overview's rule ever changes, this fails rather
    than the diff and the page silently disagreeing about the same run.
    """
    from api.repository import get_company_overview

    cik = await _seed_issuer(db_session)
    await _add_run(
        db_session, cik, model=Model.piotroski, aggregate=Decimal("7"), band="Strong",
        computed_at=T1, signals={"zz_last": (SignalStatus.pass_, Decimal("1"))},
    )
    await db_session.commit()

    overview = await get_company_overview(db_session, "TEST")
    page_band = next(s.band_label for s in overview.scores if s.model == "piotroski")

    from diff.engine import _run_band_label
    from sqlalchemy import select

    run = (await db_session.execute(select(ScoreRun))).scalars().first()
    results = (
        await db_session.execute(select(ScoreResult).where(ScoreResult.score_run_id == run.id))
    ).scalars().all()
    assert _run_band_label(results) == page_band


def test_engine_never_imports_scoring_or_formulas() -> None:
    """AD-1 / FR-22: the diff reads stored values, it never recomputes.

    A structural guard, not a style check. If the engine ever imported the
    scorer, a formula change would surface as a filing change and the diff
    would drift from what the overview page shows.
    """
    from pathlib import Path

    source = (Path(__file__).parent.parent / "diff" / "engine.py").read_text()
    for banned in ("from scoring", "import scoring", "from formulas", "import formulas"):
        assert banned not in source, f"diff/engine.py must not import: {banned}"


def test_coverage_kinds_are_not_directional() -> None:
    """Guards the vocabulary itself against a well-meaning future rename.

    `coverage_gained`/`coverage_lost` must never acquire improvement/decline
    wording — that would assert something the filing did not say.
    """
    for kind in (ChangeKind.coverage_gained, ChangeKind.coverage_lost):
        assert not any(
            word in kind.value for word in ("improve", "decline", "better", "worse", "up", "down")
        )


@requires_db
async def test_first_scoring_at_the_pivot_is_no_prior_state_not_no_change(db_session) -> None:
    """Regression: a state compared against ITSELF is not 'no change'.

    Found by rendering the page (Story 5.4). The default pivot is the filing's
    ingestion instant, and the pipeline scores a filing in the same run that
    ingests it, so a company's first-ever run routinely has
    `computed_at <= pivot`. `_runs_current_at` then returns that very row as
    its own predecessor, the comparison trivially finds nothing, and the UI
    would have said "No change since {date}" about a comparison that never
    happened.
    """
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=SINCE)  # first and only run, at the pivot
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.no_prior_state is True
    assert diff.has_changes is False


@requires_db
async def test_a_genuine_predecessor_is_still_compared(db_session) -> None:
    """The strict boundary must not swallow a real run predating the pivot."""
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, aggregate=Decimal("2.5"), band="Grey",
                   computed_at=T0, superseded=True)
    await _add_run(db_session, cik, aggregate=Decimal("1.1"), band="Distress", computed_at=T1)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.no_prior_state is False
    assert diff.has_changes is True


# Ops 17: Altman and Beneish runs written before Ops 17 computed every component but
# recorded no input facts. Found by the pre-review behaviour search: comparing one with
# a rescored run reported every input as appearing from nothing (dev: OTEX's default
# view, 725 fact rows across 50 runs, no figure moved).

PASS = SignalStatus.pass_


@requires_db
async def test_a_run_from_before_inputs_were_recorded_reports_no_fact_change(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0, superseded=True,
                   signals={"x3_ebit": (PASS, Decimal("0.2154"))})  # computed, no inputs
    current = await _add_run(db_session, cik, computed_at=T1,
                             signals={"x3_ebit": (PASS, Decimal("0.2154"))})
    for concept, value in (("ebit", Decimal("120")), ("total_assets", Decimal("1000"))):
        await _add_fact_input(db_session, cik, current, signal_key="x3_ebit", concept=concept,
                              value=value, accession=ACC_OLD)
    await db_session.commit()

    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert diff.no_prior_state is False
    assert diff.run_diffs == []  # nothing moved, so nothing to report
    assert diff.has_changes is False


@requires_db
async def test_the_same_holds_when_the_unrecorded_run_is_the_current_one(db_session) -> None:
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True,
                           signals={"x3_ebit": (PASS, Decimal("0.2154"))})
    await _add_fact_input(db_session, cik, prior, signal_key="x3_ebit", concept="ebit",
                          value=Decimal("120"), accession=ACC_OLD)
    await _add_run(db_session, cik, computed_at=T1, signals={"x3_ebit": (PASS, Decimal("0.2154"))})
    await db_session.commit()

    assert (await diff_company_since(db_session, "TEST", SINCE)).has_changes is False


@requires_db
async def test_an_insufficient_signal_gaining_coverage_still_reports_its_new_facts(db_session) -> None:
    """Control: an insufficient signal genuinely read nothing, so the facts it now
    reads are real news (and Piotroski relied on this before Ops 17)."""
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0, superseded=True,
                   signals={"x3_ebit": (SignalStatus.insufficient_data, None)})
    current = await _add_run(db_session, cik, computed_at=T1,
                             signals={"x3_ebit": (PASS, Decimal("0.2154"))})
    await _add_fact_input(db_session, cik, current, signal_key="x3_ebit", concept="ebit",
                          value=Decimal("120"), accession=ACC_OLD)
    await db_session.commit()

    rd = (await diff_company_since(db_session, "TEST", SINCE)).run_diffs[0]
    assert ChangeKind.coverage_gained in rd.kinds
    assert [(f.canonical_concept, f.prior_value, f.current_value) for f in rd.fact_changes] == [
        ("ebit", None, Decimal("120"))
    ]


@requires_db
async def test_a_real_value_change_beside_an_unrecorded_signal_is_still_reported(db_session) -> None:
    """Control: skipping one unrecorded signal must not hide another signal's change."""
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True,
                           signals={"x3_ebit": (PASS, Decimal("0.2154")), "x5_sales": (PASS, Decimal("0.17"))})
    await _add_fact_input(db_session, cik, prior, signal_key="x5_sales", concept="revenue",
                          value=Decimal("900"), accession=ACC_OLD,
                          mapping_version="concepts_v4")  # one live fact per version
    current = await _add_run(db_session, cik, computed_at=T1,
                             signals={"x3_ebit": (PASS, Decimal("0.2154")), "x5_sales": (PASS, Decimal("0.17"))})
    await _add_fact_input(db_session, cik, current, signal_key="x3_ebit", concept="ebit",
                          value=Decimal("120"), accession=ACC_OLD)
    await _add_fact_input(db_session, cik, current, signal_key="x5_sales", concept="revenue",
                          value=Decimal("950"), accession=ACC_NEW)
    await db_session.commit()

    rd = (await diff_company_since(db_session, "TEST", SINCE)).run_diffs[0]
    assert [(f.signal_key, f.prior_value, f.current_value) for f in rd.fact_changes] == [
        ("x5_sales", Decimal("900"), Decimal("950"))
    ]


@requires_db
@pytest.mark.parametrize("model", list(Model))
@pytest.mark.parametrize("removed", [False, True])
async def test_a_recorded_signal_still_reports_an_added_or_removed_input(db_session, model, removed) -> None:
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, model=model, computed_at=T0, superseded=True,
                           signals={"recorded": (PASS, Decimal("0.2154"))})
    current = await _add_run(db_session, cik, model=model, computed_at=T1,
                             signals={"recorded": (PASS, Decimal("0.2154"))})
    for run, version in ((prior, "concepts_v4"), (current, "concepts_v5")):
        await _add_fact_input(db_session, cik, run, signal_key="recorded", concept="ebit",
                              value=Decimal("120"), accession=ACC_OLD, mapping_version=version)
    await _add_fact_input(db_session, cik, prior if removed else current,
                          signal_key="recorded", concept="total_assets", value=Decimal("1000"),
                          accession=ACC_OLD)
    await db_session.commit()
    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert len(diff.run_diffs) == 1
    assert [(f.signal_key, f.canonical_concept, f.prior_value, f.current_value)
            for f in diff.run_diffs[0].fact_changes] == [
        ("recorded", "total_assets", Decimal("1000") if removed else None,
         None if removed else Decimal("1000")),
    ]


@requires_db
async def test_inputs_with_no_signal_result_are_not_treated_as_unrecorded(db_session) -> None:
    cik = await _seed_issuer(db_session)
    await _add_run(db_session, cik, computed_at=T0, superseded=True)
    current = await _add_run(db_session, cik, computed_at=T1)
    await _add_fact_input(db_session, cik, current, signal_key="no_result", concept="ebit",
                          value=Decimal("120"), accession=ACC_OLD)
    await db_session.commit()
    diff = await diff_company_since(db_session, "TEST", SINCE)
    assert len(diff.run_diffs) == 1
    assert [(f.signal_key, f.prior_value, f.current_value) for f in diff.run_diffs[0].fact_changes] == [
        ("no_result", None, Decimal("120")),
    ]


@pytest.mark.parametrize("model", list(Model))
def test_unknown_inputs_require_a_computed_result_and_zero_linked_facts(model) -> None:
    results = [
        ScoreResult(model=model, signal_key="unknown", status=SignalStatus.pass_),
        ScoreResult(model=model, signal_key="failed_condition", status=SignalStatus.fail),
        ScoreResult(model=model, signal_key="recorded", status=SignalStatus.pass_),
        ScoreResult(model=model, signal_key="missing", status=SignalStatus.insufficient_data),
    ]
    # Values are irrelevant here; only actual linked fact keys establish recording.
    facts = {"recorded|net_income|2024": (None, None), "no_result|ebit|2024": (None, None)}
    assert _computed_without_inputs(results, facts) == {"unknown", "failed_condition"}


@requires_db
async def test_a_signal_losing_coverage_still_reports_its_old_facts(db_session) -> None:
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True,
                           signals={"x3_ebit": (PASS, Decimal("0.2154"))})
    await _add_fact_input(db_session, cik, prior, signal_key="x3_ebit", concept="ebit",
                          value=Decimal("120"), accession=ACC_OLD)
    await _add_run(db_session, cik, computed_at=T1,
                   signals={"x3_ebit": (SignalStatus.insufficient_data, None)})
    await db_session.commit()
    rd = (await diff_company_since(db_session, "TEST", SINCE)).run_diffs[0]
    assert ChangeKind.coverage_lost in rd.kinds
    assert [(f.signal_key, f.prior_value, f.current_value) for f in rd.fact_changes] == [
        ("x3_ebit", Decimal("120"), None),
    ]


@requires_db
@pytest.mark.parametrize("removed", [False, True])
async def test_a_signal_present_at_only_one_endpoint_keeps_its_fact_change(db_session, removed) -> None:
    cik = await _seed_issuer(db_session)
    prior = await _add_run(db_session, cik, computed_at=T0, superseded=True,
                           signals={"x3_ebit": (PASS, Decimal("0.2154"))} if removed else {})
    current = await _add_run(db_session, cik, computed_at=T1,
                             signals={} if removed else {"x3_ebit": (PASS, Decimal("0.2154"))})
    await _add_fact_input(db_session, cik, prior if removed else current,
                          signal_key="x3_ebit", concept="ebit", value=Decimal("120"), accession=ACC_OLD)
    await db_session.commit()
    rd = (await diff_company_since(db_session, "TEST", SINCE)).run_diffs[0]
    assert [(f.signal_key, f.prior_value, f.current_value) for f in rd.fact_changes] == [
        ("x3_ebit", Decimal("120") if removed else None, None if removed else Decimal("120")),
    ]

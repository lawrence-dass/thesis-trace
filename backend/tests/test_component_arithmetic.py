"""Ops 13: each component's input and contribution, stored at write time and served.

Every expected value below is a literal worked by hand from the facts, never rebuilt
with the code under test (CLAUDE.md Story workflow rule 5).
"""

from __future__ import annotations

import importlib.util
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.deps import get_session
from api.repository import signal_kind_for
from api.schemas import SignalOut
from app.main import app
from app.models import (
    Applicability,
    Base,
    Filing,
    Issuer,
    Model,
    ScoreResult,
    ScoreRun,
    SignalStatus,
)
from explanation.score_format import format_component, format_published_constant
from formulas.engine import load_spec
from scoring.altman import compute_altman
from scoring.beneish import compute_beneish
from scoring.facts import FactLookup
from scoring.runner import score_altman, score_beneish, score_piotroski, score_sloan
from tests.conftest import TEST_DB_URL, requires_db
from tests.test_altman import _prepare as _prepare_shop

D = Decimal


def _facts(by_year: dict[int, dict[str, int]]) -> FactLookup:
    return FactLookup({(c, y): D(str(v)) for y, row in by_year.items() for c, v in row.items()}, {}, {})


# --- Altman -----------------------------------------------------------------------
# TA 300. X1 = (120-45)/300 = 0.25; X2 = 100/300 = 0.333333; X3 = 50/300 = 0.166667;
# X4 = (10 x 30)/200 = 1.5; X5 = 600/300 = 2. Each ratio is rounded to 6 places before
# it is weighted, so X2 x 1.4 = 0.4666662 -> 0.466666 and X3 x 3.3 = 0.5500011 -> 0.550001.
ALTMAN_FACTS = {
    2024: {
        "total_assets": 300, "current_assets": 120, "current_liabilities": 45,
        "retained_earnings": 100, "ebit": 50, "shares_outstanding": 10,
        "total_liabilities": 200, "revenue": 600,
    }
}
ALTMAN_EXPECTED = {
    "x1_working_capital": (D("0.250000"), D("0.300000")),
    "x2_retained_earnings": (D("0.333333"), D("0.466666")),
    "x3_ebit": (D("0.166667"), D("0.550001")),
    "x4_market_value_equity": (D("1.500000"), D("0.900000")),
    "x5_sales": (D("2.000000"), D("2.000000")),
}


def _altman(market_close=D("30")):
    return compute_altman(
        _facts(ALTMAN_FACTS), 2024, load_spec("altman_v1"),
        market_close=market_close, is_financial_sector=False, is_capital_intensive=False,
    )


def test_altman_keeps_the_rounded_ratio_it_multiplied_and_the_term_it_summed() -> None:
    result = _altman()
    got = {c.key: (c.input_value, c.contribution) for c in result.components}
    assert got == ALTMAN_EXPECTED
    # `value` keeps its meaning (the weighted term), so no existing reader changes.
    assert {c.key: c.value for c in result.components}["x3_ebit"] == 0.550001
    # Z is the sum of the stored terms: 0.3 + 0.466666 + 0.550001 + 0.9 + 2 = 4.216667.
    assert result.z_score == 4.216667


def test_an_uncomputed_altman_component_carries_no_arithmetic() -> None:
    result = _altman(market_close=None)
    x4 = next(c for c in result.components if c.key == "x4_market_value_equity")
    assert x4.status is SignalStatus.insufficient_data
    assert (x4.input_value, x4.contribution) == (None, None)
    x3 = next(c for c in result.components if c.key == "x3_ebit")
    assert (x3.input_value, x3.contribution) == (D("0.166667"), D("0.550001"))


# --- Beneish ----------------------------------------------------------------------
# Both years identical, so seven indices are exactly 1 and each contributes its own
# coefficient. TATA = (100 - 130)/900 = -0.033333; x 4.679 = -0.155965107 -> -0.155965.
# M = 2.36 - 0.155965107 - 4.84 = -2.635965107 -> -2.635965.
_BENEISH_YEAR = {
    "receivables": 100, "revenue": 1000, "cogs": 600, "current_assets": 400, "ppe_net": 300,
    "total_assets": 900, "depreciation": 50, "sga": 200, "current_liabilities": 150,
    "long_term_debt": 200, "net_income": 100, "cash_from_operations": 130, "gross_profit": 400,
}
BENEISH_EXPECTED = {
    "dsri": (D("1.000000"), D("0.920000")),
    "gmi": (D("1.000000"), D("0.528000")),
    "aqi": (D("1.000000"), D("0.404000")),
    "sgi": (D("1.000000"), D("0.892000")),
    "depi": (D("1.000000"), D("0.115000")),
    "sgai": (D("1.000000"), D("-0.172000")),
    "tata": (D("-0.033333"), D("-0.155965")),
    "lvgi": (D("1.000000"), D("-0.327000")),
}


def test_beneish_keeps_each_index_and_its_weighted_term() -> None:
    result = compute_beneish(
        _facts({2023: _BENEISH_YEAR, 2024: _BENEISH_YEAR}), 2024, load_spec("beneish_v1"),
        is_financial_sector=False,
    )
    got = {c.key: (c.input_value, c.contribution) for c in result.components}
    assert got == BENEISH_EXPECTED
    assert {c.key: c.value for c in result.components}["tata"] == -0.033333  # still the index
    assert result.m_score == -2.635965


# --- Formatting -------------------------------------------------------------------
@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ("0.011693", "0.0117"),
        ("16.947967", "16.9480"),
        ("-0.155965", "-0.1560"),
        ("0.000150", "0.0002"),  # half-even: up to the even digit
        ("0.000250", "0.0002"),  # half-even: down to the even digit
        ("-0.000040", "0.0000"),  # rounds to zero: no sign
    ],
)
def test_component_figures_print_four_places_half_even(stored, shown) -> None:
    assert format_component(D(stored)) == shown


def test_a_component_figure_is_never_formatted_from_a_float() -> None:
    with pytest.raises(TypeError):
        format_component(0.011693)  # type: ignore[arg-type]


@pytest.mark.parametrize(("published", "shown"), [(1.2, "1.2"), (1.0, "1"), (-4.84, "-4.84"), (0.920, "0.92"), (4.679, "4.679")])
def test_published_constants_print_as_the_spec_writes_them(published, shown) -> None:
    assert format_published_constant(published) == shown


def test_the_arithmetic_strings_travel_together() -> None:
    with pytest.raises(ValidationError):
        SignalOut(
            signal_key="x3_ebit", status="pass", value=0.550001, band_label=None, provenance=[],
            input_display="0.1667",
        )


def test_signal_kind_comes_from_the_spec_and_unknown_reads_as_component() -> None:
    assert signal_kind_for("piotroski_v1") == "condition"
    assert signal_kind_for("sloan_v1") == "condition"
    assert signal_kind_for("altman_v1") == "component"
    assert signal_kind_for("beneish_v1") == "component"
    assert signal_kind_for("no_such_spec_v1") == "component"


def test_a_spec_without_signal_kind_reads_as_component(monkeypatch) -> None:
    """A spec that exists but never declared the field (Ops 12 AC 5's other half)."""
    import api.repository as repository

    monkeypatch.setattr(repository, "_spec_raw", lambda _version: {"model": "future"})
    assert repository.signal_kind_for("future_v1") == "component"


# --- Through the real repository --------------------------------------------------
CIK = "0001594805"
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _run(model: Model, version: str, value: str | None, fy: int = 2024) -> ScoreRun:
    return ScoreRun(
        id=uuid.uuid4(), issuer_cik=CIK, model=model, fiscal_year=fy, formula_version=version,
        accession_number="0000000000-25-000001", aggregate_value=None if value is None else D(value),
        applicability=Applicability.computed, superseded=False, computed_at=T0,
    )


def _result(run: ScoreRun, key: str, status=SignalStatus.pass_, *, input_value=None, contribution=None, band=None):
    return ScoreResult(
        score_run_id=run.id, model=run.model, signal_key=key, status=status, band_label=band,
        value=None if contribution is None else D(contribution),
        input_value=None if input_value is None else D(input_value),
        contribution=None if contribution is None else D(contribution),
    )


@pytest_asyncio.fixture
async def overview():
    engine = create_async_engine(TEST_DB_URL)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with sm() as s:
        s.add(Issuer(cik=CIK, ticker="TEST", name="Test Corp"))
        s.add(Filing(
            accession_number="0000000000-25-000001", issuer_cik=CIK, form_type="10-K",
            filing_date=date(2025, 2, 1), fiscal_year=2024, fiscal_year_end=date(2024, 12, 31), created_at=T0,
        ))
        await s.flush()
        altman = _run(Model.altman, "altman_v1", "4.216667")
        legacy = _run(Model.altman, "altman_v1", "4.216667", fy=2023)  # written before Ops 13
        beneish = _run(Model.beneish, "beneish_v1", "-2.635965")
        piotroski = _run(Model.piotroski, "piotroski_v1", "4")
        s.add_all([altman, legacy, beneish, piotroski])
        await s.flush()
        s.add_all([
            _result(altman, "x3_ebit", input_value="0.166667", contribution="0.550001", band="Safe"),
            # Stored contribution deliberately off from input x weight (0.25 x 1.2 = 0.3000):
            # the API must print what the scorer stored, never multiply on read (AD-1).
            _result(altman, "x1_working_capital", input_value="0.250000", contribution="0.300060"),
            _result(altman, "x4_market_value_equity", SignalStatus.insufficient_data),
            ScoreResult(score_run_id=legacy.id, model=Model.altman, signal_key="x3_ebit",
                        status=SignalStatus.pass_, value=D("0.550001"), band_label="Safe"),
            _result(beneish, "tata", input_value="-0.033333", contribution="-0.155965",
                    band="No manipulation flag"),
            _result(piotroski, "cfo_positive", band="Weak"),
        ])
        await s.commit()

    async def _override():
        async with sm() as s:
            yield s

    app.dependency_overrides[get_session] = _override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        body = (await c.get("/api/companies/TEST/overview")).json()
    yield {(lens["model"], lens["fiscal_year"]): lens for lens in body["scores"]}
    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


def _arith(sig: dict) -> tuple:
    return sig["input_display"], sig["weight_display"], sig["contribution_display"]


@requires_db
async def test_the_api_serves_each_stored_component_as_display_strings(overview) -> None:
    assert len(overview) == 4
    altman = overview[("altman", 2024)]
    assert altman["signal_kind"] == "component"
    assert altman["constant_display"] is None
    sig = {s["signal_key"]: s for s in altman["signals"]}
    assert _arith(sig["x3_ebit"]) == ("0.1667", "3.3", "0.5500")
    assert _arith(sig["x1_working_capital"]) == ("0.2500", "1.2", "0.3001")
    assert _arith(sig["x4_market_value_equity"]) == (None, None, None)

    beneish = overview[("beneish", 2024)]
    assert beneish["signal_kind"] == "component"
    assert beneish["constant_display"] == "-4.84"
    assert _arith(beneish["signals"][0]) == ("-0.0333", "4.679", "-0.1560")


@requires_db
async def test_conditions_and_pre_ops_13_runs_carry_no_arithmetic(overview) -> None:
    piotroski = overview[("piotroski", 2024)]
    assert piotroski["signal_kind"] == "condition"
    assert piotroski["constant_display"] is None
    assert _arith(piotroski["signals"][0]) == (None, None, None)
    # A run the scorer wrote before Ops 13 has no stored input. It shows none, rather
    # than one rebuilt by dividing the rounded weighted term on read.
    assert _arith(overview[("altman", 2023)]["signals"][0]) == (None, None, None)


# --- The runner persists what the scorers produce ---------------------------------
@requires_db
async def test_the_runner_stores_component_arithmetic_and_leaves_conditions_empty(db_session) -> None:
    cik = await _prepare_shop(db_session)
    runs = {
        "altman": await score_altman(db_session, cik, 2024),
        "beneish": await score_beneish(db_session, cik, 2024),
        "piotroski": await score_piotroski(db_session, cik, 2024),
        "sloan": await score_sloan(db_session, cik, 2024),
    }
    rows = {}
    for model, run in runs.items():
        rows[model] = (
            await db_session.execute(select(ScoreResult).where(ScoreResult.score_run_id == run.id))
        ).scalars().all()
        assert rows[model], f"{model} wrote no results"

    for model in ("altman", "beneish"):
        computed = [r for r in rows[model] if r.status is SignalStatus.pass_]
        assert computed, f"the SHOP fixture computes no {model} component"
        assert all(r.input_value is not None and r.contribution is not None for r in computed)
    # Altman's contribution IS its stored value; Beneish's input IS its stored value.
    assert all(r.contribution == r.value for r in rows["altman"] if r.status is SignalStatus.pass_)
    assert all(r.input_value == r.value for r in rows["beneish"] if r.status is SignalStatus.pass_)
    for model in ("piotroski", "sloan"):
        assert all(r.input_value is None and r.contribution is None for r in rows[model])


@requires_db
async def test_the_runner_stores_each_pair_in_its_own_column(db_session, monkeypatch) -> None:
    """Codex round 1: presence and two identities let a runner that swapped input and
    contribution pass. The scorers here run on the hand-worked facts above, so every
    stored pair is a literal."""
    import scoring.runner as runner

    real_beneish = runner.compute_beneish
    monkeypatch.setattr(runner, "compute_altman", lambda *a, **k: _altman())
    monkeypatch.setattr(
        runner, "compute_beneish",
        lambda _facts_, _fy, spec, **k: real_beneish(
            _facts({2023: _BENEISH_YEAR, 2024: _BENEISH_YEAR}), 2024, spec, is_financial_sector=False
        ),
    )
    cik = await _prepare_shop(db_session)
    for score, expected in ((score_altman, ALTMAN_EXPECTED), (score_beneish, BENEISH_EXPECTED)):
        run = await score(db_session, cik, 2024)
        rows = (await db_session.execute(select(ScoreResult).where(ScoreResult.score_run_id == run.id))).scalars().all()
        assert len(rows) == len(expected)
        assert {r.signal_key: (r.input_value, r.contribution) for r in rows} == expected


# --- make rescore -----------------------------------------------------------------
async def _load_fixture(session, filename: str, ticker: str) -> str:
    import json

    from canonicalization.canonicalize import canonicalize_issuer
    from canonicalization.mappings import seed_concept_mappings
    from ingestion.company_facts import parse_company_facts
    from raw_store.repository import persist_company_facts

    parsed = parse_company_facts(json.loads((Path(__file__).parent / "fixtures" / filename).read_text()))
    await persist_company_facts(session, parsed, ticker=ticker)
    await seed_concept_mappings(session)
    await canonicalize_issuer(session, parsed.cik)
    return parsed.cik


@requires_db
async def test_rescore_scores_from_the_store_and_fails_when_it_scores_nothing(monkeypatch) -> None:
    """Pointed at the TEST database: get_sessionmaker() would otherwise read DATABASE_URL."""
    import scoring.rescore as rescore

    engine = create_async_engine(TEST_DB_URL)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(rescore, "get_sessionmaker", lambda: sm)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        assert await rescore.rescore([]) == 0  # empty store: nothing scored

        async with sm() as s:
            shop = await _prepare_shop(s)
            cpb = await _load_fixture(s, "cpb_company_facts.json", "CPB")
            await s.commit()
        assert await rescore.rescore(["9999999999"]) == 0  # a CIK the store does not hold
        only_shop = await rescore.rescore([shop])
        only_cpb = await rescore.rescore([cpb])
        assert only_shop > 0 and only_cpb > 0
        # Codex round 1: with no CIK given, EVERY populated issuer is rescored.
        assert await rescore.rescore([]) == only_shop + only_cpb
        async with sm() as s:
            live = (await s.execute(select(ScoreRun).where(ScoreRun.superseded.is_(False)))).scalars().all()
        assert {r.issuer_cik for r in live} == {shop, cpb}
        assert len(live) == only_shop + only_cpb
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


def test_rescore_exits_nonzero_when_nothing_was_scored(monkeypatch) -> None:
    import scoring.rescore as rescore

    async def none(_ciks):
        return 0

    async def some(_ciks):
        return 3

    monkeypatch.setattr(rescore, "rescore", none)
    assert rescore.main([]) == 1
    monkeypatch.setattr(rescore, "rescore", some)
    assert rescore.main([]) == 0


# --- The migration ----------------------------------------------------------------
def _migration():
    path = Path(__file__).resolve().parents[2] / "db/migrations/versions/e7b2c4a91f05_score_results_component_arithmetic.py"
    spec = importlib.util.spec_from_file_location("e7b2c4a91f05", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # If #159 (13.5b) merges first, this migration is re-parented onto its revision:
    # change this literal in the same commit (migration_parent_shared_by_ops_9_and_13_5b).
    assert module.down_revision == "9c993b00d588"
    return module


@requires_db
async def test_the_migration_round_trips_to_the_model(db_session) -> None:
    migration = _migration()
    connection = await db_session.connection()

    def roundtrip(sync_connection):
        migration.op = Operations(MigrationContext.configure(sync_connection))
        migration.downgrade()
        names = {c["name"] for c in inspect(sync_connection).get_columns("score_results")}
        assert {"input_value", "contribution"}.isdisjoint(names)
        migration.upgrade()
        columns = {c["name"]: c for c in inspect(sync_connection).get_columns("score_results")}
        assert set(columns) == set(ScoreResult.__table__.columns.keys())
        for name in ("input_value", "contribution"):
            assert columns[name]["nullable"] is True
            assert str(columns[name]["type"]) == "NUMERIC(28, 6)"

    await connection.run_sync(roundtrip)

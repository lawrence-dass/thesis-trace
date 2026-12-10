"""Ops 17 — Altman and Beneish components record the facts they read (AD-19).

Expected tuples are LITERALS, written from the formulas, never rebuilt from the scorer.
"""

from __future__ import annotations

from decimal import Decimal as D

import pytest

from sqlalchemy import func, select

from app.models import CanonicalFact, ScoreInput, SignalStatus
from formulas.engine import load_spec
from scoring.altman import compute_altman
from scoring.beneish import compute_beneish
from scoring.facts import FactLookup
from tests.conftest import requires_db
from tests.test_altman import _prepare as prepare_altman
from tests.test_beneish import _prepare as prepare_beneish

Y, P = 2024, 2023

ROW = {
    "total_assets": 1000, "current_assets": 400, "current_liabilities": 200,
    "retained_earnings": 300, "ebit": 120, "shares_outstanding": 50,
    "total_liabilities": 500, "revenue": 900, "receivables": 90, "cogs": 500,
    "ppe_net": 250, "depreciation": 40, "sga": 100, "net_income": 80,
    "cash_from_operations": 110, "long_term_debt": 150,
}


def _facts(missing: tuple[str, ...] = ()) -> FactLookup:
    return FactLookup(
        {(c, y): D(str(v)) for y in (Y, P) for c, v in ROW.items() if c not in missing}, {}, {}
    )


def _altman(facts, **kw):
    return compute_altman(
        facts, Y, load_spec("altman_v1"),
        market_close=kw.get("market_close", D("10")),
        is_financial_sector=kw.get("financial", False),
        is_capital_intensive=False,
    )


def _inputs(components) -> dict:
    return {c.key: c.inputs for c in components}


ALTMAN_INPUTS = {
    "x1_working_capital": (("current_assets", 2024), ("current_liabilities", 2024), ("total_assets", 2024)),
    "x2_retained_earnings": (("retained_earnings", 2024), ("total_assets", 2024)),
    "x3_ebit": (("ebit", 2024), ("total_assets", 2024)),
    "x4_market_value_equity": (("shares_outstanding", 2024), ("total_liabilities", 2024)),
    "x5_sales": (("revenue", 2024), ("total_assets", 2024)),
}

BENEISH_INPUTS = {
    "dsri": (("receivables", 2024), ("revenue", 2024), ("receivables", 2023), ("revenue", 2023)),
    "gmi": (("revenue", 2024), ("cogs", 2024), ("revenue", 2023), ("cogs", 2023)),
    "aqi": (("current_assets", 2024), ("ppe_net", 2024), ("total_assets", 2024),
            ("current_assets", 2023), ("ppe_net", 2023), ("total_assets", 2023)),
    "sgi": (("revenue", 2024), ("revenue", 2023)),
    "depi": (("depreciation", 2024), ("ppe_net", 2024), ("depreciation", 2023), ("ppe_net", 2023)),
    "sgai": (("sga", 2024), ("revenue", 2024), ("sga", 2023), ("revenue", 2023)),
    "tata": (("net_income", 2024), ("cash_from_operations", 2024), ("total_assets", 2024)),
    "lvgi": (("current_liabilities", 2024), ("long_term_debt", 2024), ("total_assets", 2024),
             ("current_liabilities", 2023), ("long_term_debt", 2023), ("total_assets", 2023)),
}
# beneish_v2 (Ops 42): with gross profit in both years, GMI reads it instead of cogs.
BENEISH_V2_INPUTS = {
    **BENEISH_INPUTS,
    "gmi": (("gross_profit", 2024), ("revenue", 2024), ("gross_profit", 2023), ("revenue", 2023)),
}


def test_altman_components_record_each_fact_they_read() -> None:
    assert _inputs(_altman(_facts()).components) == ALTMAN_INPUTS


def test_an_insufficient_altman_component_records_nothing() -> None:
    no_price = _inputs(_altman(_facts(), market_close=None).components)
    assert no_price["x4_market_value_equity"] == ()
    no_ebit = _altman(_facts(missing=("ebit",))).components
    x3 = next(c for c in no_ebit if c.key == "x3_ebit")
    assert x3.status == SignalStatus.insufficient_data and x3.inputs == ()


def test_a_financial_sector_altman_records_nothing() -> None:
    assert set(_inputs(_altman(_facts(), financial=True).components).values()) == {()}


def test_beneish_indices_record_each_fact_they_read() -> None:
    result = compute_beneish(_facts(), Y, load_spec("beneish_v1"), is_financial_sector=False)
    # Compared as sets: read order is incidental (DEPI reads year t-1 first).
    expected = BENEISH_INPUTS
    got = _inputs(result.components)
    assert {k: set(v) for k, v in got.items()} == {k: set(v) for k, v in expected.items()}
    assert all(len(v) == len(set(v)) for v in got.values())  # no fact cited twice


def test_beneish_v2_gmi_cites_the_margin_basis_it_used() -> None:
    """Ops 42: GMI cites gross profit when both years have it, and cogs when neither does."""
    rebuilt = compute_beneish(_facts(), Y, load_spec("beneish_v2"), is_financial_sector=False)
    assert set(_inputs(rebuilt.components)["gmi"]) == set(BENEISH_INPUTS["gmi"])

    values = {(c, y): D(str(v)) for y in (Y, P) for c, v in ROW.items()}
    values.update({("gross_profit", Y): D("400"), ("gross_profit", P): D("400")})
    filed = compute_beneish(FactLookup(values, {}, {}), Y, load_spec("beneish_v2"), is_financial_sector=False)
    assert set(_inputs(filed.components)["gmi"]) == set(BENEISH_V2_INPUTS["gmi"])


def test_an_insufficient_beneish_index_records_nothing() -> None:
    result = compute_beneish(
        _facts(missing=("sga",)), Y, load_spec("beneish_v1"), is_financial_sector=False
    )
    sgai = next(c for c in result.components if c.key == "sgai")
    assert sgai.status == SignalStatus.insufficient_data and sgai.inputs == ()


async def _links(db_session, run_id) -> dict[str, int]:
    rows = (
        await db_session.execute(
            select(ScoreInput.signal_key, func.count())
            .where(ScoreInput.score_run_id == run_id, ScoreInput.canonical_fact_id.is_not(None))
            .group_by(ScoreInput.signal_key)
        )
    ).all()
    return dict(rows)


@requires_db
async def test_the_runner_links_altman_facts_and_keeps_the_price_link(db_session) -> None:
    from scoring.runner import score_altman

    cik = await prepare_altman(db_session)
    run = await score_altman(db_session, cik, 2024)
    links = await _links(db_session, run.id)
    assert sum(links.values()) > 0  # count first: an empty store must fail, not pass
    assert links == {
        "x1_working_capital": 3, "x2_retained_earnings": 2, "x3_ebit": 2,
        "x4_market_value_equity": 2, "x5_sales": 2,
    }
    price = (
        await db_session.execute(
            select(ScoreInput).where(
                ScoreInput.score_run_id == run.id, ScoreInput.market_price_id.is_not(None)
            )
        )
    ).scalars().all()
    assert [p.signal_key for p in price] == ["x4_market_value_equity"]
    assert price[0].canonical_fact_id is None  # the price row stays its own row
    assert await _fact_identities(db_session, run.id) == {k: set(v) for k, v in ALTMAN_INPUTS.items()}


@requires_db
async def test_the_runner_links_beneish_facts(db_session) -> None:
    from scoring.runner import score_beneish

    cik = await prepare_beneish(db_session)
    run = await score_beneish(db_session, cik, 2024)
    links = await _links(db_session, run.id)
    assert sum(links.values()) > 0
    # The fixture computes all eight indices (test_beneish asserts it): one row per
    # distinct (concept, year) each index read.
    assert links == {"dsri": 4, "gmi": 4, "aqi": 6, "sgi": 2, "depi": 4, "sgai": 4, "tata": 3, "lvgi": 6}
    assert await _fact_identities(db_session, run.id) == {k: set(v) for k, v in BENEISH_V2_INPUTS.items()}


async def _fact_identities(session, run_id) -> dict:
    rows = (await session.execute(
        select(ScoreInput.signal_key, CanonicalFact.canonical_concept, CanonicalFact.fiscal_year)
        .join(CanonicalFact, CanonicalFact.id == ScoreInput.canonical_fact_id)
        .where(ScoreInput.score_run_id == run_id)
    )).all()
    assert rows
    identities: dict = {}
    for signal, concept, year in rows:
        identities.setdefault(signal, set()).add((concept, year))
    return identities


@pytest.mark.parametrize("key", list(ALTMAN_INPUTS))
def test_altman_declared_inputs_match_its_actual_missing_fact_dependencies(key) -> None:
    # X1 reads working capital outside component(), and TA is cached before all
    # five components. Removing each fact independently checks those dependencies
    # against the literal citation list, rather than another declaration in code.
    expected = {concept for concept, _year in ALTMAN_INPUTS[key]}
    for concept in ROW:
        component = next(c for c in _altman(_facts(missing=(concept,))).components if c.key == key)
        if concept in expected:
            assert component.status == SignalStatus.insufficient_data, (key, concept)
            assert component.inputs == ()
        else:
            assert component.status == SignalStatus.pass_, (key, concept)
            assert component.inputs == ALTMAN_INPUTS[key]

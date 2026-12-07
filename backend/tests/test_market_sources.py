"""Ops 17 AC 4 — the overview serves each component's non-filing sources.

Altman's runner links a resolved FYE close (and FX rate), even if X4 cannot consume
it. The market-source query checks the matching result before serving that link.
The filing-provenance query joins canonical facts instead. Expectations are literals.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
import importlib.util
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from sqlalchemy import delete, select, update

from api.repository import _market_sources_for_runs, _plain_decimal, get_company_overview
from api.deps import get_session
from app.main import app
from app.models import Applicability, CanonicalFact, ScoreInput, ScoreResult, SignalStatus
from raw_store.fx_rates import upsert_fx_rate
from scoring.runner import score_altman, score_beneish
from tests.conftest import requires_db
from tests.test_altman import _prepare


def test_plain_decimal_drops_trailing_zeros_but_keeps_two_places() -> None:
    assert _plain_decimal(Decimal("106.200000")) == "106.20"
    assert _plain_decimal(Decimal("1.35320000")) == "1.3532"
    assert _plain_decimal(Decimal("100.000000")) == "100.00"
    assert _plain_decimal(Decimal("0.123456")) == "0.123456"  # never rounds
    assert _plain_decimal(1.4389) == "1.4389"  # a float still in the identity map


async def _x4(db_session):
    overview = await get_company_overview(db_session, "SHOP")
    altman = next(s for s in overview.scores if s.model == "altman" and s.fiscal_year == 2024)
    return {sig.signal_key: sig for sig in altman.signals}


@requires_db
async def test_a_usd_filer_cites_the_tiingo_close_on_x4_only(db_session) -> None:
    cik = await _prepare(db_session)  # SHOP fixture, close 106.20 on 2024-12-31
    await score_altman(db_session, cik, 2024)

    signals = await _x4(db_session)
    assert len(signals) == 5  # count first: an empty overview must fail
    assert [m.model_dump() for m in signals["x4_market_value_equity"].market_sources] == [
        {"kind": "market_price", "source": "tiingo", "date": "2024-12-31", "value_display": "106.20 USD"}
    ]
    assert all(signals[k].market_sources == [] for k in signals if k != "x4_market_value_equity")
    # The price never leaks into the filing provenance list (it has no accession).
    assert all(p.accession_number for p in signals["x4_market_value_equity"].provenance)
    assert len(signals["x4_market_value_equity"].provenance) == 2  # shares, liabilities


@requires_db
async def test_a_converted_price_also_cites_its_fx_rate(db_session) -> None:
    cik = await _prepare(db_session)
    run = await score_altman(db_session, cik, 2024)
    fx = await upsert_fx_rate(db_session, currency_pair="USDCAD", rate_date=date(2024, 12, 31), rate=1.4389)
    link = (
        await db_session.execute(
            select(ScoreInput).where(ScoreInput.score_run_id == run.id, ScoreInput.market_price_id.is_not(None))
        )
    ).scalar_one()
    link.fx_rate_id = fx.id  # what the runner writes for a CAD reporter
    await db_session.flush()

    signals = await _x4(db_session)
    assert [m.model_dump() for m in signals["x4_market_value_equity"].market_sources] == [
        {"kind": "market_price", "source": "tiingo", "date": "2024-12-31", "value_display": "106.20 USD"},
        {"kind": "fx_rate", "source": "bank_of_canada", "date": "2024-12-31", "value_display": "1 USD = 1.4389 CAD"},
    ]


@requires_db
@pytest.mark.parametrize("reason", ["excluded", "missing_shares"])
async def test_an_uncomputed_x4_does_not_cite_a_resolved_but_unused_price(db_session, reason) -> None:
    cik = await _prepare(db_session, is_financial=reason == "excluded")
    if reason == "missing_shares":
        await db_session.execute(
            update(CanonicalFact).where(
                CanonicalFact.issuer_cik == cik,
                CanonicalFact.canonical_concept == "shares_outstanding",
                CanonicalFact.fiscal_year == 2024,
            ).values(superseded=True)
        )
    run = await score_altman(db_session, cik, 2024)
    # Existing runs can retain the price the runner resolved before computation.
    # Preserve that storage contract; the API must distinguish it from a used input.
    links = (await db_session.execute(select(ScoreInput).where(
        ScoreInput.score_run_id == run.id, ScoreInput.market_price_id.is_not(None),
    ))).scalars().all()
    assert len(links) == 1
    signals = await _x4(db_session)
    assert len(signals) == 5
    x4 = signals["x4_market_value_equity"]
    assert x4.status == "insufficient_data"
    if reason == "excluded":
        assert run.applicability == Applicability.excluded_out_of_scope
    assert x4.market_sources == []
    assert x4.model_dump()["market_sources"] == []  # field presence drives AC 6


@requires_db
async def test_the_http_overview_keeps_empty_market_sources_fields(db_session) -> None:
    cik = await _prepare(db_session)
    await score_altman(db_session, cik, 2024)
    await score_beneish(db_session, cik, 2024)
    # An HTTP read starts its own read-only snapshot, after pipeline writes commit.
    await db_session.commit()

    async def override_session():
        yield db_session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/companies/SHOP/overview")
        assert response.status_code == 200
        scores = response.json()["scores"]
        assert len(scores) == 2
        assert sum(len(score["signals"]) for score in scores) == 13
        for score in scores:
            for signal in score["signals"]:
                assert "market_sources" in signal
                if signal["signal_key"] != "x4_market_value_equity":
                    assert signal["market_sources"] == []
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@requires_db
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data", "no_result"])
async def test_market_api_and_sweep_require_a_computed_result(db_session, monkeypatch, status) -> None:
    cik = await _prepare(db_session)
    run = await score_altman(db_session, cik, 2024)
    x4 = (await db_session.execute(select(ScoreResult).where(
        ScoreResult.score_run_id == run.id, ScoreResult.signal_key == "x4_market_value_equity",
    ))).scalar_one()
    if status == "no_result":
        await db_session.execute(delete(ScoreResult).where(ScoreResult.id == x4.id))
    else:
        x4.status = SignalStatus(status)
    await db_session.flush()

    # The orphaned price row is deliberately retained: legacy data need not have
    # a result row, and neither consumer may turn that into a used-input claim.
    links = (await db_session.execute(select(ScoreInput).where(
        ScoreInput.score_run_id == run.id, ScoreInput.market_price_id.is_not(None),
    ))).scalars().all()
    assert len(links) == 1
    api_sources = await _market_sources_for_runs(db_session, [run.id])

    path = Path(__file__).resolve().parents[2] / "scripts/check_market_sources.py"
    module_spec = importlib.util.spec_from_file_location("market_source_sweep", path)
    sweep = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(sweep)

    @asynccontextmanager
    async def borrowed_session():
        yield db_session

    monkeypatch.setattr(sweep, "get_sessionmaker", lambda: borrowed_session)
    expected_links, _tickers = await sweep.stored_links()
    if status in ("pass", "fail"):
        literal = [{"kind": "market_price", "source": "tiingo", "date": "2024-12-31",
                    "value_display": "106.20 USD"}]
        assert {k: [source.model_dump() for source in v] for k, v in api_sources.items()} == {
            (run.id, "x4_market_value_equity"): literal,
        }
        assert expected_links == {("SHOP", "altman", 2024, "x4_market_value_equity"): literal}
    else:
        assert api_sources == {}
        assert expected_links == {}
    overview = await get_company_overview(db_session, "SHOP")
    assert len(overview.scores) == 1
    signals = overview.scores[0].signals
    assert len(signals) == (4 if status == "no_result" else 5)
    if status == "no_result":
        assert "x4_market_value_equity" not in {signal.signal_key for signal in signals}
    elif status == "insufficient_data":
        assert next(signal for signal in signals if signal.signal_key == "x4_market_value_equity").market_sources == []

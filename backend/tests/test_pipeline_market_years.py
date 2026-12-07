"""Ops 35: market observations reach the canonical year through their real callers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select

from app.models import MarketPrice, Model, ScoreInput, ScoreRun
from pipeline.run import _fx_rates_for, _fye_prices_for, run_issuer
from tests.conftest import requires_db


def _colliding_payload() -> dict:
    return {
        "cik": 1045810, "entityName": "Synthetic financial filer",
        "facts": {"us-gaap": {"Revenues": {"units": {"CAD": [
            {"accn": "0001045810-10-000012", "form": "10-K", "fp": "FY", "fy": 2010,
             "start": "2009-02-01", "end": "2010-01-31", "filed": "2010-03-16", "val": 100},
            {"accn": "0001045810-11-000015", "form": "10-K", "fp": "FY", "fy": 2010,
             "start": "2010-02-01", "end": "2011-01-30", "filed": "2011-03-16", "val": 200},
        ]}}}},
    }


async def test_price_fetch_returns_both_canonical_years_and_observed_dates(monkeypatch) -> None:
    import app.config
    import ingestion.tiingo

    monkeypatch.setattr(app.config, "get_settings", lambda: SimpleNamespace(tiingo_api_key="offline"))
    fetch = AsyncMock(return_value=[
        {"date": "2010-01-29T00:00:00Z", "close": 11.0},
        {"date": "2011-01-28T00:00:00Z", "close": 23.76},
    ])
    monkeypatch.setattr(ingestion.tiingo, "fetch_eod_prices", fetch)

    prices = await _fye_prices_for(_colliding_payload(), "SYN")

    assert prices == {
        2010: (date(2010, 1, 29), 11.0),
        2011: (date(2011, 1, 28), 23.76),
    }
    fetch.assert_awaited_once_with("SYN", date(2010, 1, 21), date(2011, 1, 30))


async def test_fx_fetch_returns_both_canonical_years_and_observed_dates(monkeypatch) -> None:
    import ingestion.fx

    fetch = AsyncMock(return_value=[
        {"date": "2010-01-29", "rate": 1.07},
        {"date": "2011-01-28", "rate": 0.999},
    ])
    monkeypatch.setattr(ingestion.fx, "fetch_usd_cad_rates", fetch)

    rates = await _fx_rates_for(_colliding_payload(), "CAD")

    assert rates == {
        2010: (date(2010, 1, 29), 1.07),
        2011: (date(2011, 1, 28), 0.999),
    }
    fetch.assert_awaited_once_with(date(2010, 1, 21), date(2011, 1, 30))


@requires_db
async def test_colliding_labels_keep_market_rows_and_the_altman_scoring_gate(db_session) -> None:
    payload = json.loads((Path(__file__).parent / "fixtures/shop_company_facts.json").read_text())
    # Both originals carry fy=2023, while their statement periods remain 2023/2024.
    for concepts in payload["facts"].values():
        for concept in concepts.values():
            for entries in concept["units"].values():
                for entry in entries:
                    entry["fy"] = 2023
    summary = await run_issuer(
        db_session, payload, ticker="SHOP", reporting_currency="USD",
        fye_prices={
            2023: (date(2023, 12, 29), 77.90),
            2024: (date(2024, 12, 31), 100.0),
        },
    )

    assert summary["scored_years"] == [2024]
    assert summary["scored"]["altman"] == [2024]
    prices = list((await db_session.execute(
        select(MarketPrice).where(MarketPrice.issuer_cik == "0001594805")
        .order_by(MarketPrice.price_date)
    )).scalars())
    assert len(prices) == 2
    assert [(p.price_date, p.close_price) for p in prices] == [
        (date(2023, 12, 29), Decimal("77.90")),
        (date(2024, 12, 31), Decimal("100.0")),
    ]
    runs = list((await db_session.execute(
        select(ScoreRun).where(
            ScoreRun.issuer_cik == "0001594805", ScoreRun.model == Model.altman,
            ScoreRun.fiscal_year == 2024, ScoreRun.superseded.is_(False),
        )
    )).scalars())
    assert len(runs) == 1
    assert runs[0].aggregate_value is not None
    market_inputs = list((await db_session.execute(
        select(ScoreInput).where(
            ScoreInput.score_run_id == runs[0].id,
            ScoreInput.market_price_id.is_not(None),
        )
    )).scalars())
    assert len(market_inputs) == 1
    assert market_inputs[0].signal_key == "x4_market_value_equity"
    assert market_inputs[0].market_price_id == prices[1].id

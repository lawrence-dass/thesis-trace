"""Ops 17 AC 4 — the overview serves each component's non-filing sources.

Altman's runner has always linked the FYE close (and FX rate) it used; the overview's
provenance query joins canonical facts, so the link never reached the API. Expected
values are literals.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from api.repository import _plain_decimal, get_company_overview
from app.models import ScoreInput
from raw_store.fx_rates import upsert_fx_rate
from scoring.runner import score_altman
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

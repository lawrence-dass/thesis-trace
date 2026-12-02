"""Ops 17 sweep: every computed component's price/FX link reaches the API.

    make py F=scripts/check_market_sources.py                 # local API (:8001)
    make py F=scripts/check_market_sources.py ARGS="http://localhost:8001/api"

For every live run of every issuer, from the STORE (score_inputs joined to
market_prices / fx_rates) and from the API's overview:

1. Each computed linked (run, signal) serves exactly [price, fx?] with the stored source, date
   and a value string derived HERE (not with the API's helper).
2. Every other signal of every run serves market_sources == [].
3. A price link never appears in `provenance` (each provenance entry has an accession).

Exits 1 on any failure, when it checked 0 price links, or when it saw no FX link at
all (CP reports in CAD: a store with no FX link means the read went wrong).
"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.request
from decimal import Decimal

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import FxRate, Issuer, MarketPrice, ScoreInput, ScoreResult, ScoreRun, SignalStatus

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"


def plain(value) -> str:
    # Independent of api.repository._plain_decimal: strip zeros by hand.
    text = f"{Decimal(str(value)):f}"
    if "." not in text:
        return f"{text}.00"
    whole, frac = text.split(".")
    frac = frac.rstrip("0")
    return f"{whole}.{frac + '0' * max(0, 2 - len(frac))}"


async def stored_links() -> tuple[dict, dict]:
    async with get_sessionmaker()() as session:
        tickers = dict((await session.execute(select(Issuer.cik, Issuer.ticker))).all())
        rows = (
            await session.execute(
                select(ScoreRun, ScoreInput.signal_key, MarketPrice, FxRate)
                .join(ScoreInput, ScoreInput.score_run_id == ScoreRun.id)
                .join(ScoreResult, (ScoreResult.score_run_id == ScoreRun.id)
                      & (ScoreResult.signal_key == ScoreInput.signal_key))
                .join(MarketPrice, MarketPrice.id == ScoreInput.market_price_id)
                .outerjoin(FxRate, FxRate.id == ScoreInput.fx_rate_id)
                .where(ScoreRun.superseded.is_(False), ScoreResult.status != SignalStatus.insufficient_data)
            )
        ).all()
    expected: dict = {}
    for run, key, price, fx in rows:
        entry = [{"kind": "market_price", "source": price.source, "date": price.price_date.isoformat(),
                  "value_display": f"{plain(price.close_price)} USD"}]
        if fx is not None:
            entry.append({"kind": "fx_rate", "source": fx.source, "date": fx.rate_date.isoformat(),
                          "value_display": f"1 {fx.currency_pair[:3]} = {plain(fx.rate)} {fx.currency_pair[3:]}"})
        expected[(tickers[run.issuer_cik], run.model.value, run.fiscal_year, key)] = entry
    return expected, tickers


def main() -> int:
    expected, tickers = asyncio.run(stored_links())
    failures: list[str] = []
    checked = fx_seen = signals_seen = 0
    for ticker in sorted(t for t in tickers.values() if t):
        with urllib.request.urlopen(f"{BASE}/companies/{ticker}/overview") as resp:
            body = json.load(resp)
        for score in body["scores"]:
            for sig in score["signals"]:
                signals_seen += 1
                k = (ticker, score["model"], score["fiscal_year"], sig["signal_key"])
                served = sig["market_sources"]
                want = expected.get(k, [])
                if served != want:
                    failures.append(f"FAIL {k}: served {served}, stored {want}")
                if want:
                    checked += 1
                    fx_seen += len(want) == 2
                if any(not p["accession_number"] for p in sig["provenance"]):
                    failures.append(f"FAIL {k}: a provenance entry has no accession")
    print(f"signals read: {signals_seen}; price links checked: {checked}; with FX: {fx_seen}")
    if checked == 0:
        failures.append("FAIL: checked 0 price links (an empty read must not pass)")
    if fx_seen == 0:
        failures.append("FAIL: no FX link seen (CP reports in CAD)")
    if checked != len(expected):
        failures.append(f"FAIL: store has {len(expected)} links, API served {checked}")
    for line in failures:
        print(line)
    print("OK" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

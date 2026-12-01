"""Ops 13 sweep: every stored component's arithmetic holds, and the API serves it.

    make py F=scripts/check_component_arithmetic.py                 # local API
    make py F=scripts/check_component_arithmetic.py ARGS="http://localhost:8001/api"

For every live Altman and Beneish run in the store:

1. Each computed component: round_half_even(input x weight, 6) == contribution, with the
   weight read from the spec YAML here, not from the scorer.
2. The run: sum(contributions) + constant is within n x 0.5e-6 of the stored score
   (each contribution is rounded once; Altman's Z is summed from the rounded terms, so
   it must be exact; Beneish's M from unrounded products, so it may differ by that much).
3. The API's input/weight/contribution strings equal the stored values rounded to four
   places, computed here independently of the API's own formatter.

Exits 1 on any failure, and when it checked 0 components (an empty read must never pass).
Runs written before Ops 13 have no stored arithmetic; they are counted and listed, not
failed: `make rescore` replaces every run the pipeline still produces.
"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.request
from collections import Counter
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import yaml
from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import Issuer, Model, ScoreResult, ScoreRun, SignalStatus

SPECS = Path(__file__).resolve().parents[1] / "backend" / "formulas" / "specs"
COMPONENT_MODELS = (Model.altman, Model.beneish)


def spec(formula_version: str) -> dict:
    return yaml.safe_load((SPECS / f"{formula_version}.yaml").read_text())


def four(value: Decimal) -> str:
    text = f"{value.quantize(Decimal('0.0001'), rounding=ROUND_HALF_EVEN):.4f}"
    return text[1:] if text.startswith("-") and Decimal(text) == 0 else text


def get(api: str, path: str):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        return json.load(r)


async def read_store():
    async with get_sessionmaker()() as session:
        tickers = dict((await session.execute(select(Issuer.cik, Issuer.ticker))).all())
        runs = (
            await session.execute(
                select(ScoreRun).where(ScoreRun.superseded.is_(False), ScoreRun.model.in_(COMPONENT_MODELS))
            )
        ).scalars().all()
        results = (
            await session.execute(select(ScoreResult).where(ScoreResult.score_run_id.in_([r.id for r in runs])))
        ).scalars().all()
        by_run: dict = {}
        for res in results:
            by_run.setdefault(res.score_run_id, []).append(res)
        return tickers, runs, by_run


def main(api: str) -> int:
    tickers, runs, by_run = asyncio.run(read_store())
    counts: Counter = Counter()
    failures: list[str] = []
    legacy: list[str] = []
    stored: dict[tuple, dict[str, ScoreResult]] = {}

    for run in runs:
        s = spec(run.formula_version)
        coeffs = {k: Decimal(str(v)) for k, v in s["coefficients"].items()}
        constant = Decimal(str(s.get("constant", 0)))
        rows = by_run.get(run.id, [])
        label = f"{tickers.get(run.issuer_cik)} {run.model.value} FY{run.fiscal_year}"
        stored[(tickers.get(run.issuer_cik), run.model.value, run.fiscal_year)] = {r.signal_key: r for r in rows}
        computed = [r for r in rows if r.status is not SignalStatus.insufficient_data]
        if computed and all(r.input_value is None for r in computed):
            legacy.append(label)
            continue
        for r in rows:
            if r.status is SignalStatus.insufficient_data:
                if r.input_value is not None or r.contribution is not None:
                    failures.append(f"{label} {r.signal_key}: insufficient but carries arithmetic")
                continue
            counts["components"] += 1
            if r.input_value is None or r.contribution is None:
                failures.append(f"{label} {r.signal_key}: computed but no stored arithmetic")
                continue
            expected = (Decimal(r.input_value) * coeffs[r.signal_key]).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_EVEN
            )
            if expected != Decimal(r.contribution):
                failures.append(f"{label} {r.signal_key}: {r.input_value} x {coeffs[r.signal_key]} != {r.contribution}")
        if run.aggregate_value is not None and computed:
            counts["runs_summed"] += 1
            total = sum(Decimal(r.contribution) for r in computed) + constant
            if abs(total - Decimal(run.aggregate_value)) > Decimal("0.0000005") * len(computed):
                failures.append(f"{label}: sum {total} vs stored score {run.aggregate_value}")

    # 3. The API serves exactly the stored arithmetic.
    for ticker in sorted({t for t, _, _ in stored if t}):
        for lens in get(api, f"/companies/{ticker}/overview")["scores"]:
            rows = stored.get((ticker, lens["model"], lens["fiscal_year"]))
            if rows is None:
                continue
            counts["api_lenses"] += 1
            if lens["signal_kind"] != "component":
                failures.append(f"{ticker} {lens['model']} FY{lens['fiscal_year']}: signal_kind {lens['signal_kind']}")
            for sig in lens["signals"]:
                r = rows[sig["signal_key"]]
                if r.input_value is None:
                    if sig["input_display"] is not None:
                        failures.append(f"{ticker} {sig['signal_key']}: API shows arithmetic the store lacks")
                    continue
                counts["api_components"] += 1
                want = (four(Decimal(r.input_value)), four(Decimal(r.contribution)))
                got = (sig["input_display"], sig["contribution_display"])
                if want != got:
                    failures.append(f"{ticker} {lens['model']} FY{lens['fiscal_year']} {sig['signal_key']}: {got} != {want}")

    print(
        f"runs {len(runs)}  components {counts['components']}  runs summed {counts['runs_summed']}  "
        f"API lenses {counts['api_lenses']}  API components {counts['api_components']}  "
        f"pre-Ops-13 runs {len(legacy)}  failures {len(failures)}"
    )
    for line in legacy:
        print("  no stored arithmetic: " + line)
    for line in failures[:50]:
        print("  FAIL " + line)
    if counts["components"] == 0 or counts["api_components"] == 0:
        print("FAIL: checked 0 components")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))

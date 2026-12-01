"""Ops 13 sweep: every stored component's arithmetic holds, and the API serves all of it.

    make py F=scripts/check_component_arithmetic.py                 # local API
    make py F=scripts/check_component_arithmetic.py ARGS="http://localhost:8001/api"

For every live Altman and Beneish run in the store:

1. Each computed component: round_half_even(input x weight, 6) == contribution, with the
   weight read from the spec YAML here, not from the scorer. An uncomputed component
   stores neither column.
2. The run: sum(contributions) + constant is within n x 0.5e-6 of the stored score.
3. Coverage: the API returns exactly the stored set of runs, and for each exactly the
   stored set of signals. A missing year or component fails (Codex round 1).
4. Every served field, compared with a value derived here: signal_kind; input and
   contribution (stored values at four places); weight (the spec's coefficient);
   constant_display (the spec's constant, or null); and the total (aggregate_value equal
   to the stored score, display_value within half a unit of its last printed place).

Runs written before Ops 13 carry no arithmetic. Only the runs named in KNOWN_LEGACY may,
and only with BOTH columns empty on every row; any other run without arithmetic fails.
They are the runs no scoring loop rewrites (engineering-findings.yaml,
live_score_runs_the_pipeline_no_longer_produces).

Exits 1 on any failure, and when it checked 0 components (an empty read must never pass).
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
KNOWN_LEGACY = {
    ("BCE", "altman", 2016), ("CCJ", "altman", 2016), ("CP", "altman", 2009),
    ("OTEX", "altman", 2008), ("QSR", "altman", 2013), ("SHOP", "altman", 2015),
    ("SHOP", "altman", 2023), ("SU", "altman", 2016),
}


def spec(formula_version: str) -> dict:
    return yaml.safe_load((SPECS / f"{formula_version}.yaml").read_text())


def four(value: Decimal) -> str:
    text = f"{value.quantize(Decimal('0.0001'), rounding=ROUND_HALF_EVEN):.4f}"
    return text[1:] if text.startswith("-") and Decimal(text) == 0 else text


def published(value) -> str:
    return format(Decimal(str(value)).normalize(), "f")


def band_edges(s: dict) -> list[Decimal]:
    classes = (s.get("bands") or {}).get("classes") or []
    return [Decimal(str(c[k])) for c in classes for k in ("min", "max", "above", "below") if k in c]


def expected_display(exact: Decimal, edges: list[Decimal]) -> str:
    """The headline rule (Ops 11), written out here from its documentation rather than
    imported, so the sweep cannot agree with the formatter by construction: two places,
    half-even on the stored digits, one more place at a time (up to six) while the rounded
    number lands on a band edge the exact score is not on; a zero prints unsigned.
    Altman and Beneish only, so never Piotroski's whole-number rule."""
    for places in range(2, 7):
        rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
        if not any(rounded == edge and exact != edge for edge in edges):
            break
    text = f"{rounded:.{places}f}"
    return text[1:] if text.startswith("-") and rounded == 0 else text


def parse_decimal(value) -> Decimal | None:
    """The API's number as a Decimal, or None if it is not a JSON number. NaN and infinity
    parse to quiet Decimals that compare unequal to any stored score, so they are reported
    by the comparison itself; nothing here can raise."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return Decimal(str(value))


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


def check_store(tickers, runs, by_run, counts, failures, legacy) -> dict:
    stored: dict[tuple, tuple] = {}
    for run in runs:
        key = (tickers[run.issuer_cik], run.model.value, run.fiscal_year)
        s = spec(run.formula_version)
        coeffs = {k: Decimal(str(v)) for k, v in s["coefficients"].items()}
        constant = Decimal(str(s.get("constant", 0)))
        rows = by_run.get(run.id, [])
        stored[key] = (run, {r.signal_key: r for r in rows}, s)
        label = " ".join(map(str, key))
        computed = [r for r in rows if r.status is not SignalStatus.insufficient_data]
        empty = [r for r in computed if r.input_value is None and r.contribution is None]
        if computed and len(empty) == len(computed):
            if key in KNOWN_LEGACY:
                legacy.append(label)
            else:
                failures.append(f"{label}: no stored arithmetic and not a known legacy run")
            continue
        for r in rows:
            if r.status is SignalStatus.insufficient_data:
                if r.input_value is not None or r.contribution is not None:
                    failures.append(f"{label} {r.signal_key}: insufficient but carries arithmetic")
                continue
            counts["components"] += 1
            if r.input_value is None or r.contribution is None:
                failures.append(f"{label} {r.signal_key}: input {r.input_value}, contribution {r.contribution}")
                continue
            expected = (Decimal(r.input_value) * coeffs[r.signal_key]).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_EVEN
            )
            if expected != Decimal(r.contribution):
                failures.append(f"{label} {r.signal_key}: {r.input_value} x {coeffs[r.signal_key]} != {r.contribution}")
        # A component missing its contribution was already reported above; summing it
        # would crash, and a crash is not a verdict.
        if run.aggregate_value is not None and computed and all(r.contribution is not None for r in computed):
            counts["runs_summed"] += 1
            total = sum(Decimal(r.contribution) for r in computed) + constant
            if abs(total - Decimal(run.aggregate_value)) > Decimal("0.0000005") * len(computed):
                failures.append(f"{label}: sum {total} vs stored score {run.aggregate_value}")
    missing_legacy = KNOWN_LEGACY - stored.keys()
    for key in sorted(missing_legacy):
        print("  note: known legacy run no longer live: " + " ".join(map(str, key)))
    return stored


def check_api(api, stored, counts, failures) -> None:
    served: set[tuple] = set()
    for ticker in sorted({t for t, _, _ in stored}):
        for lens in get(api, f"/companies/{ticker}/overview")["scores"]:
            key = (ticker, lens["model"], lens["fiscal_year"])
            if lens["model"] not in ("altman", "beneish"):
                continue
            served.add(key)
            label = " ".join(map(str, key))
            if key not in stored:
                failures.append(f"{label}: served but not a live stored run")
                continue
            run, rows, s = stored[key]
            counts["api_lenses"] += 1
            if lens["signal_kind"] != "component":
                failures.append(f"{label}: signal_kind {lens['signal_kind']}")
            want_constant = published(s["constant"]) if s.get("constant") is not None else None
            if lens["constant_display"] != want_constant:
                failures.append(f"{label}: constant_display {lens['constant_display']} != {want_constant}")
            # The total the table's footer prints.
            if run.aggregate_value is None:
                if lens["aggregate_value"] is not None or lens["display_value"] is not None:
                    failures.append(f"{label}: no stored score but the API shows one")
            else:
                exact = Decimal(run.aggregate_value)
                if parse_decimal(lens["aggregate_value"]) != exact:
                    failures.append(f"{label}: aggregate {lens['aggregate_value']!r} != stored {exact}")
                # Codex round 2: an exact string, derived here; the API's string is never
                # parsed, so a malformed one is reported, not raised.
                want_display = expected_display(exact, band_edges(s))
                if lens["display_value"] != want_display:
                    failures.append(f"{label}: display_value {lens['display_value']!r} != {want_display!r}")
            got_keys = {sig["signal_key"] for sig in lens["signals"]}
            if got_keys != rows.keys():
                failures.append(f"{label}: signals {sorted(got_keys)} != stored {sorted(rows)}")
            for sig in lens["signals"]:
                r = rows.get(sig["signal_key"])
                if r is None:
                    continue
                arith = (sig["input_display"], sig["weight_display"], sig["contribution_display"])
                if r.input_value is None or r.contribution is None:
                    if arith != (None, None, None):
                        failures.append(f"{label} {sig['signal_key']}: API shows arithmetic the store lacks")
                    continue
                counts["api_components"] += 1
                want = (
                    four(Decimal(r.input_value)),
                    published(s["coefficients"][r.signal_key]),
                    four(Decimal(r.contribution)),
                )
                if arith != want:
                    failures.append(f"{label} {sig['signal_key']}: {arith} != {want}")
    for key in sorted(stored.keys() - served):
        failures.append(f"{' '.join(map(str, key))}: live stored run not served by the API")


def main(api: str) -> int:
    tickers, runs, by_run = asyncio.run(read_store())
    counts: Counter = Counter()
    failures: list[str] = []
    legacy: list[str] = []
    stored = check_store(tickers, runs, by_run, counts, failures, legacy)
    check_api(api, stored, counts, failures)

    print(
        f"runs {len(runs)}  components {counts['components']}  runs summed {counts['runs_summed']}  "
        f"API lenses {counts['api_lenses']}  API components {counts['api_components']}  "
        f"known legacy runs {len(legacy)}  failures {len(failures)}"
    )
    for line in legacy:
        print("  legacy, no stored arithmetic: " + line)
    for line in failures[:50]:
        print("  FAIL " + line)
    if counts["components"] == 0 or counts["api_components"] == 0 or counts["api_lenses"] == 0:
        print("FAIL: checked 0 components or lenses")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))

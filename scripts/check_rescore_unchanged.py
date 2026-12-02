"""A rescore must change provenance, never a score (Ops 17 AC 7).

    make py F=scripts/check_rescore_unchanged.py ARGS="snapshot <file.json>"
    make rescore
    make py F=scripts/check_rescore_unchanged.py ARGS="compare <file.json>"

Reads the database in DATABASE_URL (dev). `snapshot` records, for every non-superseded
score run keyed by (issuer, model, fiscal_year): the aggregate value, applicability,
caveat reason, formula version, accession, and for each signal its value, status,
input_value, contribution and band label. `compare` re-reads the same and prints a
FAIL line per difference: a changed field, a run added, a run gone. It also prints the
canonical-fact links per model before and after (the thing a rescore is meant to
change).

Exits 1 on any difference, and when the snapshot or the store holds 0 runs (an empty
read must never pass). Values are compared as the exact strings Postgres returned.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import func, select

from app.db import get_sessionmaker
from app.models import ScoreInput, ScoreResult, ScoreRun

RUN_FIELDS = ("aggregate_value", "applicability", "caveat_reason", "formula_version", "accession_number")
SIGNAL_FIELDS = ("value", "status", "input_value", "contribution", "band_label")


def text(v) -> str | None:
    if v is None:
        return None
    return str(getattr(v, "value", v))  # enums by value, Decimals as stored


async def read_store() -> tuple[dict, dict]:
    async with get_sessionmaker()() as session:
        runs = (await session.execute(select(ScoreRun).where(ScoreRun.superseded.is_(False)))).scalars().all()
        results = (
            await session.execute(select(ScoreResult).where(ScoreResult.score_run_id.in_([r.id for r in runs])))
        ).scalars().all() if runs else []
        links = (
            await session.execute(
                select(ScoreRun.model, func.count())
                .join(ScoreInput, ScoreInput.score_run_id == ScoreRun.id)
                .where(ScoreRun.superseded.is_(False), ScoreInput.canonical_fact_id.is_not(None))
                .group_by(ScoreRun.model)
            )
        ).all()
    by_run: dict = {}
    for r in results:
        by_run.setdefault(r.score_run_id, {})[r.signal_key] = {f: text(getattr(r, f)) for f in SIGNAL_FIELDS}
    snapshot = {}
    for run in runs:
        key = f"{run.issuer_cik}|{run.model.value}|{run.fiscal_year}"
        if key in snapshot:
            raise SystemExit(f"FAIL: two live runs for {key}")
        snapshot[key] = {**{f: text(getattr(run, f)) for f in RUN_FIELDS}, "signals": by_run.get(run.id, {})}
    return snapshot, {m.value: n for m, n in links}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("snapshot", "compare"):
        print(__doc__)
        return 2
    mode, path = sys.argv[1], Path(sys.argv[2])
    current, links = asyncio.run(read_store())
    if not current:
        print("FAIL: the store holds 0 live score runs")
        return 1

    if mode == "snapshot":
        path.write_text(json.dumps({"runs": current, "links": links}, indent=1, sort_keys=True))
        print(f"snapshot: {len(current)} runs, {sum(len(r['signals']) for r in current.values())} signals")
        print(f"fact links per model: {dict(sorted(links.items()))}")
        return 0

    saved = json.loads(path.read_text())
    before, links_before = saved["runs"], saved["links"]
    if not before:
        print("FAIL: the snapshot holds 0 runs")
        return 1
    failures = [f"FAIL run gone: {k}" for k in sorted(before.keys() - current.keys())]
    failures += [f"FAIL run added: {k}" for k in sorted(current.keys() - before.keys())]
    compared = Counter()
    for key in sorted(before.keys() & current.keys()):
        b, c = before[key], current[key]
        compared["runs"] += 1
        for f in RUN_FIELDS:
            if b[f] != c[f]:
                failures.append(f"FAIL {key} {f}: {b[f]!r} -> {c[f]!r}")
        if b["signals"].keys() != c["signals"].keys():
            failures.append(f"FAIL {key} signals: {sorted(b['signals'])} -> {sorted(c['signals'])}")
        for s in sorted(b["signals"].keys() & c["signals"].keys()):
            compared["signals"] += 1
            for f in SIGNAL_FIELDS:
                if b["signals"][s][f] != c["signals"][s][f]:
                    failures.append(f"FAIL {key} {s} {f}: {b['signals'][s][f]!r} -> {c['signals'][s][f]!r}")
    print(f"compared: {compared['runs']} runs, {compared['signals']} signals")
    for model in sorted(set(links_before) | set(links)):
        print(f"fact links {model}: {links_before.get(model, 0)} -> {links.get(model, 0)}")
    if compared["runs"] == 0:
        failures.append("FAIL: compared 0 runs")
    for line in failures[:50]:
        print(line)
    if len(failures) > 50:
        print(f"... and {len(failures) - 50} more")
    print("OK: no score changed" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

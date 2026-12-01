"""Snapshot every live score, then prove a rescore moved none of them (Ops 13 AC 5).

    make py F=scripts/score_snapshot.py ARGS="save /path/before.json"
    make py F=scripts/score_snapshot.py ARGS="compare /path/before.json"

`save` writes one record per non-superseded score run: (cik, model, fiscal_year) ->
aggregate value, band, applicability, caveat. `compare` re-reads the store and exits 1 on
any difference, on any run present on one side only, or when either side holds no runs
(an empty read must never look like "nothing moved").

Values are compared as the stored NUMERIC's exact string, never as floats.
"""

from __future__ import annotations

import asyncio
import json
import sys

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import ScoreResult, ScoreRun


async def read_store() -> dict[str, dict]:
    async with get_sessionmaker()() as session:
        runs = (await session.execute(select(ScoreRun).where(ScoreRun.superseded.is_(False)))).scalars().all()
        bands = dict(
            (
                await session.execute(
                    select(ScoreResult.score_run_id, ScoreResult.band_label).where(
                        ScoreResult.band_label.is_not(None)
                    )
                )
            ).all()
        )
        out: dict[str, dict] = {}
        for r in runs:
            key = f"{r.issuer_cik}|{r.model.value}|{r.fiscal_year}"
            out[key] = {
                "aggregate_value": None if r.aggregate_value is None else str(r.aggregate_value),
                "band_label": bands.get(r.id),
                "applicability": r.applicability.value,
                "caveat_reason": r.caveat_reason,
            }
        return out


def main(mode: str, path: str) -> int:
    current = asyncio.run(read_store())
    if not current:
        print("FAIL: the store holds 0 live score runs")
        return 1
    if mode == "save":
        with open(path, "w") as f:
            json.dump(current, f, indent=1, sort_keys=True)
        print(f"saved {len(current)} live score runs to {path}")
        return 0
    with open(path) as f:
        before = json.load(f)
    if not before:
        print("FAIL: the snapshot holds 0 runs")
        return 1
    problems = []
    for key in sorted(before.keys() | current.keys()):
        if key not in current:
            problems.append(f"{key}: missing after")
        elif key not in before:
            problems.append(f"{key}: new after")
        elif before[key] != current[key]:
            problems.append(f"{key}: {before[key]} -> {current[key]}")
    print(f"compared {len(before)} before / {len(current)} after; {len(problems)} differences")
    for p in problems[:50]:
        print("  " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("save", "compare"):
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))

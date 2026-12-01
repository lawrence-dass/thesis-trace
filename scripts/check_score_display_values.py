"""Sweep every filer's overview on a running API and check its score display strings.

    make py F=scripts/check_score_display_values.py            # http://localhost:8001
    make py F=scripts/check_score_display_values.py ARGS=URL   # another API base

For every lens score and verdict item (Ops 11):
- display_value is present exactly when aggregate_value is;
- it equals format_score() on the value with the spec's band edges;
- the verdict's string is its own lens year's string.
Prints the boundary-sensitive cases (a display carrying more than the default
places) so a render check can pick subjects from them.

LIMIT: the expectation is rebuilt from the response's float, so this proves the
API applies the rule consistently with the spec's bands. It does NOT prove the
stored Decimal's digits survive, because a repository that formatted the float
would agree with itself here. That is pinned instead by
tests/test_changes_api.py::test_display_strings_come_from_the_stored_decimal_and_its_bands
(Codex review of #172, finding 2).
"""

from __future__ import annotations

import json
import sys
import urllib.request
from decimal import Decimal

from explanation.score_format import band_edges, format_score

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001"


def get(path: str):
    with urllib.request.urlopen(f"{BASE}{path}") as resp:  # noqa: S310 (local dev API)
        return json.loads(resp.read())


def main() -> int:
    problems: list[str] = []
    checked = 0
    widened: list[str] = []
    for company in get("/api/companies"):
        ticker = company["ticker"]
        body = get(f"/api/companies/{ticker}/overview")
        if body.get("state", "ok") != "ok" and "scores" not in body:
            continue
        by_year = {}
        for s in body.get("scores", []):
            checked += 1
            key = (s["model"], s["fiscal_year"])
            by_year[key] = s["display_value"]
            if (s["aggregate_value"] is None) != (s["display_value"] is None):
                problems.append(f"{ticker} {key}: value/display mismatch {s['aggregate_value']!r} {s['display_value']!r}")
                continue
            if s["aggregate_value"] is None:
                continue
            want = format_score(s["model"], Decimal(str(s["aggregate_value"])), band_edges(s["formula_version"]))
            if s["display_value"] != want:
                problems.append(f"{ticker} {key}: {s['display_value']!r} != {want!r}")
            places = len(want.split(".")[1]) if "." in want else 0
            if places > (0 if s["model"] == "piotroski" else 2):
                widened.append(f"{ticker} {s['model']} FY{s['fiscal_year']}: {s['aggregate_value']} -> {want}")
        for v in body.get("verdict", []):
            if v["aggregate_value"] is None:
                widened.append(f"{ticker} verdict {v['model']} FY{v['fiscal_year']}: no value (headline shows a dash)")
            if v["display_value"] != by_year.get((v["model"], v["fiscal_year"])):
                problems.append(f"{ticker} verdict {v['model']}: {v['display_value']!r} != its lens year")
    print(f"checked {checked} scores")
    print("render subjects (boundary-widened displays, and verdicts with no value):")
    for line in widened:
        print(f"  {line}")
    for p in problems:
        print(f"PROBLEM {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

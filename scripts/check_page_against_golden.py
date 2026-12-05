"""Story 13.8a: the scores the page serves for the brand filers still equal golden.

Epic 13 added dimensioned (per-segment, per-brand) facts beside the consolidated
ones. Story 13.1's guard keeps them apart; this checks the result on the running
dev API rather than on the trimmed golden fixtures:

1. For CPB, QSR and ZTS, each model's score at the golden fiscal year equals the
   hand-verified value in phase1_golden.yaml (6 dp), and the reverse DCF's implied
   growth does too when the API's latest year is the golden year.
2. For the same filers, NO provenance entry behind any consolidated score, in any
   year, cites a member. A segment fact leaking into a consolidated figure (CPB's
   two segment tag switches, FY2023->24 and FY2024->25, are the live risk) would
   show up as a member here.

Every check prints a named PASS/FAIL line; reading no scores fails.

    make py F=scripts/check_page_against_golden.py ARGS="http://localhost:8001/api"
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import yaml

GOLDEN = Path(__file__).resolve().parents[1] / "backend/tests/golden/phase1_golden.yaml"
FILERS = ("CPB", "QSR", "ZTS")
# golden key -> (API model name, golden field)
MODELS = {
    "piotroski": "f_score",
    "altman": "z_score",
    "beneish": "m_score",
    "sloan": "accruals_ratio",
}


def get(api: str, path: str):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        return json.load(r)


def same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return round(float(a), 6) == round(float(b), 6)


def main(api: str) -> int:
    golden = {c["ticker"]: c for c in yaml.safe_load(GOLDEN.read_text())["companies"]}
    failed = scores_read = 0
    for t in FILERS:
        g = golden[t]
        fy = g["fiscal_year"]
        body = get(api, f"/companies/{t}/overview")
        scores = body["scores"]
        scores_read += len(scores)
        by_model = {(s["model"], s["fiscal_year"]): s for s in scores}
        for model, field in MODELS.items():
            want = g["expected"][model][field]
            s = by_model.get((model, fy))
            got = None if s is None else s["aggregate_value"]
            shown = None if s is None else s["display_value"]
            ok = same(got, want) and (s is not None or want is None)
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'} {t} FY{fy} {model:9s} golden {want} api {got} (page shows {shown})")

        rdcf = body["reverse_dcf"]
        want = g["expected"]["reverse_dcf"]["implied_growth"]
        if rdcf["fiscal_year"] == fy:
            ok = round(float(rdcf["implied_growth"]), 6) == round(float(want), 6)
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'} {t} FY{fy} reverse_dcf golden {want} api {rdcf['implied_growth']}")
        else:
            print(f"SKIP {t} reverse_dcf: API serves FY{rdcf['fiscal_year']}, golden pins FY{fy}")

        leaks = [
            (s["model"], s["fiscal_year"], p["canonical_concept"], p["member"])
            for s in scores
            for sig in s["signals"]
            for p in sig["provenance"]
            if p["member"] is not None
        ]
        years = sorted({s["fiscal_year"] for s in scores})
        failed += bool(leaks)
        print(
            f"{'FAIL' if leaks else 'PASS'} {t} no member behind a consolidated score, "
            f"FY{years[0]}-FY{years[-1]}" + (f": {leaks[:5]}" if leaks else "")
        )

    if scores_read == 0:
        print("no scores were read; the check proves nothing")
        return 1
    print(f"\n{scores_read} scores read, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))

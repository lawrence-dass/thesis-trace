"""Story 13.8a: the scores the page serves for the brand filers still equal golden.

Epic 13 added dimensioned (per-segment, per-brand) facts beside the consolidated
ones. Story 13.1's guard keeps them apart; this checks the result on the running
dev API rather than on the trimmed golden fixtures:

The companies and render_checks blocks of phase1_golden.yaml cover CPB's switch
years FY2022-FY2025 and every filer's latest served year, including QSR FY2025.
Each value and display is compared independently; missing model/year rows fail.
Historical reverse-DCF references may skip, but the latest year's cannot.
Actual source dimensions are checked separately by check_consolidated_sources.py.
Scalar API provenance always defaults member to null, so it cannot establish
whether a consolidated fact's selected raw source is dimensioned.

Every check prints a named PASS/FAIL line; reading no scores fails.

    make py F=scripts/check_page_against_golden.py ARGS="http://localhost:8001/api"
"""

from __future__ import annotations

import json
import sys
import urllib.request
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
import re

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
SPECS = GOLDEN.parents[2] / "formulas/specs"
REQUIRED_CHECKS = {("CPB", year) for year in range(2022, 2026)} | {("QSR", 2025), ("ZTS", 2025)}


def get(api: str, path: str):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        return json.load(r)


def same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return round(float(a), 6) == round(float(b), 6)


def expected_display(model: str, value, version: str) -> str | None:
    """Independent rendering of the golden value, using published band edges.

    Never call the formatter being checked or derive the expectation from the
    API's aggregate/display. Two places (whole Piotroski count), half-even, with
    additional places if rounding would land on an unequal band boundary.
    """
    if value is None:
        return None
    if not re.fullmatch(r"[a-z][a-z0-9_]*", version):
        raise ValueError(f"invalid formula version {version!r}")
    formula = yaml.safe_load((SPECS / f"{version}.yaml").read_text())
    edges = [Decimal(str(rule[key])) for rule in formula["bands"]["classes"]
             for key in ("min", "max", "above", "below") if isinstance(rule.get(key), (int, float))]
    exact = Decimal(str(value))
    if not exact.is_finite():
        raise ValueError("golden value must be finite")
    for places in range(0 if model == "piotroski" else 2, 7):
        rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
        if rounded in edges and rounded != exact:
            continue
        text = format(rounded, f".{places}f")
        return text.removeprefix("-") if rounded == 0 else text
    raise ValueError("golden value exceeds stored score precision")


def check_company(t: str, g: dict, body: dict) -> tuple[int, int]:
    fy = g["fiscal_year"]
    scores = body["scores"]
    if not isinstance(scores, list) or not scores:
        print(f"FAIL {t} scores: expected a non-empty list")
        return 1, 0
    failed = 0
    by_model = {(s["model"], s["fiscal_year"]): s for s in scores}
    if len(by_model) != len(scores):
        print(f"FAIL {t} scores: duplicate model/year rows")
        failed += 1
    for model, field in MODELS.items():
        want = g["expected"][model][field]
        s = by_model.get((model, fy))
        if model == "piotroski" and want is None and "passed" in g["expected"][model]:
            # Ops 37 (piotroski_v2): an incomplete year publishes no score, its range
            # (passed .. passed + unavailable) and a band only if the range shares one.
            p = g["expected"][model]
            low, high = p["passed"], p["passed"] + p["unavailable"]
            rng = None if s is None else s.get("score_range")
            got_range = None if rng is None else (rng["low"], rng["high"])
            ok = (s is not None and s["aggregate_value"] is None and s["display_value"] is None
                  and got_range == (low, high) and s.get("band_label") == p["band"])
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'} {t} FY{fy} {model:9s} golden {low}-{high} {p['band']} "
                  f"api {got_range} {None if s is None else s.get('band_label')} "
                  f"(page shows {None if s is None else s['display_value']})")
            continue
        got = None if s is None else s["aggregate_value"]
        shown = None if s is None else s["display_value"]
        display = expected_display(model, want, s["formula_version"]) if s is not None else None
        ok = s is not None and same(got, want) and shown == display
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'} {t} FY{fy} {model:9s} golden {want} api {got} (page shows {shown})")

    if "reverse_dcf" in g["expected"]:
        rdcf = body["reverse_dcf"]
        want = g["expected"]["reverse_dcf"]["implied_growth"]
        if rdcf["fiscal_year"] == fy:
            ok = same(rdcf["implied_growth"], want)
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'} {t} FY{fy} reverse_dcf golden {want} api {rdcf['implied_growth']}")
        elif g.get("require_reverse_dcf"):
            failed += 1
            print(f"FAIL {t} FY{fy} reverse_dcf: API serves FY{rdcf['fiscal_year']}")
        else:
            print(f"SKIP {t} historical reverse_dcf reference: API serves FY{rdcf['fiscal_year']}, golden pins FY{fy}")

    return failed, len(scores)


def main(api: str) -> int:
    if not FILERS:
        print("FAIL scores: no subjects selected; the check proves nothing")
        return 1
    try:
        data = yaml.safe_load(GOLDEN.read_text())
        golden = {c["ticker"]: c for c in data["companies"]}
        extra = data["render_checks"]
        checked = {(c["ticker"], c["fiscal_year"]) for c in [*golden.values(), *extra] if c["ticker"] in FILERS}
        missing = REQUIRED_CHECKS - checked
        if missing:
            print(f"FAIL golden coverage: missing required model years {sorted(missing)}")
            return 1
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        print(f"FAIL golden: {type(error).__name__}: {error}")
        return 1
    failed = scores_read = 0
    for ticker in FILERS:
        try:
            body = get(api, f"/companies/{ticker}/overview")
            checks = [golden[ticker], *(c for c in extra if c["ticker"] == ticker)]
            failures = 0
            read = 0
            for check in checks:
                bad, count = check_company(ticker, {**check, "require_reverse_dcf": check["fiscal_year"] == max(
                    s["fiscal_year"] for s in body["scores"]
                )}, body)
                failures += bad
                read = count
            if max(s["fiscal_year"] for s in body["scores"]) not in {c["fiscal_year"] for c in checks}:
                print(f"FAIL {ticker}: latest score year has no golden baseline")
                failures += 1
        except (OSError, KeyError, TypeError, ValueError, IndexError) as error:
            print(f"FAIL {ticker} overview: {type(error).__name__}: {error}")
            failed += 1
            continue
        failed += failures
        scores_read += read
    if scores_read == 0:
        print("FAIL scores: no scores were read; the check proves nothing")
        return 1
    print(f"\n{scores_read} scores read, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))

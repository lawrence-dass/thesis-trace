"""Ops 38: independent recomputation of SHOP FY2024's golden Altman Z and implied growth.

Imports NOTHING from backend/: it reads the golden fixture JSON, the Ops 38
supplement (golden_year_end_shares.json) and phase1_golden.yaml directly, and
implements Altman (altman_v1.yaml's text) and the reverse DCF (the golden test's own
independent solver, copied) by hand. Agreement with the pipeline is corroboration,
not the same code run twice (project-context, 2026-08-04).

THE GATE (Ops 5's method): with the OLD share count, the weighted average
1,289,812,124, it must reproduce the Z and implied growth the golden file pins
today. Only then is the new year-end count, 1,294,580,140, trusted.

    make py F=scripts/verify_ops38_golden.py
"""

from __future__ import annotations

import json
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "backend" / "tests"
FIXTURES = ROOT / "fixtures"
Q = Decimal("0.000001")
ACCN, END, START = "0001594805-25-000012", "2024-12-31", "2024-01-01"
OLD_SHARES = Decimal("1289812124")
OLD_Z, OLD_GROWTH = Decimal("36.292041"), 0.527762
PRICE = Decimal("106.33")


def q(x: Decimal) -> Decimal:
    return x.quantize(Q, rounding=ROUND_HALF_EVEN)


def fact(payload: dict, concept: str, *, duration: bool) -> Decimal:
    """FY2024's figure as SHOP's own FY2024 10-K filed it; refuses two values."""
    rows = payload["facts"]["us-gaap"][concept]["units"]["USD"]
    found = {
        Decimal(str(r["val"]))
        for r in rows
        if r["accn"] == ACCN and r["end"] == END and (("start" in r) == duration)
        and (not duration or r["start"] <= START)
    }
    if len(found) != 1:
        raise SystemExit(f"{concept}: expected one FY2024 value from {ACCN}, got {sorted(found)}")
    return found.pop()


def altman(payload: dict, shares: Decimal) -> Decimal:
    ta = fact(payload, "Assets", duration=False)
    ca = fact(payload, "AssetsCurrent", duration=False)
    cl = fact(payload, "LiabilitiesCurrent", duration=False)
    re = fact(payload, "RetainedEarningsAccumulatedDeficit", duration=False)
    se = fact(payload, "StockholdersEquity", duration=False)
    ebit = fact(payload, "OperatingIncomeLoss", duration=True)
    sales = fact(payload, "Revenues", duration=True)
    tl = ta - se  # SHOP files no Liabilities total: derivations' assets_minus_equity
    ratios = {
        "x1": (Decimal("1.2"), q((ca - cl) / ta)),
        "x2": (Decimal("1.4"), q(re / ta)),
        "x3": (Decimal("3.3"), q(ebit / ta)),
        "x4": (Decimal("0.6"), q(shares * PRICE / tl)),
        "x5": (Decimal("1.0"), q(sales / ta)),
    }
    for key, (coef, ratio) in ratios.items():
        print(f"    {key}: ratio {ratio}  weighted {q(coef * ratio)}")
    return q(sum(q(coef * ratio) for coef, ratio in ratios.values()))


def present_value(fcf0: float, growth: float, discount: float, terminal: float, years: int) -> float:
    explicit = sum(fcf0 * (1 + growth) ** t / (1 + discount) ** t for t in range(1, years + 1))
    terminal_value = fcf0 * (1 + growth) ** years * (1 + terminal) / (discount - terminal)
    return explicit + terminal_value / (1 + discount) ** years


def implied_growth(fcf0: float, ev: float) -> float:
    low, high = -0.50, 1.00
    for _ in range(200):
        mid = (low + high) / 2
        if present_value(fcf0, mid, 0.10, 0.025, 5) < ev:
            low = mid
        else:
            high = mid
        if high - low < 1e-7:
            break
    return (low + high) / 2


def main() -> None:
    payload = json.loads((FIXTURES / "shop_real_company_facts.json").read_text())
    supplement = json.loads((FIXTURES / "golden_year_end_shares.json").read_text())
    (row,) = [r for r in supplement["SHOP"] if r["period_end"] == END]
    new_shares = Decimal(str(row["value"]))

    print(f"OLD shares {OLD_SHARES:,} (weighted average)")
    old_z = altman(payload, OLD_SHARES)
    print(f"  Z {old_z}  golden {OLD_Z}")
    if old_z != OLD_Z:
        raise SystemExit("old Z does not reproduce the golden value; method not trusted")

    fcf, debt, cash = 1616000000 - 19000000, 918000000, 1498000000
    old_ev = float(OLD_SHARES) * float(PRICE) + debt - cash
    old_g = implied_growth(fcf, old_ev)
    print(f"  implied growth {old_g:.6f}  golden {OLD_GROWTH}")
    if abs(old_g - OLD_GROWTH) >= 1e-6:
        raise SystemExit("old implied growth does not reproduce the golden value; method not trusted")

    print(f"\nNEW shares {new_shares:,} (statement of equity, {row['accession']})")
    new_z = altman(payload, new_shares)
    band = "Safe" if new_z > Decimal("2.99") else "Grey" if new_z >= Decimal("1.81") else "Distress"
    market_cap = float(new_shares) * float(PRICE)
    ev = market_cap + debt - cash
    print(f"  Z {new_z}  band {band}")
    print(f"  market_cap {market_cap:.2f}  enterprise_value {ev:.2f}")
    print(f"  implied growth {implied_growth(fcf, ev):.6f}")


if __name__ == "__main__":
    main()

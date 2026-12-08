"""Piotroski F-Score computation (FR-3).

Each of the 9 signals is computed individually; a signal whose inputs are missing
or produce a zero denominator is `insufficient_data`, never a defaulted 0 (AD-16).
All arithmetic goes through the shared decimal engine (AD-15). Concepts absent
from the Phase-1 fixture (gross margin, long-term debt, revenue, prior-year shares)
resolve to insufficient_data until ingested.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.models import SignalStatus
from formulas.engine import FormulaSpec, InsufficientData, divide
from scoring.facts import FactLookup


@dataclass
class SignalOutcome:
    key: str
    status: SignalStatus
    value: float | None = None
    inputs: tuple[tuple[str, int], ...] = ()  # (concept, fiscal_year) used
    # Component models only (Ops 13): the exact Decimals the scorer multiplied and
    # produced, so nothing downstream rebuilds them from a rounded `value`.
    input_value: Decimal | None = None
    contribution: Decimal | None = None


def _bool_signal(key: str, condition: bool, inputs) -> SignalOutcome:
    return SignalOutcome(key, SignalStatus.pass_ if condition else SignalStatus.fail, inputs=inputs)


def compute_piotroski(facts: FactLookup, fiscal_year: int, spec: FormulaSpec) -> list[SignalOutcome]:
    y, p = fiscal_year, fiscal_year - 1
    outcomes: list[SignalOutcome] = []

    def insufficient(key: str) -> SignalOutcome:
        return SignalOutcome(key, SignalStatus.insufficient_data)

    # 1. roa_positive
    try:
        roa_y = divide(facts.get("net_income", y), facts.get("total_assets", y), spec)
        outcomes.append(_bool_signal("roa_positive", roa_y > 0, (("net_income", y), ("total_assets", y))))
    except InsufficientData:
        outcomes.append(insufficient("roa_positive"))
        roa_y = None

    # 2. cfo_positive
    cfo_y = facts.get("cash_from_operations", y)
    outcomes.append(insufficient("cfo_positive") if cfo_y is None else _bool_signal("cfo_positive", cfo_y > 0, (("cash_from_operations", y),)))

    # 3. roa_increasing
    try:
        roa_curr = divide(facts.get("net_income", y), facts.get("total_assets", y), spec)
        roa_prev = divide(facts.get("net_income", p), facts.get("total_assets", p), spec)
        outcomes.append(_bool_signal("roa_increasing", roa_curr > roa_prev, (("net_income", y), ("net_income", p))))
    except InsufficientData:
        outcomes.append(insufficient("roa_increasing"))

    # 4. accruals: CFO/TA > ROA
    try:
        cfo_ta = divide(facts.get("cash_from_operations", y), facts.get("total_assets", y), spec)
        roa_curr = divide(facts.get("net_income", y), facts.get("total_assets", y), spec)
        outcomes.append(_bool_signal("accruals", cfo_ta > roa_curr, (("cash_from_operations", y), ("net_income", y))))
    except InsufficientData:
        outcomes.append(insufficient("accruals"))

    # 5. leverage_decreasing: long-term-debt ratio (LTD/TA) fell year over year.
    try:
        lev_y = divide(facts.get("long_term_debt", y), facts.get("total_assets", y), spec)
        lev_p = divide(facts.get("long_term_debt", p), facts.get("total_assets", p), spec)
        outcomes.append(_bool_signal("leverage_decreasing", lev_y < lev_p, (("long_term_debt", y), ("long_term_debt", p))))
    except InsufficientData:
        outcomes.append(insufficient("leverage_decreasing"))

    # 6. current_ratio_increasing
    try:
        cr_y = divide(facts.get("current_assets", y), facts.get("current_liabilities", y), spec)
        cr_p = divide(facts.get("current_assets", p), facts.get("current_liabilities", p), spec)
        outcomes.append(_bool_signal("current_ratio_increasing", cr_y > cr_p, (("current_assets", y), ("current_liabilities", y))))
    except InsufficientData:
        outcomes.append(insufficient("current_ratio_increasing"))

    # 7. shares_not_diluted
    sh_y = facts.get("shares_outstanding", y)
    sh_p = facts.get("shares_outstanding", p)
    outcomes.append(
        insufficient("shares_not_diluted")
        if sh_y is None or sh_p is None
        else _bool_signal("shares_not_diluted", sh_y <= sh_p, (("shares_outstanding", y), ("shares_outstanding", p)))
    )

    # 8. gross_margin_increasing: gross margin (gross_profit/revenue) rose YoY.
    try:
        gm_y = divide(facts.get("gross_profit", y), facts.get("revenue", y), spec)
        gm_p = divide(facts.get("gross_profit", p), facts.get("revenue", p), spec)
        outcomes.append(_bool_signal("gross_margin_increasing", gm_y > gm_p, (("gross_profit", y), ("revenue", y))))
    except InsufficientData:
        outcomes.append(insufficient("gross_margin_increasing"))

    # 9. asset_turnover_increasing: asset turnover (revenue/total_assets) rose YoY.
    try:
        at_y = divide(facts.get("revenue", y), facts.get("total_assets", y), spec)
        at_p = divide(facts.get("revenue", p), facts.get("total_assets", p), spec)
        outcomes.append(_bool_signal("asset_turnover_increasing", at_y > at_p, (("revenue", y), ("total_assets", y))))
    except InsufficientData:
        outcomes.append(insufficient("asset_turnover_increasing"))

    return outcomes


@dataclass(frozen=True)
class PiotroskiTally:
    """The nine outcomes counted three ways (piotroski_v2 `aggregation`, Ops 37).

    v1 summed passes alone, so an unavailable signal acted as a failure. Keeping the
    three counts apart is what lets an incomplete year say what it does and does not
    know instead of printing its lower bound as the score.
    """

    passed: int
    failed: int
    unavailable: int

    @property
    def complete(self) -> bool:
        return self.unavailable == 0

    @property
    def low(self) -> int:
        """Lowest possible score: every unavailable signal would fail."""
        return self.passed

    @property
    def high(self) -> int:
        """Highest possible score: every unavailable signal would pass."""
        return self.passed + self.unavailable

    @property
    def exact(self) -> int | None:
        """The F-Score, only when all nine signals are known."""
        return self.passed if self.complete else None


def piotroski_tally(outcomes: list[SignalOutcome]) -> PiotroskiTally:
    return PiotroskiTally(
        passed=sum(1 for o in outcomes if o.status == SignalStatus.pass_),
        failed=sum(1 for o in outcomes if o.status == SignalStatus.fail),
        unavailable=sum(1 for o in outcomes if o.status == SignalStatus.insufficient_data),
    )


def stored_range(model: str, aggregate_value, results) -> tuple[PiotroskiTally, list[str]] | None:
    """An incomplete Piotroski run's tally and unavailable signal keys, from its STORED
    results (each needs `.status` and `.signal_key`). The read path's one counter:
    the overview, history and what-changed all report a range through it.

    None for other models, for a run with an exact score, and for a run with nothing
    known (insufficient data, not a 0-9 "range"). A v1 run stored a lower bound as its
    aggregate, so it reads as stored until re-scored under piotroski_v2.
    """
    if model != "piotroski" or aggregate_value is not None:
        return None
    tally = PiotroskiTally(
        passed=sum(1 for r in results if r.status == SignalStatus.pass_),
        failed=sum(1 for r in results if r.status == SignalStatus.fail),
        unavailable=sum(1 for r in results if r.status == SignalStatus.insufficient_data),
    )
    if tally.complete or tally.passed + tally.failed == 0:
        return None
    return tally, [r.signal_key for r in results if r.status == SignalStatus.insufficient_data]


def _band_of(score: int, spec: FormulaSpec) -> str | None:
    for cls in spec.raw.get("bands", {}).get("classes", []):
        if cls.get("min", 0) <= score <= cls.get("max", 9):
            return cls["label"]
    return None


def piotroski_band(tally: PiotroskiTally, spec: FormulaSpec) -> str | None:
    """The band every possible score shares, else None.

    A complete year's range is one score, so this is its ordinary band. An incomplete
    year gets a band only when the unknowns cannot move it; all nine unavailable spans
    0-9 and gets none.
    """
    low_band = _band_of(tally.low, spec)
    return low_band if low_band == _band_of(tally.high, spec) else None

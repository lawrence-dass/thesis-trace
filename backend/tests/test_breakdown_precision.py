"""Breakdown arithmetic must retain exact stored values under any ambient precision."""

from decimal import Decimal, localcontext
from types import SimpleNamespace

from fundamentals.engine import _change, _pct, breakdown_for_facts, fundamentals_for_facts


def test_negative_percentage_keeps_all_digits_and_one_decimal_at_default_precision() -> None:
    # Both operands fit the canonical store's NUMERIC(28, 6).
    with localcontext() as context:
        context.prec = 28
        result = _pct(Decimal("-9999999999999999999999.999999"), Decimal("0.000001"))
    assert result == "-999999999999999999999999999900.0"


def test_change_does_not_round_its_difference_before_percentage_rounding() -> None:
    with localcontext() as context:
        context.prec = 6
        result = _change(Decimal("200099.99999"), Decimal("200000"))
        assert context.prec == 6
    # The exact change is 0.049999995%, below the half-up tie at 0.05%.
    assert result == "0.0"


def test_negative_percentage_does_not_round_again_when_applying_its_sign() -> None:
    with localcontext() as context:
        context.prec = 6
        result = _pct(Decimal("-123456789"), Decimal("100000"))
        assert context.prec == 6
    assert result == "-123456.8"


def test_breakdown_signed_steps_preserve_exact_differences_at_low_precision() -> None:
    facts = [
        SimpleNamespace(canonical_concept=concept, fiscal_year=2025, value=Decimal(value))
        for concept, value in (
            ("revenue", "200000"),
            ("profit_before_tax", "200099.99999"),
            ("net_income", "150000.000001"),
        )
    ]
    # Ops 19's figures are already resolved; only the new breakdown runs at low precision.
    fund = fundamentals_for_facts(facts)
    with localcontext() as context:
        context.prec = 6
        breakdown = breakdown_for_facts(facts, fund)
        assert context.prec == 6
    rows = {row.key: row for row in breakdown.rows}
    assert rows["revenue_to_profit_before_tax"].cells[0].value == Decimal("99.99999")
    assert rows["profit_before_tax_to_earnings"].cells[0].value == Decimal("-50099.999989")
    assert rows["revenue_to_profit_before_tax"].cells[0].pct_of_revenue == "0.0"

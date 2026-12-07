"""Exact remainder allocation must not depend on Decimal division precision."""

from decimal import Decimal, localcontext
from types import SimpleNamespace

from fundamentals.engine import cents_summing_to_a_dollar, fundamentals_for_facts, per_dollar


def test_per_dollar_unequal_magnitudes_with_equal_remainders_use_bar_order() -> None:
    # 13 1/3, 3 1/3 and 83 1/3 cents have exactly equal fractional tenths.
    cents = cents_summing_to_a_dollar([Decimal("4"), Decimal("1"), Decimal("25")], Decimal("30"))
    assert [str(c) for c in cents] == ["13.4", "3.3", "83.3"]


def test_per_dollar_remainders_ignore_a_low_ambient_decimal_precision() -> None:
    with localcontext() as context:
        context.prec = 4
        cents = cents_summing_to_a_dollar(
            [Decimal("4"), Decimal("1"), Decimal("25")], Decimal("30")
        )
        assert [str(c) for c in cents] == ["13.4", "3.3", "83.3"]
        assert context.prec == 4


def test_per_dollar_storage_valid_extreme_shares_do_not_raise() -> None:
    # Every fact fits NUMERIC(28, 6). A tiny positive revenue and offsetting
    # cost/loss make the shares exceed the ambient 28-digit quantize precision.
    facts = [
        SimpleNamespace(canonical_concept=concept, fiscal_year=2025, value=Decimal(value))
        for concept, value in [
            ("revenue", "0.000001"),
            ("cogs", "10000000000000000000"),
            ("net_income", "-10000000000000000000"),
        ]
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    split = per_dollar(fund)
    assert split is not None
    assert [str(part.cents) for part in split.parts] == [
        "1000000000000000000000000000.0",
        "100.0",
        "-1000000000000000000000000000.0",
    ]
    assert split.bar is False


def test_per_dollar_add_up_guard_ignores_low_ambient_decimal_precision() -> None:
    facts = [
        SimpleNamespace(canonical_concept=concept, fiscal_year=2025, value=Decimal(value))
        for concept, value in [("revenue", "30"), ("cogs", "14"), ("net_income", "15")]
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    with localcontext() as context:
        context.prec = 1
        split = per_dollar(fund)
        assert split is not None
        assert [str(part.cents) for part in split.parts] == ["46.7", "3.3", "50.0"]
        assert context.prec == 1

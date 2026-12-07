"""Ops 20 AC 3: every reachable span prints its agreed plain-language label."""

from dataclasses import dataclass
from decimal import Decimal

import pytest

from fundamentals.engine import breakdown_for_facts, fundamentals_for_facts


@dataclass
class Fact:
    canonical_concept: str
    fiscal_year: int
    value: Decimal
    derivation: str | None = None


@pytest.mark.parametrize(
    "from_key,to_key,derived_ebit,expected_label",
    [
        ("revenue", "gross_profit", False, "Cost of making what it sold"),
        ("revenue", "ebit", False, "All operating costs"),
        ("revenue", "profit_before_tax", False, "Operating costs and non-operating items"),
        ("revenue", "earnings", False, "Costs, interest, tax and other items"),
        ("gross_profit", "ebit", False, "Running the business (SG&A and other operating costs)"),
        ("gross_profit", "profit_before_tax", False, "Operating costs and non-operating items"),
        ("gross_profit", "earnings", False, "Costs, interest, tax and other items"),
        ("ebit", "profit_before_tax", False, "Interest, investments and other non-operating items (net)"),
        ("ebit", "earnings", False, "Costs, interest, tax and other items"),
        ("profit_before_tax", "earnings", False, "Tax and other items"),
        ("gross_profit", "ebit", True, "Running the business and other items before interest"),
        ("ebit", "profit_before_tax", True, "Interest expense"),
    ],
)
def test_breakdown_span_uses_its_literal_label(from_key, to_key, derived_ebit, expected_label) -> None:
    # Revenue and earnings are required to build fundamentals. Include only the
    # target endpoints between them so no other total interrupts this span.
    values = {
        "revenue": "1000",
        "gross_profit": "450",
        "ebit": "200",
        "profit_before_tax": "150",
        "earnings": "100",
    }
    facts = [
        Fact(
            "net_income" if key == "earnings" else key,
            2025,
            Decimal(value),
            "ebit_pbt_plus_interest" if key == "ebit" and derived_ebit else None,
        )
        for key, value in values.items()
        if key in {"revenue", "earnings", from_key, to_key}
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    breakdown = breakdown_for_facts(facts, fund)
    assert breakdown is not None
    steps = [
        row for row in breakdown.rows
        if row.kind == "step" and (row.from_key, row.to_key) == (from_key, to_key)
    ]
    assert len(steps) == 1, "the requested span must be served exactly once"
    assert steps[0].label == expected_label

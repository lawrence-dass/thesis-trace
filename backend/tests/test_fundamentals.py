"""Story 10.4 — fundamentals summary and earnings waterfall (D12).

No versioned presentation-rule spec backs this module (unlike rewards_risks or
debt) because nothing here is a ThesisTrace classification — every value is
either a filed canonical fact or plain subtraction between two of them. The
tests therefore focus on three things: the waterfall always closes on the
filed earnings figure regardless of how much cost detail a filer's taxonomy
exposes, a structural gap degrades honestly (absent, never zero), and the
latest-year selection requires BOTH revenue and net income, not just either.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fundamentals.engine import (
    DERIVATION_GROSS_PROFIT,
    DERIVATION_OTHER_FROM_GROSS_PROFIT,
    DERIVATION_OTHER_FROM_REVENUE,
    NEGATIVE_PART_REASON,
    NO_COST_DETAIL_REASON,
    NON_COMPARABLE_COST_REASON,
    fundamentals_for_facts,
    per_dollar,
)


@dataclass
class FakeFact:
    canonical_concept: str
    fiscal_year: int
    value: Decimal
    accession_number: str = "0001-25-000001"
    period_end: date = date(2025, 12, 31)
    unit: str = "USD"


def _bar(fundamentals, stage: str):
    return next(b for b in fundamentals.waterfall if b.stage == stage)


def test_a_filer_with_filed_cogs_and_gross_profit_uses_the_filed_gross_profit() -> None:
    facts = [
        FakeFact("revenue", 2025, Decimal("1000")),
        FakeFact("cogs", 2025, Decimal("400")),
        FakeFact("gross_profit", 2025, Decimal("600")),
        FakeFact("net_income", 2025, Decimal("150")),
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    assert fund.fiscal_year == 2025

    gross_profit = _bar(fund, "gross_profit")
    assert gross_profit.figure.value == Decimal("600")
    assert gross_profit.figure.derivation is None  # filed, not derived
    assert gross_profit.figure.fact is not None

    cost = _bar(fund, "cost_of_revenue")
    assert cost.figure.value == Decimal("400")
    assert cost.figure.reason is None

    other = _bar(fund, "other")
    assert other.figure.derivation == DERIVATION_OTHER_FROM_GROSS_PROFIT
    assert other.figure.value == Decimal("450")  # 600 - 150

    # The waterfall closes on the filed earnings figure: revenue - cost - other == earnings.
    assert Decimal("1000") - cost.figure.value - other.figure.value == Decimal("150")


def test_a_filer_with_a_true_cost_of_sales_but_no_filed_gross_profit_derives_it() -> None:
    """CPB's shape (dev store FY2025, millions): `CostOfGoodsAndServicesSold`, no
    GrossProfit tag. Unflagged, so gross profit is revenue minus cost."""
    facts = [
        FakeFact("revenue", 2025, Decimal("10253")),
        FakeFact("cogs", 2025, Decimal("7134")),
        FakeFact("net_income", 2025, Decimal("602")),
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None

    gross_profit = _bar(fund, "gross_profit")
    assert gross_profit.figure.derivation == DERIVATION_GROSS_PROFIT
    assert gross_profit.figure.value == Decimal("3119")
    assert gross_profit.figure.fact is None  # derived, not filed — AD-19

    other = _bar(fund, "other")
    assert other.figure.derivation == DERIVATION_OTHER_FROM_GROSS_PROFIT
    assert other.figure.value == Decimal("2517")

    split = per_dollar(fund)
    assert [(p.stage, str(p.cents)) for p in split.parts] == [
        ("cost_of_revenue", "69.6"),
        ("other", "24.5"),
        ("earnings", "5.9"),
    ]


SUNCOR_2025 = [
    FakeFact("revenue", 2025, Decimal("52377")),
    FakeFact("cogs", 2025, Decimal("36100")),
    FakeFact("net_income", 2025, Decimal("5918")),
]


def test_a_flagged_cost_is_withheld_and_never_becomes_gross_profit() -> None:
    """Ops 41, Suncor FY2025 (millions): its only cost is inventories expensed,
    which the IFRS mapping marks `like_for_like: false`. The audit found the page
    calling 52,377 - 36,100 = 16,277 gross profit and 68.9 cents "cost of making
    what it sold". Neither figure is shown now."""
    fund = fundamentals_for_facts(SUNCOR_2025, frozenset({("cogs", 2025)}))
    assert fund is not None

    cost = _bar(fund, "cost_of_revenue")
    assert cost.figure.value is None
    assert cost.figure.fact is None
    assert cost.figure.reason == NON_COMPARABLE_COST_REASON

    gross_profit = _bar(fund, "gross_profit")
    assert gross_profit.figure.value is None
    assert gross_profit.figure.derivation is None
    assert gross_profit.figure.reason == NON_COMPARABLE_COST_REASON

    other = _bar(fund, "other")
    assert other.figure.derivation == DERIVATION_OTHER_FROM_REVENUE
    assert other.figure.value == Decimal("46459")  # 52,377 - 5,918

    split = per_dollar(fund)
    assert [(p.stage, str(p.cents)) for p in split.parts] == [("other", "88.7"), ("earnings", "11.3")]
    assert split.bar is True


def test_the_flag_is_per_year() -> None:
    """A flag on another year's cost leaves this year's derivation alone."""
    fund = fundamentals_for_facts(SUNCOR_2025, frozenset({("cogs", 2024)}))
    assert _bar(fund, "gross_profit").figure.value == Decimal("16277")


def test_a_flagged_cost_beside_a_filed_gross_profit_keeps_the_filed_figure() -> None:
    """No live filer has this shape. The filed gross profit stands; the cost
    row is withheld, so the parts no longer sum to revenue and no split is shown
    rather than a split missing its largest part."""
    facts = [*SUNCOR_2025, FakeFact("gross_profit", 2025, Decimal("20000"))]
    fund = fundamentals_for_facts(facts, frozenset({("cogs", 2025)}))

    assert _bar(fund, "cost_of_revenue").figure.reason == NON_COMPARABLE_COST_REASON
    gross_profit = _bar(fund, "gross_profit")
    assert gross_profit.figure.value == Decimal("20000")
    assert gross_profit.figure.fact is not None
    assert per_dollar(fund) is None


def test_a_filer_with_no_cost_detail_at_all_degrades_honestly_never_zero() -> None:
    """CP's shape: a railroad tags neither cogs nor gross_profit, reporting
    functional expense categories instead (verified live 2026-08-27)."""
    facts = [
        FakeFact("revenue", 2025, Decimal("15078")),
        FakeFact("net_income", 2025, Decimal("4141")),
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None

    cost = _bar(fund, "cost_of_revenue")
    assert cost.figure.value is None
    assert cost.figure.reason == NO_COST_DETAIL_REASON

    gross_profit = _bar(fund, "gross_profit")
    assert gross_profit.figure.value is None
    assert gross_profit.figure.reason == NO_COST_DETAIL_REASON

    other = _bar(fund, "other")
    assert other.figure.derivation == DERIVATION_OTHER_FROM_REVENUE
    assert other.figure.value == Decimal("15078") - Decimal("4141")

    # An absent bar contributes nothing (never a defaulted zero-that-lies): the
    # waterfall still closes treating the absent cost bar as a no-op.
    earnings = _bar(fund, "earnings")
    assert Decimal("15078") - other.figure.value == earnings.figure.value


def test_no_year_with_both_revenue_and_net_income_returns_none() -> None:
    facts = [FakeFact("revenue", 2025, Decimal("100"))]
    assert fundamentals_for_facts(facts) is None
    assert fundamentals_for_facts([]) is None


def test_picks_the_latest_year_where_both_revenue_and_net_income_resolve() -> None:
    facts = [
        FakeFact("revenue", 2024, Decimal("900")),
        FakeFact("net_income", 2024, Decimal("100")),
        # 2025 has revenue but net income has not been filed for it yet.
        FakeFact("revenue", 2025, Decimal("1000")),
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    assert fund.fiscal_year == 2024


def test_revenue_and_earnings_are_filed_not_derived() -> None:
    facts = [
        FakeFact("revenue", 2025, Decimal("1000")),
        FakeFact("net_income", 2025, Decimal("150")),
    ]
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    assert fund.revenue.derivation is None
    assert fund.revenue.fact is not None
    assert fund.earnings.derivation is None
    assert fund.earnings.fact is not None


# --- Ops 19: "out of every $1 of revenue" ------------------------------------
# Expected cents are LITERALS (CLAUDE.md story rule 5). The inputs are the prod
# API's /overview figures on 2026-12-06; CCJ and OTEX are the two live filers
# whose half-up shares miss $1.00 (99.9 and 100.1), so they pin D-19-1.


def _fund(revenue, net_income, cogs=None, gross_profit=None):
    facts = [FakeFact("revenue", 2025, Decimal(revenue)), FakeFact("net_income", 2025, Decimal(net_income))]
    if cogs is not None:
        facts.append(FakeFact("cogs", 2025, Decimal(cogs)))
    if gross_profit is not None:
        facts.append(FakeFact("gross_profit", 2025, Decimal(gross_profit)))
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    return fund


def _cents(pd) -> list[str]:
    return [str(p.cents) for p in pd.parts]


def test_per_dollar_ko_fy2025_live_figures() -> None:
    pd = per_dollar(_fund("47941000000", "13107000000", cogs="18397000000", gross_profit="29544000000"))
    assert pd is not None
    assert [p.stage for p in pd.parts] == ["cost_of_revenue", "other", "earnings"]
    assert _cents(pd) == ["38.4", "34.3", "27.3"]
    assert pd.bar is True
    assert pd.bar_reason is None


def test_per_dollar_ccj_gets_the_missing_tenth_by_largest_remainder() -> None:
    # Half-up: 72.1 / 10.9 / 16.9 = 99.9. Remainders .033 / .034 / .031.
    pd = per_dollar(_fund("3481933000", "589542000", cogs="2511660000", gross_profit="970273000"))
    assert pd is not None
    assert _cents(pd) == ["72.1", "11.0", "16.9"]


def test_per_dollar_otex_loses_the_extra_tenth_by_largest_remainder() -> None:
    # Half-up: 26.3 / 61.5 / 12.3 = 100.1. Floors 26.2 / 61.4 / 12.2 = 99.8;
    # the two tenths go to remainders .078 and .064, not to 12.256's .056.
    pd = per_dollar(_fund("5246401000", "643022000", cogs="1377940000", gross_profit="3868461000"))
    assert pd is not None
    assert _cents(pd) == ["26.3", "61.5", "12.2"]


def test_per_dollar_cp_has_two_parts_and_never_a_zero_cost_part() -> None:
    pd = per_dollar(_fund("15078000000", "4141000000"))
    assert pd is not None
    assert [p.stage for p in pd.parts] == ["other", "earnings"]
    assert _cents(pd) == ["72.5", "27.5"]
    assert pd.parts[0].figure.derivation == DERIVATION_OTHER_FROM_REVENUE
    assert pd.bar is True


def test_per_dollar_a_loss_year_keeps_signed_rows_and_draws_no_bar() -> None:
    # Revenue 100, cost 70, gross profit 30, earnings -10, so other = 40.
    pd = per_dollar(_fund("100", "-10", cogs="70"))
    assert pd is not None
    assert _cents(pd) == ["70.0", "40.0", "-10.0"]
    assert pd.bar is False
    assert pd.bar_reason == NEGATIVE_PART_REASON


def test_per_dollar_negative_part_with_a_remainder_floors_toward_negative_infinity() -> None:
    # Revenue 3, cost 2, earnings -0.5, so other 1.5. Shares 66.66.., 50.0, -16.66..
    # Floors 66.6 / 50.0 / -16.7 (toward negative infinity) = 99.9. Remainders
    # .0666 / 0 / .0333, so the tenth goes to 66.6. Truncating toward zero would
    # give -16.6 and a different answer.
    pd = per_dollar(_fund("3", "-0.5", cogs="2"))
    assert pd is not None
    assert _cents(pd) == ["66.7", "50.0", "-16.7"]
    assert pd.bar is False


def test_per_dollar_break_even_draws_no_bar() -> None:
    # Earnings exactly zero: a 0.0 part has no width, so no bar (AD-16).
    # Found by mutating `value > 0` to `>= 0` (T6).
    pd = per_dollar(_fund("100", "0", cogs="60"))
    assert pd is not None
    assert _cents(pd) == ["60.0", "40.0", "0.0"]
    assert pd.bar is False
    assert pd.bar_reason == NEGATIVE_PART_REASON


def test_per_dollar_tie_goes_to_the_earlier_part() -> None:
    # Three equal thirds: floors 33.3 each = 99.9, equal remainders.
    pd = per_dollar(_fund("3", "1", cogs="1"))
    assert pd is not None
    assert _cents(pd) == ["33.4", "33.3", "33.3"]


def test_per_dollar_refuses_parts_that_do_not_add_up_to_revenue() -> None:
    # D-19-5: a filed gross profit of 650 against revenue 1000 - cogs 400 = 600.
    # cost 400 + other 500 + earnings 150 = 1050, not 1000: no forced split.
    assert per_dollar(_fund("1000", "150", cogs="400", gross_profit="650")) is None


def test_per_dollar_refuses_zero_revenue() -> None:
    assert per_dollar(_fund("0", "-5")) is None


def test_per_dollar_always_sums_to_exactly_one_dollar() -> None:
    cases = [
        _fund("47941000000", "13107000000", cogs="18397000000", gross_profit="29544000000"),
        _fund("3481933000", "589542000", cogs="2511660000", gross_profit="970273000"),
        _fund("5246401000", "643022000", cogs="1377940000", gross_profit="3868461000"),
        _fund("15078000000", "4141000000"),
        _fund("100", "-10", cogs="70"),
        _fund("3", "-0.5", cogs="2"),
        _fund("3", "1", cogs="1"),
        _fund("7", "1", cogs="3"),
    ]
    for fund in cases:
        pd = per_dollar(fund)
        assert pd is not None
        assert sum(p.cents for p in pd.parts) == Decimal("100.0")
        assert all(p.cents == p.cents.quantize(Decimal("0.1")) for p in pd.parts)


def test_per_dollar_part_figures_are_the_waterfall_figures() -> None:
    """A legend chip must cite exactly what the old bar cited."""
    fund = _fund("1000", "150", cogs="400")
    pd = per_dollar(fund)
    assert pd is not None
    assert [part.stage for part in pd.parts] == ["cost_of_revenue", "other", "earnings"]
    for part in pd.parts:
        assert part.figure is _bar(fund, part.stage).figure


def test_per_dollar_small_loss_can_be_allocated_zero_cents() -> None:
    pd = per_dollar(_fund("100", "-0.01", cogs="60"))
    assert pd is not None
    assert _cents(pd) == ["60.0", "40.0", "0.0"]
    assert pd.parts[2].figure.value == Decimal("-0.01")
    assert pd.bar is False

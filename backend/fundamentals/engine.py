"""Fundamentals summary and earnings waterfall (Story 10.4, D12).

Presents canonical facts only — revenue, cost of revenue, gross profit and net
income for the latest fiscal year that resolves both revenue and net income.
Unlike `rewards_risks` or `debt`, this module applies no threshold, band, or
selection judgment of its own: gross profit is either the filer's own filed
`GrossProfit` tag, or plain subtraction (revenue - cost of revenue) when only
the leaves are filed — the same class of arithmetic as reverse DCF's
`free_cash_flow = cash_from_operations - capex` (AD-1/AD-19: the derivation is
named and carried in provenance, never presented as a filed line item). No
versioned presentation-rule spec is needed because nothing here is a
ThesisTrace-authored classification.

DEGRADATION IS PER-FILER, NOT PER-YEAR, AND STRUCTURAL. CP (railroad) tags no
COGS or GrossProfit concept at all — it reports functional expense categories
instead — so the cost-of-revenue and gross-profit bars are both ABSENT with a
stated reason, never rendered as zero (AD-16). Suncor (IFRS, by-nature expense
presentation) tags COGS but no GrossProfit line, so its gross-profit bar is
DERIVED rather than absent. Verified live against real canonical_facts rows,
2026-08-27: CP/QSR carry neither cogs nor gross_profit for any year; Suncor
carries cogs but not gross_profit; BCE/CCJ/OTEX/SHOP carry both, and in every
observed year revenue - cogs equals the filed gross_profit exactly.

The "other" bar (gross profit, or revenue when gross profit is absent, down to
net income) is ALWAYS computable — revenue and net income are the two required
inputs for this module to produce anything at all — so the waterfall always
closes on the filed earnings figure regardless of how much cost detail a
filer's taxonomy exposes.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext

REVENUE_CONCEPT = "revenue"
COST_CONCEPT = "cogs"
GROSS_PROFIT_CONCEPT = "gross_profit"
EARNINGS_CONCEPT = "net_income"

#: Every canonical concept this module reads. Declared here (not just used
#: inline) so the caller can widen its single fact query without a second
#: round trip — same shape as `debt.engine`'s NUMERATOR_CONCEPT/DENOMINATOR_CONCEPT
#: and `valuation.overview`'s DCF_CONCEPTS.
FUNDAMENTALS_CONCEPTS: tuple[str, ...] = (
    REVENUE_CONCEPT,
    COST_CONCEPT,
    GROSS_PROFIT_CONCEPT,
    EARNINGS_CONCEPT,
)

DERIVATION_GROSS_PROFIT = "fundamentals_v1.gross_profit_from_revenue_minus_cogs"
DERIVATION_OTHER_FROM_GROSS_PROFIT = "fundamentals_v1.other_from_gross_profit_minus_earnings"
DERIVATION_OTHER_FROM_REVENUE = "fundamentals_v1.other_from_revenue_minus_earnings"

#: Each rule's operands, first minus second (Ops 18b). The citation card lists
#: these as the figure's inputs. `test_fundamentals_rule_operands` holds the
#: declaration to the arithmetic below, so the two cannot drift apart.
FUNDAMENTALS_RULE_OPERANDS: dict[str, tuple[str, str]] = {
    DERIVATION_GROSS_PROFIT: (REVENUE_CONCEPT, COST_CONCEPT),
    DERIVATION_OTHER_FROM_GROSS_PROFIT: (GROSS_PROFIT_CONCEPT, EARNINGS_CONCEPT),
    DERIVATION_OTHER_FROM_REVENUE: (REVENUE_CONCEPT, EARNINGS_CONCEPT),
}

NO_COST_DETAIL_REASON = (
    "Not disclosed — this filer reports functional expense categories rather "
    "than a cost-of-revenue or gross-profit line."
)


@dataclass(frozen=True)
class FundamentalsFigure:
    """One headline figure or waterfall bar value.

    `fact` carries the CanonicalFact this value came from (for provenance) when
    the value is a filed tag; `derivation` names the rule when it is computed
    from other facts instead (AD-19 — a derived figure must never be presented
    as though a line item in the filing states it). Exactly one of
    (`value` is None) or (`fact`/`derivation` populated) holds for a present
    bar; an absent bar carries `reason` instead of `value`.
    """

    value: Decimal | None
    fact: object | None  # CanonicalFact | None — duck-typed to avoid an app.models import here
    derivation: str | None
    reason: str | None


@dataclass(frozen=True)
class WaterfallBar:
    stage: str  # "revenue" | "cost_of_revenue" | "gross_profit" | "other" | "earnings"
    #: "total" bars are drawn from zero (revenue, gross profit, earnings);
    #: "decrease" bars float between the previous and next total.
    bar_type: str
    figure: FundamentalsFigure


@dataclass(frozen=True)
class Fundamentals:
    fiscal_year: int
    revenue: FundamentalsFigure
    earnings: FundamentalsFigure
    waterfall: list[WaterfallBar]


def _as_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def _filed(fact) -> FundamentalsFigure:
    return FundamentalsFigure(value=_as_decimal(fact.value), fact=fact, derivation=None, reason=None)


def _derived(value: Decimal, derivation: str) -> FundamentalsFigure:
    return FundamentalsFigure(value=value, fact=None, derivation=derivation, reason=None)


def _absent(reason: str) -> FundamentalsFigure:
    return FundamentalsFigure(value=None, fact=None, derivation=None, reason=reason)


def fundamentals_for_facts(facts) -> Fundamentals | None:
    """The fundamentals summary and waterfall for the latest fiscal year that
    resolves both revenue and net income.

    Takes facts the caller has already fetched (`facts` items need
    `.canonical_concept`, `.fiscal_year`, `.value`, plus whatever the caller
    wants surfaced as provenance) rather than issuing a query of its own — the
    read path stays one pass over materialized rows (AD-1).

    Returns None when no fiscal year resolves both required figures — there is
    nothing honest to show, not even an empty waterfall.
    """
    by_year: dict[int, dict[str, object]] = {}
    for fact in facts:
        if fact.canonical_concept in FUNDAMENTALS_CONCEPTS:
            by_year.setdefault(fact.fiscal_year, {})[fact.canonical_concept] = fact

    candidate_years = [
        year
        for year, concepts in by_year.items()
        if REVENUE_CONCEPT in concepts and EARNINGS_CONCEPT in concepts
    ]
    if not candidate_years:
        return None
    fiscal_year = max(candidate_years)
    concepts = by_year[fiscal_year]

    revenue_fact = concepts[REVENUE_CONCEPT]
    earnings_fact = concepts[EARNINGS_CONCEPT]
    revenue_value = _as_decimal(revenue_fact.value)
    earnings_value = _as_decimal(earnings_fact.value)
    if revenue_value is None or earnings_value is None:
        return None

    revenue_figure = _filed(revenue_fact)
    earnings_figure = _filed(earnings_fact)

    cost_fact = concepts.get(COST_CONCEPT)
    cost_value = _as_decimal(cost_fact.value) if cost_fact is not None else None
    gross_profit_fact = concepts.get(GROSS_PROFIT_CONCEPT)
    gross_profit_value = _as_decimal(gross_profit_fact.value) if gross_profit_fact is not None else None

    if cost_fact is not None and cost_value is not None:
        cost_figure = _filed(cost_fact)
    else:
        cost_figure = _absent(NO_COST_DETAIL_REASON)

    if gross_profit_fact is not None and gross_profit_value is not None:
        gross_profit_figure = _filed(gross_profit_fact)
    elif cost_value is not None:
        gross_profit_value = revenue_value - cost_value
        gross_profit_figure = _derived(gross_profit_value, DERIVATION_GROSS_PROFIT)
    else:
        gross_profit_value = None
        gross_profit_figure = _absent(NO_COST_DETAIL_REASON)

    if gross_profit_value is not None:
        other_value = gross_profit_value - earnings_value
        other_figure = _derived(other_value, DERIVATION_OTHER_FROM_GROSS_PROFIT)
    else:
        other_value = revenue_value - earnings_value
        other_figure = _derived(other_value, DERIVATION_OTHER_FROM_REVENUE)

    waterfall = [
        WaterfallBar("revenue", "total", revenue_figure),
        WaterfallBar("cost_of_revenue", "decrease", cost_figure),
        WaterfallBar("gross_profit", "total", gross_profit_figure),
        WaterfallBar("other", "decrease", other_figure),
        WaterfallBar("earnings", "total", earnings_figure),
    ]

    return Fundamentals(
        fiscal_year=fiscal_year,
        revenue=revenue_figure,
        earnings=earnings_figure,
        waterfall=waterfall,
    )


# --- "Out of every $1 of revenue" (Ops 19, #204) -----------------------------

#: The waterfall stages that split revenue, in bar order. Revenue is the whole;
#: gross profit is a subtotal, not a part.
PER_DOLLAR_STAGES: tuple[str, ...] = ("cost_of_revenue", "other", "earnings")

NEGATIVE_PART_REASON = (
    "One part is zero or negative this year, so a bar of the whole dollar can't show it. "
    "The rows below give each part's signed share."
)

_TENTH = Decimal("0.1")


@dataclass(frozen=True)
class PerDollarPart:
    stage: str
    #: Share of revenue in cents, one decimal place, as computed by
    #: `cents_summing_to_a_dollar` — never re-derived downstream.
    cents: Decimal
    figure: FundamentalsFigure


@dataclass(frozen=True)
class PerDollar:
    parts: list[PerDollarPart]
    #: True only when every part is above zero: a negative part has no width.
    bar: bool
    bar_reason: str | None


def _per_dollar_precision(values: list[Decimal]) -> int:
    # Cover the full input digit span, scaling by 1000, and cancellation of
    # offsetting parts. Neither division nor the add-up guard may inherit an
    # ambient precision too small for otherwise valid stored NUMERIC values.
    return max(
        1,
        max(value.adjusted() for value in values)
        - min(value.as_tuple().exponent for value in values)
        + 10,
    )


def cents_summing_to_a_dollar(values: list[Decimal], whole: Decimal) -> list[Decimal]:
    """Each value's share of `whole` in cents to one decimal, summing to exactly
    100.0 (D-19-1, largest remainder).

    Floor every share to a tenth (toward negative infinity, so a negative part
    floors the same way as a positive one), then hand the missing tenths to the
    parts with the largest remainders. Ties go to the earlier part. Half-up
    rounding of each part alone gives CCJ FY2025 99.9 and OTEX FY2026 100.1.

    Requires `sum(values) == whole`; the caller checks it, because forcing a
    mismatched set to 100.0 would hide the mismatch.
    """
    with localcontext() as context:
        context.prec = max(context.prec, _per_dollar_precision([*values, whole]))
        tenths: list[int] = []
        remainders: list[Decimal] = []
        for value in values:
            # Work in integer tenths and compare exact remainders over the
            # common denominator. Recurring division can make equal remainders
            # appear unequal when the shares have different magnitudes.
            quotient, remainder = divmod(value * 1000, whole)
            # Decimal divmod truncates toward zero; D-19-1 requires floor.
            if remainder < 0:
                quotient -= 1
                remainder += whole
            tenths.append(int(quotient))
            remainders.append(remainder)
        missing_tenths = 1000 - sum(tenths)
        by_remainder = sorted(range(len(values)), key=lambda i: (-remainders[i], i))
        for i in by_remainder[:missing_tenths]:
            tenths[i] += 1
        return [Decimal(value) * _TENTH for value in tenths]


def per_dollar(fund: Fundamentals) -> PerDollar | None:
    """Revenue split into the parts the page draws as one 100% bar (Ops 19).

    A pure function over `fundamentals_for_facts`'s result: no query (AD-1).
    An absent stage (CP's cost of revenue) is left out, never given 0.0.

    Returns None when there is no honest split to show: revenue at or below
    zero, or parts that don't add up to revenue exactly (D-19-5). The second
    can happen only when a filer's FILED gross profit differs from revenue
    minus its filed cost of revenue; no live filer does that today.
    """
    revenue = fund.revenue.value
    if revenue is None or revenue <= 0:
        return None
    present = [
        bar for bar in fund.waterfall if bar.stage in PER_DOLLAR_STAGES and bar.figure.value is not None
    ]
    values = [bar.figure.value for bar in present]
    with localcontext() as context:
        context.prec = max(context.prec, _per_dollar_precision([*values, revenue]))
        if sum(values) != revenue:
            return None
    cents = cents_summing_to_a_dollar(values, revenue)
    parts = [
        PerDollarPart(stage=bar.stage, cents=c, figure=bar.figure) for bar, c in zip(present, cents, strict=True)
    ]
    bar = all(value > 0 for value in values)
    return PerDollar(parts=parts, bar=bar, bar_reason=None if bar else NEGATIVE_PART_REASON)

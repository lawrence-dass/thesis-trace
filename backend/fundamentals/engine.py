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
presentation) files no GrossProfit and no cost of sales; its `cogs` is
inventories expensed, a source the mapping marks `like_for_like: false`. Ops 41
(2026-12-09): such a cost is withheld and never subtracted into gross profit, so
Suncor's two bars are absent with NON_COMPARABLE_COST_REASON. Filers whose cost
is a true cost of sales (CPB, QSR, ZTS on the 2026-12-09 dev DB) still derive
gross profit from it; BCE/CCJ/OTEX/SHOP file both, and in every year observed
2026-08-27 revenue - cogs equalled the filed gross_profit exactly.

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
#: Read only by the full breakdown (Ops 20).
EBIT_CONCEPT = "ebit"
PROFIT_BEFORE_TAX_CONCEPT = "profit_before_tax"

#: Every canonical concept this module reads. Declared here (not just used
#: inline) so the caller can widen its single fact query without a second
#: round trip — same shape as `debt.engine`'s NUMERATOR_CONCEPT/DENOMINATOR_CONCEPT
#: and `valuation.overview`'s DCF_CONCEPTS.
FUNDAMENTALS_CONCEPTS: tuple[str, ...] = (
    REVENUE_CONCEPT,
    COST_CONCEPT,
    GROSS_PROFIT_CONCEPT,
    EARNINGS_CONCEPT,
    EBIT_CONCEPT,
    PROFIT_BEFORE_TAX_CONCEPT,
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

#: Ops 41: the year's cost was selected from a source the mapping marks
#: `like_for_like: false` (Suncor's inventories expensed). It is not a full cost
#: of sales, so it is neither shown as one nor subtracted into gross profit.
NON_COMPARABLE_COST_REASON = (
    "Not shown — this filer reports only the cost of inventories it expensed, which "
    "leaves out labour and other service costs. That is not a full cost of sales, so "
    "ThesisTrace does not show it as one or work out gross profit from it."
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


def _by_year(facts) -> dict[int, dict[str, object]]:
    by_year: dict[int, dict[str, object]] = {}
    for fact in facts:
        if fact.canonical_concept in FUNDAMENTALS_CONCEPTS:
            by_year.setdefault(fact.fiscal_year, {})[fact.canonical_concept] = fact
    return by_year


def _cost_and_gross_profit(
    concepts: dict[str, object], revenue_value: Decimal, *, cost_flagged: bool = False
) -> tuple[FundamentalsFigure, FundamentalsFigure]:
    """One year's cost of revenue and gross profit: the filed `GrossProfit`, else
    revenue minus filed cost (`fundamentals_v1`), else absent with the reason.

    The one rule for both Ops 19's year and the breakdown's prior year (Ops 20),
    so the two can never derive gross profit differently.

    `cost_flagged` (Ops 41): the year's cost came from a source the mapping marks
    `like_for_like: false`. It is then withheld, and gross profit is only ever the
    filed fact, never derived from it.
    """
    cost_fact = concepts.get(COST_CONCEPT)
    cost_value = _as_decimal(cost_fact.value) if cost_fact is not None else None
    gross_profit_fact = concepts.get(GROSS_PROFIT_CONCEPT)
    gross_profit_value = _as_decimal(gross_profit_fact.value) if gross_profit_fact is not None else None
    no_cost_reason = NO_COST_DETAIL_REASON
    if cost_value is not None and cost_flagged:
        cost_value = None
        no_cost_reason = NON_COMPARABLE_COST_REASON

    cost_figure = _filed(cost_fact) if cost_value is not None else _absent(no_cost_reason)

    if gross_profit_value is not None:
        gross_profit_figure = _filed(gross_profit_fact)
    elif cost_value is not None:
        gross_profit_figure = _derived(revenue_value - cost_value, DERIVATION_GROSS_PROFIT)
    else:
        gross_profit_figure = _absent(no_cost_reason)
    return cost_figure, gross_profit_figure


def _cost_is_flagged(flagged, fiscal_year: int) -> bool:
    return (COST_CONCEPT, fiscal_year) in flagged


def fundamentals_for_facts(facts, flagged=frozenset()) -> Fundamentals | None:
    """The fundamentals summary and waterfall for the latest fiscal year that
    resolves both revenue and net income.

    Takes facts the caller has already fetched (`facts` items need
    `.canonical_concept`, `.fiscal_year`, `.value`, plus whatever the caller
    wants surfaced as provenance) rather than issuing a query of its own — the
    read path stays one pass over materialized rows (AD-1). `flagged` holds the
    (canonical_concept, fiscal_year) keys selected from a `like_for_like: false`
    source (`scoring.facts.source_mismatches`), resolved by the caller likewise.

    Returns None when no fiscal year resolves both required figures — there is
    nothing honest to show, not even an empty waterfall.
    """
    by_year = _by_year(facts)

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

    cost_figure, gross_profit_figure = _cost_and_gross_profit(
        concepts, revenue_value, cost_flagged=_cost_is_flagged(flagged, fiscal_year)
    )
    gross_profit_value = gross_profit_figure.value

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


# --- "See the full breakdown" (Ops 20, #205) ---------------------------------

#: The filed totals, top of the income statement to the bottom (AC 1).
BREAKDOWN_TOTALS: tuple[str, ...] = (
    "revenue",
    "gross_profit",
    "ebit",
    "profit_before_tax",
    "earnings",
)

#: The canonical rule whose output IS profit before tax plus interest expense
#: (`derivations_v*.yaml`). When the latest year's `ebit` came from it, the
#: ebit → profit-before-tax step is exactly minus interest expense (D-20-3).
EBIT_FROM_PBT_PLUS_INTEREST = "ebit_pbt_plus_interest"

TOTAL_LABELS: dict[str, str] = {
    "revenue": "Revenue",
    "gross_profit": "Gross profit",
    "ebit": "Operating profit",
    "profit_before_tax": "Profit before tax",
    "earnings": "Earnings",
}
EBIT_DERIVED_LABEL = "Earnings before interest and tax"

_COSTS_INTEREST_TAX = "Costs, interest, tax and other items"
_OPERATING_AND_NON_OPERATING = "Operating costs and non-operating items"

#: One plain-language label per span the engine can produce (AC 3). Every
#: ordered pair of totals is a key, so the table is total: a test enumerates
#: all 10.
STEP_LABELS: dict[tuple[str, str], str] = {
    ("revenue", "gross_profit"): "Cost of making what it sold",
    ("revenue", "ebit"): "All operating costs",
    ("revenue", "profit_before_tax"): _OPERATING_AND_NON_OPERATING,
    ("revenue", "earnings"): _COSTS_INTEREST_TAX,
    ("gross_profit", "ebit"): "Running the business (SG&A and other operating costs)",
    ("gross_profit", "profit_before_tax"): _OPERATING_AND_NON_OPERATING,
    ("gross_profit", "earnings"): _COSTS_INTEREST_TAX,
    ("ebit", "profit_before_tax"): "Interest, investments and other non-operating items (net)",
    ("ebit", "earnings"): _COSTS_INTEREST_TAX,
    ("profit_before_tax", "earnings"): "Tax and other items",
}

#: The two labels that change when `ebit` is rebuilt (D-20-3), and only those.
STEP_LABELS_EBIT_DERIVED: dict[tuple[str, str], str] = {
    ("gross_profit", "ebit"): "Running the business and other items before interest",
    ("ebit", "profit_before_tax"): "Interest expense",
}

ABSENT_REASONS: dict[str, str] = {
    "gross_profit": NO_COST_DETAIL_REASON,
    "ebit": (
        "Not disclosed — this filer reports no operating-profit line, and it can't be "
        "rebuilt from profit before tax and interest expense."
    ),
    "profit_before_tax": "Not disclosed for this year.",
    "earnings": "Not disclosed for this year.",
}
NOT_REPORTED_LAST_YEAR = "not reported last year"
NOT_REPORTED_THIS_YEAR = "not reported this year"
LAST_YEAR_NOT_POSITIVE = "last year was zero or negative"
NON_POSITIVE_REVENUE_SHARE_REASON = "share unavailable: revenue was zero or negative that year"


@dataclass(frozen=True)
class BreakdownCell:
    """One year of one row. `value` is None when the year has no figure for the
    row; `reason` then says why (an absent total), or is None for a step whose
    endpoint is missing that year (the page prints "—"). A present amount keeps
    its figure when the share is undefined; reason then explains that share."""

    value: Decimal | None
    #: Signed, one decimal place, `ROUND_HALF_UP`; None when `value` is None.
    pct_of_revenue: str | None
    #: Totals only: the figure this value came from, for its citation.
    figure: FundamentalsFigure | None = None
    reason: str | None = None


@dataclass(frozen=True)
class BreakdownRow:
    kind: str  # "total" | "step" | "absent"
    key: str
    label: str
    #: One per year in `Breakdown.years`.
    cells: list[BreakdownCell]
    #: Steps only.
    from_key: str | None = None
    to_key: str | None = None
    #: Totals only (D-20-4): this year ÷ last year − 1, as a signed percentage
    #: string, or None with `change_reason` saying why.
    change: str | None = None
    change_reason: str | None = None


@dataclass(frozen=True)
class Breakdown:
    #: [latest] or [latest, prior].
    years: list[int]
    rows: list[BreakdownRow]
    #: True when the latest year's `ebit` is `ebit_pbt_plus_interest`'s output.
    ebit_derived: bool


def _percent_one_decimal(numerator: Decimal, denominator: Decimal) -> str:
    """`numerator / denominator` as a percentage, one decimal place, rounded
    half-up: ties away from zero, so -0.05 → "-0.1" mirrors 0.05 → "0.1".

    Exact, like `cents_summing_to_a_dollar`: an integer count of tenths plus a
    remainder compared over the common denominator. Dividing first and then
    quantizing would round twice, and a recurring quotient rounded to the
    context precision can land on (or off) a tie the exact value isn't on.
    Never the context default of half-even (project-context, 2026-08-13).
    `denominator` is positive: both callers guard it.
    """
    with localcontext() as context:
        context.prec = max(context.prec, _per_dollar_precision([numerator, denominator]))
        tenths, remainder = divmod(abs(numerator) * 1000, denominator)
        if remainder * 2 >= denominator:
            tenths += 1
        result = Decimal(int(tenths)) * _TENTH
    if numerator < 0 and result != 0:
        # Unary minus applies the ambient context and can round this exact result.
        result = result.copy_negate()
    return str(result)


def _pct(value: Decimal, revenue: Decimal) -> str:
    return _percent_one_decimal(value, revenue)


def _breakdown_difference(next_value: Decimal, previous_value: Decimal) -> Decimal:
    """Subtract stored totals exactly before rounding their percentage, if any."""
    with localcontext() as context:
        context.prec = max(context.prec, _per_dollar_precision([next_value, previous_value]))
        return next_value - previous_value


def _change(latest: Decimal, prior: Decimal) -> str:
    return _percent_one_decimal(_breakdown_difference(latest, prior), prior)


def _year_totals(
    concepts: dict[str, object], revenue_figure: FundamentalsFigure, *, cost_flagged: bool
) -> dict[str, FundamentalsFigure]:
    """Every PRESENT total for one year, as figures. Revenue is given (it was
    already required); gross profit follows Ops 19's rule exactly."""
    totals: dict[str, FundamentalsFigure] = {"revenue": revenue_figure}
    _, gross_profit = _cost_and_gross_profit(concepts, revenue_figure.value, cost_flagged=cost_flagged)
    if gross_profit.value is not None:
        totals["gross_profit"] = gross_profit
    for key, concept in (
        ("ebit", EBIT_CONCEPT),
        ("profit_before_tax", PROFIT_BEFORE_TAX_CONCEPT),
        ("earnings", EARNINGS_CONCEPT),
    ):
        fact = concepts.get(concept)
        if fact is not None and _as_decimal(fact.value) is not None:
            totals[key] = _filed(fact)
    return totals


def breakdown_for_facts(facts, fund: Fundamentals, flagged=frozenset()) -> Breakdown | None:
    """Revenue to earnings, step by step, for Ops 19's year and the one before.

    A pure function over facts the caller already fetched (AD-1); `flagged` is
    `fundamentals_for_facts`'s, and must be the same set (Ops 41). The latest
    year's revenue, gross profit and earnings are `fund`'s own figures, so the
    table and the per-dollar block can't disagree (D-20-6).

    Rows come from the LATEST year (D-20-1): its present totals in order, an
    `absent` row where a total is missing, and one step between each pair of
    consecutive present totals. The prior year fills the same rows: a step's
    prior value only when that year has both its endpoints, a total's whenever
    the year has it (even if the latest year does not).

    Returns None when the latest revenue is zero or negative: no share of it
    means anything.
    """
    revenue = fund.revenue.value
    if revenue is None or revenue <= 0:
        return None

    by_year = _by_year(facts)
    gross_profit_bar = next(bar for bar in fund.waterfall if bar.stage == "gross_profit")
    latest = _year_totals(
        by_year.get(fund.fiscal_year, {}),
        fund.revenue,
        cost_flagged=_cost_is_flagged(flagged, fund.fiscal_year),
    )
    # D-20-6: Ops 19's own figure objects, not equal copies.
    latest["revenue"] = fund.revenue
    latest["earnings"] = fund.earnings
    if gross_profit_bar.figure.value is not None:
        latest["gross_profit"] = gross_profit_bar.figure

    prior_year = fund.fiscal_year - 1
    prior_concepts = by_year.get(prior_year, {})
    prior_revenue_fact = prior_concepts.get(REVENUE_CONCEPT)
    prior_revenue = _as_decimal(prior_revenue_fact.value) if prior_revenue_fact is not None else None
    prior = (
        _year_totals(
            prior_concepts,
            _filed(prior_revenue_fact),
            cost_flagged=_cost_is_flagged(flagged, prior_year),
        )
        if prior_revenue is not None
        else None
    )
    years = [fund.fiscal_year] if prior is None else [fund.fiscal_year, prior_year]
    year_totals = [latest] if prior is None else [latest, prior]
    # Ops 41: an absent gross profit says WHY per year — no cost line (CP), or a
    # cost the mapping flags as not a full cost of sales (Suncor).
    absent_reasons = [
        {**ABSENT_REASONS, "gross_profit": NON_COMPARABLE_COST_REASON}
        if _cost_is_flagged(flagged, year)
        else ABSENT_REASONS
        for year in years
    ]

    ebit_fact = latest.get("ebit").fact if "ebit" in latest else None
    ebit_derived = getattr(ebit_fact, "derivation", None) == EBIT_FROM_PBT_PLUS_INTEREST

    def total_cell(totals: dict[str, FundamentalsFigure], key: str, reasons: dict[str, str]) -> BreakdownCell:
        figure = totals.get(key)
        if figure is None:
            return BreakdownCell(value=None, pct_of_revenue=None, reason=reasons[key])
        return BreakdownCell(
            value=figure.value,
            pct_of_revenue=_pct(figure.value, totals["revenue"].value) if totals["revenue"].value > 0 else None,
            figure=figure,
            reason=NON_POSITIVE_REVENUE_SHARE_REASON if totals["revenue"].value <= 0 else None,
        )

    def step_cell(totals: dict[str, FundamentalsFigure], from_key: str, to_key: str) -> BreakdownCell:
        if from_key not in totals or to_key not in totals:
            return BreakdownCell(value=None, pct_of_revenue=None)
        value = _breakdown_difference(totals[to_key].value, totals[from_key].value)
        return BreakdownCell(
            value=value,
            pct_of_revenue=_pct(value, totals["revenue"].value) if totals["revenue"].value > 0 else None,
            reason=NON_POSITIVE_REVENUE_SHARE_REASON if totals["revenue"].value <= 0 else None,
        )

    rows: list[BreakdownRow] = []
    previous: str | None = None
    for key in BREAKDOWN_TOTALS:
        label = EBIT_DERIVED_LABEL if key == "ebit" and ebit_derived else TOTAL_LABELS[key]
        cells = [
            total_cell(totals, key, reasons)
            for totals, reasons in zip(year_totals, absent_reasons, strict=True)
        ]
        if key not in latest:
            rows.append(BreakdownRow(
                kind="absent", key=key, label=label, cells=cells,
                change_reason=NOT_REPORTED_THIS_YEAR if prior is not None and key in prior else None,
            ))
            continue
        if previous is not None:
            span = (previous, key)
            step_label = (STEP_LABELS_EBIT_DERIVED.get(span) if ebit_derived else None) or STEP_LABELS[span]
            rows.append(
                BreakdownRow(
                    kind="step",
                    key=f"{previous}_to_{key}",
                    label=step_label,
                    cells=[step_cell(totals, previous, key) for totals in year_totals],
                    from_key=previous,
                    to_key=key,
                )
            )
        change, change_reason = None, None
        if prior is not None:
            prior_figure = prior.get(key)
            if prior_figure is None:
                change_reason = NOT_REPORTED_LAST_YEAR
            elif prior_figure.value <= 0:
                change_reason = LAST_YEAR_NOT_POSITIVE
            else:
                change = _change(latest[key].value, prior_figure.value)
        rows.append(
            BreakdownRow(
                kind="total",
                key=key,
                label=label,
                cells=cells,
                change=change,
                change_reason=change_reason,
            )
        )
        previous = key

    return Breakdown(years=years, rows=rows, ebit_derived=ebit_derived)

"""Read-API response schemas (Pydantic). Presentation-agnostic; the frontend
renders exactly what these carry (AD-8). Provenance travels with every value (AD-19)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, model_validator


class SignalCoverageOut(BaseModel):
    passed: int
    failed: int
    unavailable: int
    unavailable_signals: list[str]


class ScoreRangeOut(SignalCoverageOut):
    """An incomplete Piotroski year: what is known, and the scores it could be (Ops 37).

    Set only when some signals are known and some are not. `low` assumes every
    unavailable signal fails, `high` that every one passes (piotroski_v2
    `aggregation`). Counted from the stored results, never by the frontend.
    """

    low: int
    high: int


class _ScoreDisplay(BaseModel):
    """A score with its exact value and its one display string (Ops 11).

    The validator holds AC 1's invariant at construction: a value never ships
    without the string every headline prints, and a string never ships without a
    value. It does NOT fill a missing string in, because the only value available
    here is a float, and formatting from a float is the defect Ops 11 removed.

    `score_range` (Ops 37) is the third state: no exact value, but a bounded result.
    It never ships alongside an exact value.
    """

    aggregate_value: float | None
    display_value: str | None = None
    signal_coverage: SignalCoverageOut | None = None
    score_range: ScoreRangeOut | None = None

    @model_validator(mode="after")
    def _display_matches_value(self):
        if (self.aggregate_value is None) != (self.display_value is None):
            raise ValueError(
                "display_value must be set exactly when aggregate_value is: build it with "
                "explanation.score_format.format_score from the stored Decimal"
            )
        if self.score_range is not None and self.aggregate_value is not None:
            raise ValueError("score_range is only for a year with no exact score")
        return self

    @property
    def has_result(self) -> bool:
        """An exact score or a bounded range: either way, something to report.

        The single test for "this year resolved" (verdict selection, history,
        streaks). Checking `aggregate_value` alone would treat an incomplete
        Piotroski year as missing and promote an older complete year instead.
        """
        return self.aggregate_value is not None or self.score_range is not None


class MemberCitation(BaseModel):
    """The filed fact behind a per-brand or per-segment figure (Story 13.7a, AD-19).

    `member` is the member on the figure's OWN axis, read from the fact's verbatim
    dimensions. It is not always the fact's `member_as_filed`: QSR files a brand as a
    segment member beside the trade-names class member, and citing the class member
    would name "trade names" for every QSR brand.
    """

    xbrl_concept: str  # taxonomy-qualified, as filed: "us-gaap:IndefiniteLived..."
    axis: str
    member: str
    dimensions: dict[str, str]  # the fact's whole context, verbatim

    @model_validator(mode="after")
    def _member_is_on_its_axis(self):
        if self.dimensions.get(self.axis) != self.member:
            raise ValueError(f"member {self.member!r} is not the fact's member on {self.axis!r}")
        return self


class Provenance(BaseModel):
    accession_number: str
    canonical_concept: str
    fiscal_year: int
    period_end: str | None
    source_filing_form: str | None = None
    # None = the figure is a filed XBRL tag in that accession. A value names the
    # rule ThesisTrace used to COMPUTE it from other canonical facts (e.g.
    # "assets_minus_equity"). Consumers must not present a derived figure as
    # though a line item in the filing states it (FR-8, AD-19).
    derivation: str | None = None
    # Set only on a figure that came from a dimensioned fact (Story 13.7a). None on
    # every scalar figure, so existing consumers see one extra null key and nothing else.
    member: MemberCitation | None = None


class MemberFigureOut(BaseModel):
    """A per-brand or per-segment value, or why there is none (Story 13.7a).

    A value with no member-level citation is not a fact (AD-19, NFR-4). The validator
    makes that unconstructible, rather than a convention each caller must remember.
    """

    value: float | None
    unit: str | None = None
    reason: str | None = None
    provenance: Provenance | None = None

    @model_validator(mode="after")
    def _a_value_is_cited(self):
        if self.value is not None and (self.provenance is None or self.provenance.member is None):
            raise ValueError("a member figure's value must carry a member-level provenance")
        if self.value is None and self.reason is None:
            raise ValueError("a member figure without a value must say why")
        return self


class BrandYearOut(BaseModel):
    """One brand's stored figures for one fiscal year (Story 13.7b). Either figure may be
    absent: CPB's Late July has an impairment and no carrying value."""

    fiscal_year: int
    period_end: str | None = None
    carrying: MemberFigureOut | None = None
    #: The carrying row's basis as stored: `carrying_value`, or `nonrecurring_fair_value`
    #: (a fair value measured after a write-down, not a year-end carrying value).
    basis: str | None = None
    #: The carrying row's caveats as stored, e.g. `pre_acquisition_comparative`.
    caveats: list[str] = []
    impairment: MemberFigureOut | None = None


class BrandSeriesOut(BaseModel):
    key: str
    #: The mapping spec's own words (MEMBER_LABELS), never derived from the key.
    label: str
    #: From the resolved identity: named_brand | aggregate | residual | disclosure.
    kind: str
    #: The level the filing reports this brand's impairment at: brand | filer_only |
    #: none, or None when no impairment row exists. Stored, never inferred.
    impairment_level: str | None = None
    #: Oldest first.
    years: list[BrandYearOut]


class AcquiredBrandsOut(BaseModel):
    """The Acquired Brands section (Story 13.7b): what a filer says each acquired brand
    is still worth, side by side, or why there is nothing to show (AD-16).

    Never a sum, score or rank across brands (D12). `filer_total` and `residual` are
    the FILER's own figures, kept apart from `brands` so they cannot be drawn as one.
    """

    status: Literal["ok", "insufficient_data"]
    #: Set only when status is insufficient_data, from brand_coverage_v1 (D-ab).
    reason_code: str | None = None
    reason_note: str | None = None
    #: The stored segment kind (13.5c): brand | product_category | geography, or None.
    segment_kind: str | None = None
    latest_fiscal_year: int | None = None
    latest_period_end: str | None = None
    #: named_brand series; when a filer has none, its aggregate (ZTS's "Brands").
    brands: list[BrandSeriesOut] = []
    filer_total: BrandSeriesOut | None = None
    residual: BrandSeriesOut | None = None
    #: The filer's 10%-or-less statement. Never attached to a brand (13.4e).
    disclosure: BrandSeriesOut | None = None

    @model_validator(mode="after")
    def _absence_says_why(self):
        if self.status == "ok" and self.reason_code is not None:
            raise ValueError("an ok section carries no absence reason")
        if self.status == "insufficient_data" and (self.reason_code is None or self.brands):
            raise ValueError("an absent section has a reason and no brands")
        return self


class MarketSource(BaseModel):
    """A non-filing input a component used: the FYE market close, or the FX rate that
    converted it (Ops 17, AD-19). Kept apart from Provenance, which requires an
    accession number; a price has none and must never be dressed as a filing."""

    kind: Literal["market_price", "fx_rate"]
    source: str  # "tiingo" | "bank_of_canada", as stored
    date: str  # ISO date of the close or the rate
    value_display: str  # e.g. "106.20 USD", "1 USD = 1.3532 CAD"


class SignalOut(BaseModel):
    signal_key: str
    status: str  # pass | fail | insufficient_data
    value: float | None
    band_label: str | None
    provenance: list[Provenance]
    market_sources: list[MarketSource] = []
    # A computed component's arithmetic, as display strings built server-side from the
    # stored Decimals and the spec's published weight (Ops 13). All three or none:
    # None for condition models and for a component that could not be computed.
    input_display: str | None = None
    weight_display: str | None = None
    contribution_display: str | None = None

    @model_validator(mode="after")
    def _arithmetic_is_whole(self):
        present = [x is not None for x in (self.input_display, self.weight_display, self.contribution_display)]
        if any(present) and not all(present):
            raise ValueError(
                "input_display, weight_display and contribution_display are set together or not at all"
            )
        return self


class TrajectoryOut(BaseModel):
    """Direction of travel for an already-computed score.

    A ThesisTrace presentation rule (PRD OQ9), NOT part of the academic model —
    `attribution` carries that statement and is displayed wherever a direction
    is. Shown alongside the level, never instead of it, and never blended in.
    """

    direction: str  # improving | stable | deteriorating | insufficient_history
    label: str
    from_fiscal_year: int | None
    to_fiscal_year: int
    from_value: float | None
    to_value: float | None
    attribution: str
    spec_version: str


class LensScoreOut(_ScoreDisplay):
    model: str
    category: str  # quality_health | integrity
    fiscal_year: int
    formula_version: str
    #: aggregate_value / display_value come from _ScoreDisplay. display_value is the
    #: score as every headline AND the explanation sentence print it: format_score() on
    #: the stored Decimal with the spec's own band edges. The ONE display formatter.
    band_label: str | None
    applicability: str
    signals: list[SignalOut]
    # Whether the signals are tests met-or-not ("condition": Piotroski, Sloan) or parts
    # of a formula ("component": Altman, Beneish), from the run's own spec (Ops 12/13).
    # The default is the neutral reading: not knowing must never claim a test was met.
    signal_kind: Literal["condition", "component"] = "component"
    # The spec's published constant term (Beneish's -4.84), else None (Ops 13).
    constant_display: str | None = None
    # Why the caveat applies, when applicability is computed_with_caveat.
    caveat_reason: str | None = None
    # Direction of travel vs the immediately preceding fiscal year (Story 5.5).
    # None only if the rule could not be applied at all.
    trajectory: TrajectoryOut | None = None


class HistoryBandOut(BaseModel):
    label: str
    min: float | None = None
    max: float | None = None
    above: float | None = None
    below: float | None = None


class ModelHistoryYearOut(_ScoreDisplay):
    fiscal_year: int
    band_label: str | None = None
    formula_version: str | None = None
    applicability: str | None = None
    #: None for a scored year; explicit for an unscored run or absent calendar slot.
    missing_reason: str | None = None


class ModelHistoryOut(BaseModel):
    model: str
    category: str
    latest_observed_fiscal_year: int
    latest_scored_fiscal_year: int | None
    scored_count: int
    total_count: int
    #: Factual server-authored description; never an LLM interpretation.
    reading: str
    #: All calendar slots, newest first, including years with no stored run.
    years: list[ModelHistoryYearOut]
    #: Only shared when every run's own spec has the same published bands.
    bands: list[HistoryBandOut] = []
    bands_citation: str | None = None
    bands_unavailable_reason: str | None = None


class NearTermDebtShareOut(BaseModel):
    """Share of long-term debt falling due within twelve months (Story 5.6).

    A ThesisTrace presentation rule, not a model — it sits alongside the scores and
    is never blended into one, which is why it is its own field rather than another
    entry in `scores`.
    """

    fiscal_year: int
    #: None exactly when insufficient_data. A genuinely filed zero is 0.0, not None
    #: (Cameco reports exactly zero in four fiscal years).
    share: float | None
    band_label: str
    tone: str | None
    near_term_debt: float | None
    total_debt: float | None
    insufficient_data: bool
    #: Travels with the figure so the UI cannot render the bands without saying
    #: whose judgment they are, and states the short-term-borrowings exclusion.
    attribution: str
    spec_version: str


class MaturityBucketOut(BaseModel):
    canonical_concept: str
    label: str
    value: float
    #: Provenance (AD-19).
    accession_number: str
    fiscal_year: int


class MaturityProfileOut(BaseModel):
    """A filer's own published year-by-year repayment schedule (Story 5.7).

    Deliberately carries NO total and no share-of-total. These buckets are
    undiscounted contractual principal and do not reconcile to `total_debt`,
    which is a carrying amount — QSR FY2023's complete ladder sums to 13,043M
    against a filed 12,921M. Offering a total here would invite the stacked-bar
    rendering that asserts a reconciliation which does not hold.
    """

    fiscal_year: int
    buckets: list[MaturityBucketOut]
    #: True when no "after year 5" figure was published, so this is part of the debt.
    truncated: bool
    truncation_message: str | None
    #: The filer's own currency — CP reports in CAD and these are absolute amounts.
    unit: str
    attribution: str
    spec_version: str


class DataQualityOut(BaseModel):
    issue_type: str
    status: str
    raised_by: str
    accession_number: str | None
    detail: dict | None


class VerdictItem(_ScoreDisplay):
    """One model's own published, cited classification — never blended (AD-12)."""

    model: str
    category: str
    fiscal_year: int
    #: display_value is copied from the lens score it summarises (Ops 11).
    band_label: str | None
    applicability: str
    # Which of the model's own sub-signals are insufficient_data for this
    # fiscal year — populated only when aggregate_value is None so the UI can
    # explain WHY a score didn't compute (e.g. "missing gmi, sgai") rather than
    # showing a bare dash with no reason (AD-16 tri-state, surfaced not hidden).
    missing_signals: list[str] = []
    # Why the caveat applies, when applicability is computed_with_caveat.
    caveat_reason: str | None = None


class ReverseDcfOperandOut(BaseModel):
    """One input to the reverse DCF, with enough to recompute and to cite it.

    Closes risk-assessment finding 3.5 for this feature: a reader can reconstruct
    enterprise value and free cash flow from the response rather than taking the
    engine's word for them.
    """

    name: str
    value: float
    #: Provenance (AD-19). Absent for a value ThesisTrace COMPUTED rather than read —
    #: market capitalisation is shares x price, and free cash flow is a subtraction,
    #: so neither has a single filed line to point at. `derived_from` says which
    #: canonical concepts it came from instead, so a computed number never wears a
    #: filed-line citation.
    accession_number: str | None = None
    derived_from: list[str] = []
    derivation: str | None = None
    operation: str | None = None
    #: Unit of the value (for example ``USD`` or ``CAD``). This matters for the
    #: external market price, which is converted before it is multiplied by shares.
    unit: str | None = None
    #: Non-filing source for external inputs such as the persisted market price.
    source: str | None = None
    #: Period/date metadata for filing facts and market/FX observations.
    period_end: str | None = None
    observed_on: str | None = None
    conversion_rate: float | None = None
    conversion_rate_date: str | None = None
    conversion_rate_source: str | None = None


class SensitivityCellOut(BaseModel):
    """One (discount rate, terminal growth) pair.

    A cell that did not resolve is KEPT with its reason rather than omitted — a grid
    with holes silently implies its own coverage is complete.
    """

    discount_rate: float
    terminal_growth: float
    implied_growth: float | None
    reason: str | None = None


class ReverseDcfOut(BaseModel):
    """What growth the fiscal-year-end price implies (Epic 6).

    Deliberately carries NO fair value, target price or upside, and the grid carries
    no midpoint. Running the model backwards exists precisely to avoid producing a
    valuation, and a central estimate would become the headline and undo the band.
    """

    fiscal_year: int
    #: None exactly when insufficient_data.
    implied_growth: float | None
    insufficient_data: bool
    #: Why there is no figure. Always present when insufficient_data (AD-16).
    reason: str | None
    #: The band across the declared assumption grid. THE RANGE IS THE ANSWER —
    #: every real band is ~30 percentage points wide and two cross zero, so the
    #: point figure alone would overstate what is known.
    range_low: float | None
    range_high: float | None
    sensitivity: list[SensitivityCellOut] = []
    resolved_cells: int
    total_cells: int
    #: The assumptions that produced it. Without these the number means nothing.
    discount_rate: float
    terminal_growth: float
    horizon_years: int
    operands: list[ReverseDcfOperandOut] = []
    #: The filer's OWN achieved revenue growth, over the window stated below. The
    #: comparison is the entire point: is the price asking for something this
    #: business has ever done?
    historical_revenue_cagr: float | None
    historical_from_fiscal_year: int | None
    historical_to_fiscal_year: int | None
    #: The price card's comparison figures (Ops 9, reverse_dcf_v2). Each multiple is
    #: (1+rate)^5, computed and STORED on the write path; this schema only carries
    #: them. NULL exactly when the rate it is the multiple of is NULL.
    implied_multiple: float | None = None
    range_low_multiple: float | None = None
    range_high_multiple: float | None = None
    historical_multiple: float | None = None
    #: Revenue growth over FY-5 to FY. The from-year is later when FY-5 is not filed,
    #: and the card names the real span rather than calling it five years.
    recent_revenue_cagr: float | None = None
    recent_multiple: float | None = None
    recent_from_fiscal_year: int | None = None
    recent_to_fiscal_year: int | None = None
    #: Annotations that never alter the figure (capital intensity, interest
    #: classification). Text comes from the spec, not inferred downstream.
    caveats: list[str] = []
    attribution: str
    spec_version: str


class RewardRiskItemOut(BaseModel):
    """One headline positive or negative (Story 10.3, D12) — a SELECTION of an
    already-computed band or open data-quality issue, never a new figure.
    `attribution` travels with every item so a reader can never see one
    without also seeing whose selection it is."""

    kind: Literal["reward", "risk"]
    text: str
    section: str  # report-section anchor id, e.g. "financial-health"
    model: str | None = None
    fiscal_year: int | None = None
    accession_number: str | None = None
    attribution: str
    spec_version: str


class FundamentalsFigureOut(BaseModel):
    """One headline figure or waterfall bar (Story 10.4, D12). Canonical facts
    only — no ThesisTrace judgment, so there is no `attribution` field here
    unlike the presentation-rule outputs above.

    Exactly one of (`value` is None) or (`provenance` present) holds for a
    present figure; an absent one carries `reason` instead — the AD-16
    convention applied to this module's own structural gaps (a filer whose
    taxonomy has no cost-of-revenue or gross-profit line at all).
    """

    value: float | None
    provenance: Provenance | None = None
    reason: str | None = None
    #: Market value only — a price observation has no accession to cite, so it
    #: carries its own date/source instead of `provenance` (same fields
    #: `ReverseDcfOperandOut` uses for the identical persisted-price lookup).
    as_of: str | None = None
    source: str | None = None


class WaterfallBarOut(BaseModel):
    stage: Literal["revenue", "cost_of_revenue", "gross_profit", "other", "earnings"]
    #: "total" bars are drawn from zero (revenue, gross profit, earnings);
    #: "decrease" bars float between the previous and next total bar.
    bar_type: Literal["total", "decrease"]
    figure: FundamentalsFigureOut


class PerDollarPartOut(BaseModel):
    """One part of "out of every $1 of revenue" (Ops 19, #204)."""

    stage: Literal["cost_of_revenue", "other", "earnings"]
    #: Cents of each revenue dollar, exactly one decimal place ("38.4", "-10.0").
    #: A string, so the page prints and sizes the bar from the very value
    #: ThesisTrace computed (D-19-1) with no float round-trip.
    cents: str
    #: The same figure (value + provenance) as this stage's waterfall bar.
    figure: FundamentalsFigureOut


class PerDollarOut(BaseModel):
    parts: list[PerDollarPartOut]
    #: False when a part is zero or negative: the page then shows no bar.
    bar: bool
    bar_reason: str | None = None


class FundamentalsOut(BaseModel):
    """Fundamentals summary and earnings waterfall (Story 10.4, D12). The
    latest fiscal year that resolves both revenue and net income — not
    necessarily the same year as `reverse_dcf`, which additionally requires
    cash-flow and debt operands.
    """

    fiscal_year: int
    revenue: FundamentalsFigureOut
    earnings: FundamentalsFigureOut
    #: None when no market price is available for this fiscal year end —
    #: "market value where price data exists" (Story 10.4 AC), never a
    #: required figure for the block to render.
    market_value: FundamentalsFigureOut
    #: No longer rendered (Ops 19); kept for the citation map's derived keys and
    #: for #205 to retire (D-19-4).
    waterfall: list[WaterfallBarOut]
    #: None when revenue is not above zero, or the parts don't add up to it
    #: (D-19-5): the page then shows no per-dollar view rather than a forced one.
    per_dollar: PerDollarOut | None = None
    #: "See the full breakdown" (Ops 20, #205). None when revenue is not above zero.
    breakdown: BreakdownOut | None = None


BreakdownTotalKey = Literal["revenue", "gross_profit", "ebit", "profit_before_tax", "earnings"]


class BreakdownCellOut(BaseModel):
    """One year of one breakdown row (Ops 20).

    A total cell carries `figure` (the same serialization Ops 19 uses, so its
    chip cites exactly that fact); an absent total carries `reason`; a step
    whose endpoint is missing that year carries neither, and the page prints "—".
    A present value with an undefined revenue share keeps its amount and figure;
    `reason` then explains the missing percentage instead.
    """

    #: Signed for a step: next total − previous total (D-20-2).
    value: float | None = None
    #: Share of that year's revenue, one decimal place, rounded half-up
    #: ("100.0", "-38.4"). A string: the page prints it, never re-rounds it.
    pct_of_revenue: str | None = None
    figure: FundamentalsFigureOut | None = None
    reason: str | None = None


class BreakdownRowOut(BaseModel):
    kind: Literal["total", "step", "absent"]
    key: str
    label: str
    #: One per entry in `BreakdownOut.years`, in that order.
    cells: list[BreakdownCellOut]
    #: Steps only: the two totals this row is the difference between.
    from_key: BreakdownTotalKey | None = None
    to_key: BreakdownTotalKey | None = None
    #: Totals only (D-20-4): this year ÷ last year − 1, in percent, one decimal
    #: place ("1.9", "-32.3"); None with `change_reason` when not computable.
    change: str | None = None
    change_reason: str | None = None


class BreakdownOut(BaseModel):
    #: [latest] or [latest, prior]; latest is `FundamentalsOut.fiscal_year`.
    years: list[int]
    rows: list[BreakdownRowOut]
    #: True when the latest operating profit is rebuilt as profit before tax
    #: plus interest expense (`ebit_pbt_plus_interest`, D-20-3).
    ebit_derived: bool


FundamentalsOut.model_rebuild()


class DataSourceOut(BaseModel):
    """One external data source actually used for this filer (Story 10.6).

    A source this filer does not use (e.g. Bank of Canada FX for a USD
    reporter) is simply absent from the list — never listed generically with
    a "not used" caveat (the AC's own wording).
    """

    name: str
    detail: str | None = None


class FormulaVersionOut(BaseModel):
    model: str
    version: str


class ReportFooterOut(BaseModel):
    """Provenance and freshness footer (Story 10.6). Every field is read from
    stored data — nothing here is hardcoded (AD-1: no live fetch on a read)."""

    sources: list[DataSourceOut]
    latest_accession_number: str | None
    latest_filing_date: str | None
    latest_filing_form: str | None
    #: The most recent `computed_at` across this issuer's own non-superseded
    #: score runs — a real per-issuer pipeline timestamp, not a global one.
    last_pipeline_run: str | None
    mapping_version: str
    formula_versions: list[FormulaVersionOut]


class CompanyOverviewOut(BaseModel):
    cik: str
    ticker: str
    #: EDGAR's conformed registry name as stored ("CANADIAN PACIFIC KANSAS CITY  LTD/CN").
    name: str
    #: The name as a reader says it, from the universe ("Canadian Pacific Kansas City
    #: Limited"); falls back to `name` for an issuer outside it. Used inside prose,
    #: where a registry name reads as shouting (Ops 9's price sentence).
    display_name: str | None = None
    lenses_live: list[str]
    lenses_pending: list[str]
    verdict: list[VerdictItem]
    scores: list[LensScoreOut]
    #: Additive trend presentation over the same loaded scores. Old clients keep scores.
    model_histories: list[ModelHistoryOut] = []
    #: Newest fiscal year first. Empty when the filer resolves no year at all.
    near_term_debt_share: list[NearTermDebtShareOut] = []
    #: Newest fiscal year first. EMPTY for most of the universe by structure —
    #: the frontend must render nothing at all rather than a "missing" state
    #: (Story 5.7, a deliberate scoped exception to the AD-16 display convention).
    debt_maturity_profile: list[MaturityProfileOut] = []
    #: Latest resolvable fiscal year only — the grid is 35 solves, so a per-year
    #: series would be a different cost class. None when the filer resolves no year.
    reverse_dcf: ReverseDcfOut | None = None
    #: Story 13.7b. Always set by get_company_overview, absence included; the default
    #: exists only so other constructors of this model keep working (additive).
    acquired_brands: AcquiredBrandsOut | None = None
    data_quality: list[DataQualityOut]
    #: Story 10.3. Empty when nothing qualifies — an honest empty state, never
    #: padded bullets.
    rewards_risks: list[RewardRiskItemOut] = []
    #: Story 10.4. None when no fiscal year resolves both revenue and net income.
    fundamentals: FundamentalsOut | None = None
    #: Story 10.6. Always present for a covered issuer — EDGAR company facts
    #: are the one source every filer in the universe uses.
    footer: ReportFooterOut


class CompanyCardOut(BaseModel):
    cik: str
    ticker: str
    name: str
    last_updated: str | None


# --- Change detection (FR-22, Story 5.3) ---------------------------------


class ChangeProvenance(BaseModel):
    """Provenance for one ENDPOINT of a change.

    Separate from `Provenance` above because a change endpoint's accession can
    legitimately be absent — a value that did not exist at the prior endpoint
    has nothing to cite — whereas `Provenance` requires one.
    """

    accession_number: str | None
    canonical_concept: str | None = None
    fiscal_year: int | None = None
    period_end: str | None = None
    source_filing_form: str | None = None
    derivation: str | None = None


class SignalChangeOut(BaseModel):
    kind: str
    signal_key: str
    prior_status: str | None
    current_status: str | None
    prior_value: float | None
    current_value: float | None
    prior_band_label: str | None = None
    current_band_label: str | None = None


class FactChangeOut(BaseModel):
    kind: str
    signal_key: str
    canonical_concept: str
    prior_value: float | None
    current_value: float | None
    prior_provenance: ChangeProvenance | None
    current_provenance: ChangeProvenance | None


class DataQualityChangeOut(BaseModel):
    kind: str
    issue_type: str
    status: str
    raised_by: str
    accession_number: str | None
    detail: dict | None


class RunChangeOut(BaseModel):
    model: str
    fiscal_year: int
    #: Every kind of movement in this run. A band crossing and a within-band
    #: value move are distinct entries, never collapsed (FR-22).
    kinds: list[str]
    prior_accession_number: str | None
    current_accession_number: str
    prior_aggregate: float | None
    current_aggregate: float | None
    #: Each side's score as headlines print it (Ops 11), from its own stored Decimal
    #: and its own spec version's bands. The exact values above stay for inspection.
    prior_display: str | None = None
    current_display: str | None = None
    #: An incomplete Piotroski side's range (Ops 37), set only when that side has no
    #: exact score: so a change prints "6 -> 6-7", never "6 -> nothing".
    prior_coverage: SignalCoverageOut | None = None
    current_coverage: SignalCoverageOut | None = None
    prior_range: ScoreRangeOut | None = None
    current_range: ScoreRangeOut | None = None
    prior_band_label: str | None
    current_band_label: str | None
    prior_applicability: str | None
    current_applicability: str | None
    signal_changes: list[SignalChangeOut] = []
    fact_changes: list[FactChangeOut] = []
    #: Set when the two endpoints span a formula/mapping version change, meaning
    #: a moved number may be OUR doing rather than the company's.
    version_caveat: str | None = None


class CompanyChangesOut(BaseModel):
    cik: str
    ticker: str
    name: str
    since: str
    #: "explicit" when the caller passed `since`; "latest_filing" when defaulted
    #: to the instant before the most recent filing landed.
    since_basis: str
    since_accession: str | None = None
    #: Three-way and deliberately not a boolean. "no_prior_state" (nothing to
    #: compare against) must never render like "no_change" (compared, nothing
    #: moved), and neither may look like a failed load (FR-22).
    comparison_state: str  # changes | no_change | no_prior_state
    run_changes: list[RunChangeOut] = []
    data_quality_changes: list[DataQualityChangeOut] = []


# --- Citation card (Ops 18b, #207) -------------------------------------------


class CitationFactOut(BaseModel):
    """One CURRENT canonical fact, as a citation card shows it.

    The card looks a chip up by (canonical_concept, fiscal_year) and uses the entry
    only when `accession_number` also matches the chip's. `restated` is true when any
    stored row for this (accession, concept, year), in any mapping version, superseded
    or not, carried a different value or filed tag: the card then shows the filing but
    not the value, so it can never print today's figure beside an older citation
    (D-18b-2). Every unknown is None, never "".
    """

    canonical_concept: str
    fiscal_year: int
    accession_number: str
    #: Exact stored decimal; JSON numbers lose digits before the card can format it.
    value: str
    unit: str | None
    derivation: str | None
    #: `taxonomy:concept` of the selected raw fact; None for a derived fact.
    source_tag: str | None
    restated: bool


class CitationFilingOut(BaseModel):
    """A cited filing, stated once per map rather than once per fact. Its fiscal year
    can differ from a figure's: a comparative column of a later report (KO FY2016
    revenue is cited to the FY2018 10-K)."""

    form_type: str
    filing_date: str
    fiscal_year: int
    fiscal_year_end: str
    primary_document: str | None
    is_inline_xbrl: bool | None


class CitationRuleOut(BaseModel):
    operation: Literal["add", "subtract"]
    operands: list[str]


class CitationMapOut(BaseModel):
    ticker: str
    cik: str
    mapping_version: str
    facts: list[CitationFactOut]
    #: accession -> filing, for every accession a fact cites.
    filings: dict[str, CitationFilingOut]
    #: rule name -> how it combines its operand concepts, for every rule a page can
    #: show: the derivations spec and fundamentals_v1.
    rules: dict[str, CitationRuleOut]

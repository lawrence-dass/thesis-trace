"""SQLAlchemy models — the materialized state the pipeline writes and the read API queries.

Conventions (ARCHITECTURE-SPINE.md):
- Every financial figure is NUMERIC/DECIMAL, never float (AD-15).
- Internal PKs are UUID, except `issuers` (CIK string) and `filings` (accession_number
  string) — natural external keys.
- DATE for fiscal/filing dates; TIMESTAMPTZ for computed_at/fetched_at.
- `raw_facts` is append-only, keyed by (accession_number, content_hash) (AD-2).
- `score_results` follows the canonical shape (AD-18); statuses are tri-state (AD-16);
  applicability tracks sector scope (AD-20).
- `data_quality_issues` has one row shape + closed status enum (AD-17).

Scope (Story 1.2): only the tables the Piotroski + Sloan (EDGAR-only) slice needs.
`market_prices` is intentionally NOT here — it lands in Story 2.1 (Altman/Tiingo).
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Model(str, enum.Enum):
    piotroski = "piotroski"
    altman = "altman"
    beneish = "beneish"
    sloan = "sloan"


class SignalStatus(str, enum.Enum):
    """Tri-state per AD-16 — a missing input is insufficient_data, never a defaulted 0."""

    pass_ = "pass"
    fail = "fail"
    insufficient_data = "insufficient_data"


class Applicability(str, enum.Enum):
    """Sector-scope applicability per AD-20/D6."""

    computed = "computed"
    excluded_out_of_scope = "excluded_out_of_scope"
    computed_with_caveat = "computed_with_caveat"


class IssueStatus(str, enum.Enum):
    """Closed status enum per AD-17."""

    needs_review = "needs_review"
    resolved = "resolved"
    dismissed = "dismissed"


# --- Natural-key entities ---------------------------------------------------


class Issuer(Base):
    __tablename__ = "issuers"

    cik: Mapped[str] = mapped_column(String(10), primary_key=True)  # zero-padded CIK
    ticker: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(255))
    sector: Mapped[str | None] = mapped_column(String(128))
    is_financial_sector: Mapped[bool] = mapped_column(default=False)  # excludes Altman/Beneish (D6)
    is_capital_intensive: Mapped[bool] = mapped_column(default=False)  # Altman caveat (D6)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    filings: Mapped[list["Filing"]] = relationship(back_populates="issuer")


class Filing(Base):
    __tablename__ = "filings"

    accession_number: Mapped[str] = mapped_column(String(25), primary_key=True)
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    form_type: Mapped[str] = mapped_column(String(12))  # 10-K, 10-K/A, 10-Q
    filing_date: Mapped[date] = mapped_column(Date)
    fiscal_year: Mapped[int] = mapped_column()
    fiscal_year_end: Mapped[date] = mapped_column(Date)
    # EDGAR submissions' primaryDocument / isInlineXBRL (Ops 18a). None = not yet known.
    primary_document: Mapped[str | None] = mapped_column(String(256))
    is_inline_xbrl: Mapped[bool | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    issuer: Mapped["Issuer"] = relationship(back_populates="filings")


# --- Append-only raw store (AD-2) -------------------------------------------


class RawFact(Base):
    __tablename__ = "raw_facts"
    __table_args__ = (
        UniqueConstraint("accession_number", "content_hash", name="uq_raw_facts_accession_hash"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    accession_number: Mapped[str] = mapped_column(ForeignKey("filings.accession_number"), index=True)
    taxonomy: Mapped[str] = mapped_column(String(32))  # us-gaap, dei
    # 256, not 128: real XBRL custom-extension concept names exceed 128 chars
    # (e.g. a 140-char CP stock-compensation tag, confirmed live 2026-07-21).
    concept: Mapped[str] = mapped_column(String(256), index=True)
    unit: Mapped[str | None] = mapped_column(String(32))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    value: Mapped[float | None] = mapped_column(Numeric(28, 6))  # NUMERIC, never float (AD-15)
    decimals: Mapped[int | None] = mapped_column()
    dimensions: Mapped[dict | None] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(32))  # company_facts | inline_xbrl
    content_hash: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Versioned canonicalization (AD-2, AD-3) --------------------------------


class ConceptMapping(Base):
    __tablename__ = "concept_mappings"
    __table_args__ = (
        # The axis is part of the key (Ops 38): one tag can source one concept both
        # plain and on the statement-of-equity axis. NULLS NOT DISTINCT keeps two
        # plain rows for one tag a violation.
        UniqueConstraint(
            "mapping_version", "canonical_concept", "source_taxonomy", "source_concept", "axis",
            name="uq_concept_mappings_version_key",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    mapping_version: Mapped[str] = mapped_column(String(32), index=True)
    canonical_concept: Mapped[str] = mapped_column(String(128), index=True)
    source_taxonomy: Mapped[str] = mapped_column(String(32))
    source_concept: Mapped[str] = mapped_column(String(128))
    # NULL = an undimensioned rule, which is every rule before Story 13.3.
    # Non-NULL names the XBRL axis a fact must carry for this rule to apply, so
    # the projection can show that one source concept resolves two different
    # canonical concepts under two different members. The MEMBER aliases
    # themselves are not projected here: they are per-filer and per-era, and the
    # versioned spec file is what reproduces them (AD-2), the same way the
    # fallback ORDER is reproduced by list position rather than stored twice.
    axis: Mapped[str | None] = mapped_column(String(256))
    priority: Mapped[int] = mapped_column(default=0)  # lower wins in selection (AD-3)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CanonicalFact(Base):
    __tablename__ = "canonical_facts"
    __table_args__ = (
        # PARTIAL unique index: one CURRENT fact per key. A superseded row keeps
        # its key so prior score_inputs still resolve to the exact value they
        # were computed from (AD-2 append-only, AD-19 provenance), while the
        # restated value takes the key over. Mirrors score_runs (AD-6).
        Index(
            "uq_canonical_facts_key",
            "issuer_cik", "canonical_concept", "fiscal_year", "mapping_version",
            unique=True,
            postgresql_where=text("NOT superseded"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    accession_number: Mapped[str] = mapped_column(ForeignKey("filings.accession_number"))
    canonical_concept: Mapped[str] = mapped_column(String(128), index=True)
    fiscal_year: Mapped[int] = mapped_column(index=True)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    unit: Mapped[str | None] = mapped_column(String(32))
    mapping_version: Mapped[str] = mapped_column(String(32))
    # NULL = read directly from a filed XBRL tag. Non-NULL = computed by
    # ThesisTrace from other canonical facts, naming the rule that produced it
    # (e.g. "assets_minus_equity"). A derived value is a WEAKER evidential class
    # than a filed one: its accession_number is a faithful provenance root (the
    # same balance-sheet date) but no single line item in that filing states it.
    # Surfaced through the read API so a citation can never imply "this figure
    # appears in this filing" when it does not (FR-8, AD-19).
    derivation: Mapped[str | None] = mapped_column(String(64))
    selected_from_raw_fact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("raw_facts.id")
    )
    # An amendment (10-K/A, 40-F/A) that restates a value supersedes the row
    # rather than mutating it — the score_runs pattern (AD-6) applied one layer
    # down, so "an amendment triggers a new score_run referencing the NEW
    # canonical_facts" is satisfiable. Readers of current facts filter
    # `superseded IS FALSE`; readers joining by id (score_inputs, the diff
    # engine) deliberately do not, because a prior run's inputs ARE the old row.
    superseded: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("canonical_facts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CanonicalMemberFact(Base):
    """A canonical fact scoped to ONE XBRL member — a single acquired brand.

    Story 13.3. `canonical_facts` cannot hold these: its key is
    (issuer, concept, fiscal_year, mapping_version) with no member, and CPB
    impaired three brands in FY2025 alone, so all three would collide on one key
    and two would be lost. AD-3 rule 0 keeps dimensioned facts out of that table
    on purpose; this is where they land instead.

    TWO member columns, because the filer renames its own members between
    filings (story_13_3_brand_member_live_verification: Kettle is
    cpb:TradeNamesKettleMember in FY2022, cpb:TrademarkssKettleMember — the
    filer's own typo — in FY2023, and cpb:TrademarksKettleBrandMember from
    FY2024):
      * `member_key` is the spec's stable identity for the brand ("kettle").
        It is part of the unique key, so a rename does not split one context's
        brand series into different identities.
      * `member_as_filed` is the qualified name the fact actually carried, kept
        verbatim. AD-19 provenance has to reach the member: a citation must be
        able to say which tag in which filing produced this figure, and after a
        rename the stable key alone can no longer answer that.
    """

    __tablename__ = "canonical_member_facts"
    __table_args__ = (
        # Same shape as uq_canonical_facts_key, with the normalized full context
        # added to the member identity. Multiple contexts can describe the same
        # mapped member in one year; any number of superseded rows remain legal.
        Index(
            "uq_canonical_member_facts_key",
            "issuer_cik", "canonical_concept", "member_key", "fiscal_year", "mapping_version",
            "context_key",
            unique=True,
            postgresql_where=text("NOT superseded"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    accession_number: Mapped[str] = mapped_column(ForeignKey("filings.accession_number"))
    canonical_concept: Mapped[str] = mapped_column(String(128), index=True)
    member_key: Mapped[str] = mapped_column(String(64), index=True)
    # 256 to match raw_facts.concept: real custom member names are long
    # (cpb:TradeNamesCarryingValueWithTenPercentOrLessExcessFairValueCoverageMember
    # is 76 characters before its prefix).
    member_as_filed: Mapped[str] = mapped_column(String(256))
    axis_as_filed: Mapped[str] = mapped_column(String(256))
    # A context may carry more than the mapped member axis. Those qualifiers
    # are part of the raw fact identity (AD-3) and must remain in provenance.
    dimensions: Mapped[dict] = mapped_column(JSONB)
    # Same context as `dimensions`, but with the mapped axis's filer-specific
    # alias replaced by the stable `member_key`. This keeps an in-year rename
    # from creating two current rows while preserving the verbatim dimensions
    # above for citation and audit.
    context_key: Mapped[dict] = mapped_column(JSONB)
    fiscal_year: Mapped[int] = mapped_column(index=True)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    unit: Mapped[str | None] = mapped_column(String(32))
    mapping_version: Mapped[str] = mapped_column(String(32))
    selected_from_raw_fact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_facts.id"))
    superseded: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_member_facts.id")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Append-only scoring (AD-5, AD-6, AD-16, AD-18) -------------------------


class ScoreRun(Base):
    __tablename__ = "score_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    model: Mapped[Model] = mapped_column(Enum(Model, native_enum=False, length=16))
    fiscal_year: Mapped[int] = mapped_column(index=True)
    formula_version: Mapped[str] = mapped_column(String(32))  # references the spec by string (AD-5)
    accession_number: Mapped[str] = mapped_column(ForeignKey("filings.accession_number"))
    aggregate_value: Mapped[float | None] = mapped_column(Numeric(28, 6))
    applicability: Mapped[Applicability] = mapped_column(
        Enum(Applicability, native_enum=False, length=24), default=Applicability.computed
    )
    # Why a caveat applies, when applicability is computed_with_caveat. Stored
    # rather than inferred so the explanation layer never attaches one model's
    # reasoning to another (Altman's caveat is capital intensity; Beneish's is an
    # out-of-calibration input). NULL for computed / excluded runs.
    caveat_reason: Mapped[str | None] = mapped_column(String(512))
    superseded: Mapped[bool] = mapped_column(default=False)  # amendment supersedes, never mutates (AD-6)
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("score_runs.id"))
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    results: Mapped[list["ScoreResult"]] = relationship(back_populates="run")
    inputs: Mapped[list["ScoreInput"]] = relationship(back_populates="run")


class MarketPrice(Base):
    """Persisted period-end close prices (AD-14). Altman joins through this table;
    it never calls Tiingo live during a read. Tiingo is the only market-data
    provider in Phase 1 (D7 exception)."""

    __tablename__ = "market_prices"
    __table_args__ = (
        UniqueConstraint("issuer_cik", "price_date", "source", name="uq_market_prices_key"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    price_date: Mapped[date] = mapped_column(Date)
    close_price: Mapped[float] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    source: Mapped[str] = mapped_column(String(16), default="tiingo")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FxRate(Base):
    """Persisted historical FX rates (AD-11 currency fix, 2026-07-23). Confirmed
    live: some Phase-1 filers (CP) report all financial-statement figures in a
    non-USD currency (CAD), while Tiingo's price is always USD — Altman's X4
    (market value of equity / total liabilities) would otherwise silently divide
    mismatched currencies. Source is the Bank of Canada Valet API (free, no key,
    the authoritative central-bank rate for this exact pair) — never a live call
    during a read (AD-1), same discipline as market_prices."""

    __tablename__ = "fx_rates"
    __table_args__ = (
        UniqueConstraint("currency_pair", "rate_date", "source", name="uq_fx_rates_key"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    currency_pair: Mapped[str] = mapped_column(String(8), index=True)  # e.g. "USDCAD"
    rate_date: Mapped[date] = mapped_column(Date)
    rate: Mapped[float] = mapped_column(Numeric(18, 8))  # NUMERIC (AD-15)
    source: Mapped[str] = mapped_column(String(32), default="bank_of_canada")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScoreInput(Base):
    __tablename__ = "score_inputs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    score_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("score_runs.id"), index=True)
    signal_key: Mapped[str] = mapped_column(String(64))
    canonical_fact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("canonical_facts.id"))
    market_price_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_prices.id"))  # Altman (AD-14)
    fx_rate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fx_rates.id"))  # Altman currency fix (AD-11, AD-19)

    run: Mapped["ScoreRun"] = relationship(back_populates="inputs")


class ScoreResult(Base):
    """Canonical result shape per AD-18: one row per model per signal/component."""

    __tablename__ = "score_results"
    __table_args__ = (
        UniqueConstraint("score_run_id", "signal_key", name="uq_score_results_run_signal"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    score_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("score_runs.id"), index=True)
    model: Mapped[Model] = mapped_column(Enum(Model, native_enum=False, length=16))
    signal_key: Mapped[str] = mapped_column(String(64))
    value: Mapped[float | None] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    # A component model's arithmetic (Ops 13), so a page can show input x weight =
    # contribution without dividing or multiplying on read. NULL for condition models
    # and for any component that could not be computed. `value` keeps its own meaning.
    #   input_value:  Altman's ratio (e.g. WC / TA); Beneish's index (e.g. DSRI)
    #   contribution: what the component adds to the score (weight x input)
    input_value: Mapped[Decimal | None] = mapped_column(Numeric(28, 6))
    contribution: Mapped[Decimal | None] = mapped_column(Numeric(28, 6))
    status: Mapped[SignalStatus] = mapped_column(Enum(SignalStatus, native_enum=False, length=24))
    band_label: Mapped[str | None] = mapped_column(String(48))  # computed backend (AD-8/AD-12)
    threshold_ref: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped["ScoreRun"] = relationship(back_populates="results")


# --- Materialized reverse DCF (AD-1) ----------------------------------------


class ReverseDcfRun(Base):
    """One filer's latest resolvable reverse DCF, computed on the WRITE path (AD-1).

    Exists because the read path used to call `reverse_dcf_for_issuer` directly, so
    every page load re-solved the DCF and all 35 sensitivity cells. AD-1 is a
    structural CQRS rule — "all computation runs in the scheduled batch pipeline; the
    read path only queries materialized Postgres and never computes a score" — so the
    fix is to move the work, not to make it reproducible.

    ONE ROW PER ISSUER, not per year. `reverse_dcf_for_issuer` chooses the latest
    fully reproducible fiscal year itself; the pipeline stores whichever year it
    chose. `fiscal_year` is in the key so a re-run that picks a DIFFERENT year cannot
    collide with the old row, and the writer deletes any other year for the same
    (issuer, spec_version) so "the stored row is the chosen year" stays an invariant.

    Rates are NUMERIC(18, 10): the solver's tolerance is 1e-7, so the money-shaped
    NUMERIC(28, 6) used elsewhere would round the answer coarser than the bisection
    that produced it.
    """

    __tablename__ = "reverse_dcf_runs"
    __table_args__ = (
        UniqueConstraint(
            "issuer_cik", "fiscal_year", "spec_version", name="uq_reverse_dcf_runs_key"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    fiscal_year: Mapped[int] = mapped_column(index=True)
    spec_version: Mapped[str] = mapped_column(String(32))

    implied_growth: Mapped[float | None] = mapped_column(Numeric(18, 10))
    insufficient_data: Mapped[bool] = mapped_column(default=False)
    # Long because the overview concatenates the solver's reason with the market
    # resolution's reason when both apply (AD-16: absence explains itself).
    reason: Mapped[str | None] = mapped_column(String(512))

    # Operands, so the stored result stays independently recomputable (finding 3.5).
    enterprise_value: Mapped[float | None] = mapped_column(Numeric(28, 6))
    free_cash_flow: Mapped[float | None] = mapped_column(Numeric(28, 6))
    market_cap: Mapped[float | None] = mapped_column(Numeric(28, 6))
    total_debt: Mapped[float | None] = mapped_column(Numeric(28, 6))
    cash_and_equivalents: Mapped[float | None] = mapped_column(Numeric(28, 6))

    # The assumptions that produced it. Without these the number means nothing.
    discount_rate: Mapped[float] = mapped_column(Numeric(18, 10))
    terminal_growth: Mapped[float] = mapped_column(Numeric(18, 10))
    horizon_years: Mapped[int] = mapped_column()
    #: Caveat IDs. Stored as data rather than inferred downstream from a shared enum
    #: — the recurring bug class where one model's display logic reaches another.
    caveats: Mapped[list | None] = mapped_column(JSONB)
    attribution: Mapped[str] = mapped_column(String(1024))

    # The exact persisted market/FX rows market capitalisation was derived from.
    market_price_date: Mapped[date | None] = mapped_column(Date)
    market_price_source: Mapped[str | None] = mapped_column(String(32))
    fx_rate: Mapped[float | None] = mapped_column(Numeric(18, 8))
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    fx_rate_source: Mapped[str | None] = mapped_column(String(32))

    # Sensitivity band. `has_grid` distinguishes "no grid at all" (operands missing,
    # `grid_for` returned None) from "a grid where no cell resolved" — collapsing
    # those would let an unsolvable filer look like an unattempted one.
    has_grid: Mapped[bool] = mapped_column(default=False)
    grid_low: Mapped[float | None] = mapped_column(Numeric(18, 10))
    grid_high: Mapped[float | None] = mapped_column(Numeric(18, 10))
    resolved_cells: Mapped[int] = mapped_column(default=0)
    total_cells: Mapped[int] = mapped_column(default=0)

    # The filer's OWN achieved growth, for comparison against the implied rate. The
    # window adapts per filer (IFRS 40-F history starts ~FY2017), so it is reported
    # rather than promised — hence the explicit from/to years.
    historical_revenue_cagr: Mapped[float | None] = mapped_column(Numeric(18, 10))
    historical_from_fiscal_year: Mapped[int | None] = mapped_column()
    historical_to_fiscal_year: Mapped[int | None] = mapped_column()

    # The price card's comparison figures (Ops 9, reverse_dcf_v2 `comparison`).
    # Multiples are (1+rate)^5, stored so the read path computes nothing (AD-1).
    # Each is NULL exactly when the rate it is the multiple of is NULL.
    implied_multiple: Mapped[float | None] = mapped_column(Numeric(18, 10))
    range_low_multiple: Mapped[float | None] = mapped_column(Numeric(18, 10))
    range_high_multiple: Mapped[float | None] = mapped_column(Numeric(18, 10))
    historical_multiple: Mapped[float | None] = mapped_column(Numeric(18, 10))
    # The recent window, FY-5 to FY; from-year is later when FY-5 is not filed.
    recent_revenue_cagr: Mapped[float | None] = mapped_column(Numeric(18, 10))
    recent_multiple: Mapped[float | None] = mapped_column(Numeric(18, 10))
    recent_from_fiscal_year: Mapped[int | None] = mapped_column()
    recent_to_fiscal_year: Mapped[int | None] = mapped_column()

    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    cells: Mapped[list["ReverseDcfCell"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ReverseDcfCell(Base):
    """One (discount rate, terminal growth) pair of the sensitivity grid.

    A CELL THAT FAILED IS STORED, NOT DROPPED — omitting it would let the grid imply
    its own coverage is complete. A failed cell has a NULL `implied_growth` and a
    `reason`, exactly like the in-memory `SensitivityCell`.
    """

    __tablename__ = "reverse_dcf_cells"
    __table_args__ = (
        UniqueConstraint(
            "reverse_dcf_run_id", "discount_rate", "terminal_growth",
            name="uq_reverse_dcf_cells_key",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    reverse_dcf_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reverse_dcf_runs.id", ondelete="CASCADE"), index=True
    )
    discount_rate: Mapped[float] = mapped_column(Numeric(18, 10))
    terminal_growth: Mapped[float] = mapped_column(Numeric(18, 10))
    implied_growth: Mapped[float | None] = mapped_column(Numeric(18, 10))
    reason: Mapped[str | None] = mapped_column(String(512))

    run: Mapped["ReverseDcfRun"] = relationship(back_populates="cells")


class BrandFigure(Base):
    """One derived figure for one brand in one fiscal year (Story 13.4c).

    DERIVED, not filed. `canonical_member_facts` holds what the filings say, one row
    per (member, context); this holds ThesisTrace's per-BRAND series built from those
    rows on the write path (AD-1). Two tables because the two answer different
    questions and have different owners: canonicalization alone writes and
    supersedes the canonical store, and QSR's brand is a segment member rather than
    the row's `member_key`, so a per-brand row needs a key the canonical store does
    not have. Being derived, the whole table is recomputable from that store.

    The key carries both versions (AD-2): a spec bump writes new rows beside the old
    ones rather than rewriting them. 13.4d (impairment) and 13.4e (the 10%-or-less
    disclosure) add rows under their own `figure`, on the same key.

    `basis` and `caveats` are DATA beside the figure, never inferred later: CPB filed
    Allied Brands' and Pop Secret's FY2024 value only as a nonrecurring fair-value
    measurement, and a reader must be able to tell that from a year-end carrying
    value without reading a context string.
    """

    __tablename__ = "brand_figures"
    __table_args__ = (
        UniqueConstraint(
            "issuer_cik", "brand_key", "figure", "fiscal_year",
            "formula_version", "mapping_version",
            name="uq_brand_figures_key",
        ),
        # A figure is either a value or an explained absence (AD-16), never neither.
        # Mirrored from the migration because the test schema is built by create_all.
        CheckConstraint(
            "(status = 'ok' AND value IS NOT NULL) OR "
            "(status = 'insufficient_data' AND value IS NULL AND reason IS NOT NULL)",
            name="ck_brand_figures_status",
        ),
        CheckConstraint(
            "level IS NULL OR level IN ('brand', 'filer_only', 'none')",
            name="ck_brand_figures_level",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    brand_key: Mapped[str] = mapped_column(String(64), index=True)
    figure: Mapped[str] = mapped_column(String(64))
    fiscal_year: Mapped[int] = mapped_column()
    formula_version: Mapped[str] = mapped_column(String(32))
    mapping_version: Mapped[str] = mapped_column(String(32))

    # From the resolved identity (13.4a), so a consumer filters on what the spec
    # declared — `named_brand` vs `aggregate` / `residual` — never on a label.
    kind: Mapped[str] = mapped_column(String(32))
    source_axis: Mapped[str] = mapped_column(String(256))

    basis: Mapped[str | None] = mapped_column(String(32))
    # The level the FILING supports this figure at (Story 13.4d): `brand`,
    # `filer_only` or `none`. Stored, never inferred from the figure or table.
    # NULL where level is not a question (carrying value).
    level: Mapped[str | None] = mapped_column(String(16))
    period_end: Mapped[date | None] = mapped_column(Date)
    value: Mapped[float | None] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    unit: Mapped[str | None] = mapped_column(String(32))
    # Tri-state per AD-16, collapsed to two here because a brand-year is either a
    # figure or an explained absence: `ok` or `insufficient_data`.
    status: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str | None] = mapped_column(String(512))
    caveats: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )

    # AD-19: the filed fact this figure came from, and through it the filing and
    # the member as filed. NULL only when no single source row won (status
    # insufficient_data because two disagreeing rows tied).
    source_member_fact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_member_facts.id")
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SegmentPayload(Base):
    """One filed segment figure for one segment-year (Story 13.5b).

    DERIVED from `canonical_member_facts` on the write path (AD-1), the
    `brand_figures` pattern. `canonical_facts` keys one row per concept-year, so a
    per-segment value there would collide; this key carries the axis and member.
    Nothing is computed — a payload is the filed value carried through — so there
    is no formula spec and no formula_version (decision D-k): the mapping version
    alone versions it (AD-2).
    """

    __tablename__ = "segment_payloads"
    __table_args__ = (
        UniqueConstraint(
            "issuer_cik", "axis", "member_key", "canonical_concept", "fiscal_year",
            "mapping_version",
            name="uq_segment_payloads_key",
        ),
        # Mirrored from the migration because the test schema is built by create_all.
        CheckConstraint(
            "(status = 'ok' AND value IS NOT NULL) OR "
            "(status = 'insufficient_data' AND value IS NULL AND reason IS NOT NULL)",
            name="ck_segment_payloads_status",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"), index=True)
    axis: Mapped[str] = mapped_column(String(256))
    member_key: Mapped[str] = mapped_column(String(64))
    canonical_concept: Mapped[str] = mapped_column(String(128))
    fiscal_year: Mapped[int] = mapped_column()
    mapping_version: Mapped[str] = mapped_column(String(32))

    period_end: Mapped[date | None] = mapped_column(Date)
    value: Mapped[float | None] = mapped_column(Numeric(28, 6))  # NUMERIC (AD-15)
    unit: Mapped[str | None] = mapped_column(String(32))
    # `ok`, or `insufficient_data` when a qualified row vetoes the segment-year
    # (D-l). A year nobody filed has no row at all (D-m, AD-16).
    status: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str | None] = mapped_column(String(512))

    # AD-19, member-level: the filed row, its filing, and the member as filed.
    # NULL together, only on an insufficient segment-year.
    source_member_fact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_member_facts.id")
    )
    accession_number: Mapped[str | None] = mapped_column(
        ForeignKey("filings.accession_number")
    )
    member_as_filed: Mapped[str | None] = mapped_column(String(256))
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class IssuerSegmentKind(Base):
    """What one filer's "segment" means, or why that is not known (Story 13.5c).

    Keyed per issuer, not per payload: most filers have no segment payloads, and
    theirs is the answer a reader most needs stated. Written from
    `segments/specs/segment_kinds_v1.yaml`; changes no figure.
    """

    __tablename__ = "issuer_segment_kinds"
    __table_args__ = (
        UniqueConstraint("issuer_cik", "kind_version", name="uq_issuer_segment_kinds_key"),
        # Mirrored from the migration because the test schema is built by create_all.
        CheckConstraint(
            "(status = 'ok' AND kind IS NOT NULL AND reason_code IS NULL) OR "
            "(status = 'insufficient_data' AND kind IS NULL AND reason_code IS NOT NULL)",
            name="ck_issuer_segment_kinds_status",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issuer_cik: Mapped[str] = mapped_column(ForeignKey("issuers.cik"))
    kind_version: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24))
    kind: Mapped[str | None] = mapped_column(String(32))
    reason_code: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(Text)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# --- Data-quality tracking (AD-3, AD-17) ------------------------------------


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"

    id: Mapped[uuid.UUID] = _uuid_pk()
    accession_number: Mapped[str | None] = mapped_column(ForeignKey("filings.accession_number"))
    canonical_fact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("canonical_facts.id"))
    issue_type: Mapped[str] = mapped_column(
        String(64)
    )  # ambiguous_selection, unmapped_member, identity_violation, source_conflict
    detail: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[IssueStatus] = mapped_column(
        Enum(IssueStatus, native_enum=False, length=16), default=IssueStatus.needs_review
    )
    raised_by: Mapped[str] = mapped_column(String(32))  # canonicalization | validation | ingestion
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

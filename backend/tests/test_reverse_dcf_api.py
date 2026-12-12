"""Story 6.5 — guards on the reverse-DCF read surface.

Two kinds of test here. The pure ones pin the growth-history window, which is the
comparison A-4 exists for and the easiest thing to quietly get wrong. The schema
ones pin what the API must never expose — the same no-fair-value and no-midpoint
rules the engine carries, asserted again at the boundary because that is where a
future field would actually be added.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path

from api.schemas import CompanyOverviewOut, ReverseDcfOut, SensitivityCellOut
from explanation.methodology import get_methodology
from valuation.overview import (
    DCF_CONCEPTS,
    growth_multiple,
    historical_revenue_cagr,
    recent_revenue_cagr,
    revenue_comparison,
)


@dataclass
class _Fact:
    """The function reads the revenue value and its reporting unit."""

    value: Decimal
    unit: str = "USD"


def _years(**revenue_by_year: str) -> dict[int, dict[str, _Fact]]:
    return {int(y): {"revenue": _Fact(Decimal(v))} for y, v in revenue_by_year.items()}


# --- the growth history the implied rate is compared against -------------------


def test_cagr_window_adapts_to_the_filers_actual_history() -> None:
    """THE POINT OF A-4. The window is reported, never promised: IFRS 40-F filers
    start around FY2017 while OTEX runs from FY2007, so a fixed decade-long claim
    would be false for half the universe."""
    cagr, first, last = historical_revenue_cagr(
        _years(**{"2020": "100", "2021": "110", "2022": "121", "2023": "133.1"})
    )
    assert (first, last) == (2020, 2023)
    assert abs(cagr - Decimal("0.10")) < Decimal("0.0001")


def test_a_shorter_history_reports_its_own_shorter_window() -> None:
    cagr, first, last = historical_revenue_cagr(_years(**{"2023": "100", "2024": "150", "2025": "225"}))
    assert (first, last) == (2023, 2025)
    assert abs(cagr - Decimal("0.50")) < Decimal("0.0001")


def test_fewer_than_three_years_is_not_a_trend() -> None:
    """Two points is a single year-over-year change. Reporting it as a CAGR would
    dress one year's move up as a trend the implied rate could be judged against."""
    assert historical_revenue_cagr(_years(**{"2024": "100", "2025": "150"})) == (None, None, None)
    assert historical_revenue_cagr({}) == (None, None, None)


# --- the recent window and the 5-year multiples (Ops 9, reverse_dcf_v2) ----------


def _compounding(first: int, last: int, rate: str = "0.10") -> dict[int, dict[str, _Fact]]:
    value, step = Decimal(100), Decimal(1) + Decimal(rate)
    out = {}
    for year in range(first, last + 1):
        out[year] = {"revenue": _Fact(value)}
        value *= step
    return out


def test_the_recent_window_runs_fy_minus_five_to_fy() -> None:
    history = _compounding(2009, 2026)
    cagr, first, last = recent_revenue_cagr(history, 2026)
    assert (first, last) == (2021, 2026)
    assert abs(cagr - Decimal("0.10")) < Decimal("1e-12")
    # The long-run figure over the same data starts where the history starts.
    assert historical_revenue_cagr(history)[1:] == (2009, 2026)


def test_the_recent_window_ends_at_the_dcf_year_not_the_latest_filed_year() -> None:
    """BCE's card is FY2023 by a recorded comparability decision, while its revenue
    runs to FY2025. A recent figure ending in FY2025 would compare the FY2023 price
    against growth reported after it."""
    cagr, first, last = recent_revenue_cagr(_compounding(2016, 2025), 2023)
    assert (first, last) == (2018, 2023)


def test_a_short_history_starts_the_window_at_its_first_filed_year() -> None:
    cagr, first, last = recent_revenue_cagr(_compounding(2023, 2026), 2026)
    assert (first, last) == (2023, 2026)
    assert abs(cagr - Decimal("0.10")) < Decimal("1e-12")


def test_fewer_than_three_filed_years_inside_the_window_is_not_a_trend() -> None:
    """2020 is outside FY2021-FY2026, so only two points remain."""
    history = _years(**{"2020": "50", "2025": "100", "2026": "150"})
    assert recent_revenue_cagr(history, 2026) == (None, None, None)


def test_the_multiple_compounds_over_the_declared_years() -> None:
    assert growth_multiple(Decimal("0.10")) == Decimal("1.61051")
    # Shrinking: the multiple is below one, never clamped to it (AC 12).
    assert growth_multiple(Decimal("-0.10")) == Decimal("0.59049")
    assert growth_multiple(Decimal(0)) == Decimal(1)
    assert growth_multiple(None) is None
    assert growth_multiple(Decimal("-1")) is None


def test_the_comparison_figures_come_from_the_stored_rates() -> None:
    """AAPL FY2026's own figures (dev store): the card's x3.4 / x2.0 must be the
    multiples of the same rates the sentence quotes."""
    from types import SimpleNamespace

    base = SimpleNamespace(fiscal_year=2026, implied_growth=Decimal("0.276413992"))
    grid = SimpleNamespace(low=Decimal("0.0838766247"), high=Decimal("0.4086853415"))
    comparison = revenue_comparison(base, grid, _compounding(2021, 2026), Decimal("0.1524658447"))
    assert round(comparison.implied_multiple, 2) == Decimal("3.39")
    assert round(comparison.range_low_multiple, 2) == Decimal("1.50")
    assert round(comparison.range_high_multiple, 2) == Decimal("5.55")
    assert round(comparison.historical_multiple, 2) == Decimal("2.03")
    assert comparison.recent_multiple == growth_multiple(comparison.recent_revenue_cagr)
    assert (comparison.recent_from_fiscal_year, comparison.recent_to_fiscal_year) == (2021, 2026)


def test_no_grid_and_no_implied_rate_leave_their_multiples_empty() -> None:
    """SU's shape: the base is insufficient and there is no grid, but the track
    record still exists and is still shown (AC 13)."""
    from types import SimpleNamespace

    base = SimpleNamespace(fiscal_year=2026, implied_growth=None)
    comparison = revenue_comparison(base, None, _compounding(2017, 2026), Decimal("0.10"))
    assert comparison.implied_multiple is None
    assert comparison.range_low_multiple is comparison.range_high_multiple is None
    assert comparison.historical_multiple is not None
    assert comparison.recent_multiple is not None


def test_a_non_positive_starting_revenue_yields_no_cagr() -> None:
    """A CAGR from zero or negative revenue is not a growth rate — it is a division
    artefact. Refused rather than returned as a very large number."""
    assert historical_revenue_cagr(_years(**{"2023": "0", "2024": "50", "2025": "100"})) == (
        None,
        None,
        None,
    )


def test_a_non_positive_ending_revenue_yields_no_cagr() -> None:
    """A fractional root of a negative endpoint is not a real CAGR.

    This also guards the AD-15 implementation: the calculation must refuse the
    case rather than falling through to Python's float/complex arithmetic.
    """
    assert historical_revenue_cagr(_years(**{"2023": "100", "2024": "50", "2025": "-25"})) == (
        None,
        None,
        None,
    )


def test_a_shrinking_filer_reports_negative_growth_not_an_absent_one() -> None:
    """Decline is a real answer and must not be confused with missing data — the
    reader comparing an implied 20% against an actual -8% needs the -8%."""
    cagr, _, _ = historical_revenue_cagr(_years(**{"2023": "100", "2024": "90", "2025": "81"}))
    assert cagr < 0


def test_a_long_decline_keeps_the_decimal_root_bounded() -> None:
    """Newton's initial guess must not turn a long decline into explosive growth."""
    cagr, first, last = historical_revenue_cagr(
        _years(**{"2010": "100", "2015": "90", "2020": "80"})
    )
    assert (first, last) == (2010, 2020)
    assert cagr < 0
    assert abs(cagr - Decimal("-0.022067")) < Decimal("0.00001")


def test_cagr_is_not_affected_by_the_process_decimal_context() -> None:
    facts = _years(**{"2010": "120", "2020": "100", "2025": "80"})
    with localcontext() as context:
        context.prec = 6
        low_precision = historical_revenue_cagr(facts)[0]
    with localcontext() as context:
        context.prec = 40
        high_precision = historical_revenue_cagr(facts)[0]
    assert low_precision == high_precision


# --- the read surface ----------------------------------------------------------


def test_the_api_never_exposes_a_fair_value_or_target_price() -> None:
    """Asserted at the boundary as well as on the engine result, because the schema
    is where a well-meaning "and show what it's worth" field would actually be
    added. Same guard the maturity profile has against exposing a total."""
    banned = {"fair_value", "intrinsic_value", "target_price", "upside", "valuation", "price_target"}
    assert not (set(ReverseDcfOut.model_fields) & banned)


def test_the_api_never_exposes_a_midpoint_of_the_band() -> None:
    """A central estimate becomes the headline and undoes the reason for showing a
    range — every real band is ~30 percentage points wide and two cross zero."""
    banned = {"midpoint", "central", "central_estimate", "most_likely", "best_estimate", "mean", "median"}
    assert not (set(ReverseDcfOut.model_fields) & banned)


def test_the_band_and_the_assumptions_travel_with_the_figure() -> None:
    """An implied growth rate without the discount rate that produced it is
    meaningless, and without the band it reads as precise."""
    for field in (
        "range_low",
        "range_high",
        "discount_rate",
        "terminal_growth",
        "horizon_years",
        "attribution",
        "spec_version",
        "caveats",
    ):
        assert field in ReverseDcfOut.model_fields, f"{field} must travel with the figure"


def test_an_unresolved_cell_can_carry_its_reason() -> None:
    """A grid with holes silently implies its own coverage is complete, so the cell
    shape must be able to say why it failed."""
    cell = SensitivityCellOut(
        discount_rate=0.13, terminal_growth=0.015, implied_growth=None, reason="above the search range"
    )
    assert cell.implied_growth is None
    assert cell.reason


def test_insufficient_data_still_carries_a_reason() -> None:
    """AD-16. Three of seven filers are insufficient today — Suncor has no capex,
    SHOP and BCE no total debt — and each reason is different and actionable."""
    assert "reason" in ReverseDcfOut.model_fields
    assert "insufficient_data" in ReverseDcfOut.model_fields


def test_the_overview_carries_the_block_optionally() -> None:
    """None for a filer with no canonical facts at all, rather than an empty object
    the frontend has to interrogate."""
    assert CompanyOverviewOut.model_fields["reverse_dcf"].default is None


def test_the_authored_rule_publishes_its_default_and_origin() -> None:
    """The reverse DCF is not academic, but its assumptions are still public."""
    methodology = get_methodology("reverse_dcf")
    assert methodology is not None
    assert methodology["formula_version"] == "reverse_dcf_v2"
    assert methodology["assumptions"]["discount_rate"]["default"] == "0.10"
    assert methodology["assumptions"]["discount_rate"]["default_origin"] == "convention_not_computed"


def test_public_methodology_does_not_leak_maintainer_notes() -> None:
    methodology = get_methodology("reverse_dcf")
    assert "note" not in str(methodology)
    assert "Story 6.3" not in str(methodology)
    assert "AD-" not in str(methodology)


def test_the_comparison_rationale_is_published_without_its_note() -> None:
    """Ops 9: reverse_dcf_v2's comparison windows reach the methodology API with the
    public rationale and without the maintainer note (which quotes AAPL's figures)."""
    comparison = get_methodology("reverse_dcf")["comparison"]
    assert comparison["multiple_years"] == 5
    assert comparison["recent_window_years"] == 5
    assert "answer depends on which period" in " ".join(comparison["rationale"].split())
    assert "note" not in comparison


_METHODOLOGY_FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "frontend" / "app" / "methodology" / "[model]" / "reverseDcfMethodology.fixture.json"
)


def test_reverse_dcf_methodology_fixture_matches_the_payload() -> None:
    """Ops 10: the frontend test renders /methodology/reverse_dcf from this fixture and
    fails when a published rationale is missing from the page. That proof is only as
    good as the fixture's match with the real payload. When this fails after a spec
    edit, re-run `make py F=scripts/write_reverse_dcf_methodology_fixture.py`."""
    fixture = json.loads(_METHODOLOGY_FIXTURE.read_text())
    assert fixture == {"state": "ok", **get_methodology("reverse_dcf")}


def test_the_dcf_reads_only_concepts_the_single_fact_query_can_widen_to() -> None:
    """AD-1: the block reuses the caller's existing fact pass rather than issuing its
    own query. If a new operand were added here without widening that query, the
    figure would silently go insufficient_data in production while tests that build
    facts directly kept passing."""
    assert set(DCF_CONCEPTS) == {
        "cash_from_operations",
        "capex",
        "total_debt",
        "cash_and_equivalents",
        "near_term_debt",
        "long_term_debt",
        "cash",
        "cash_equivalents",
        "shares_outstanding",
        "shares_issued",
        "treasury_shares",
        "revenue",
        "total_assets",
    }


def test_the_read_includes_every_leaf_of_every_derivable_operand() -> None:
    """Read from the derivation spec, not listed by hand: Ops 38 made shares_outstanding
    derivable (issued minus treasury) and the hand-kept list above did not notice, so
    CPB's analyst section said "computed from shares issued and treasury shares" while
    listing neither. A derived operand's leaves must be in the single read, or the
    recursion in `_append_reverse_dcf_fact_operand` silently finds nothing."""
    from canonicalization.mappings import DERIVATION_RULES

    from valuation.overview import REQUIRED_DCF_CONCEPTS

    pending, leaves = list(REQUIRED_DCF_CONCEPTS), set()
    while pending:
        concept = pending.pop()
        for rule in DERIVATION_RULES:
            if rule.canonical_concept == concept:
                new = set(rule.operands) - leaves
                leaves |= new
                pending.extend(new)
    assert {"shares_issued", "treasury_shares"} <= leaves  # the read must find the rule
    assert leaves <= set(DCF_CONCEPTS)


def test_every_universe_filer_has_a_readable_display_name() -> None:
    """The price sentence names the company (Ops 9). EDGAR's stored names are registry
    forms: "CANADIAN PACIFIC KANSAS CITY  LTD/CN" rendered live as "For CANADIAN
    PACIFIC KANSAS CITY  LTD/CN's C$90.58B market value". The universe holds the
    readable form; this pins that every filer with a CIK has one."""
    from api.repository import _DISPLAY_NAMES
    from pipeline.universe import PHASE1_UNIVERSE

    with_cik = [e for e in PHASE1_UNIVERSE if e.cik]
    # 13: NKE was trialled and not added (universe.py); an issuer outside the
    # universe falls back to its stored name, which for NKE is "NIKE, Inc.".
    assert len(with_cik) >= 13
    assert set(_DISPLAY_NAMES) == {e.cik for e in with_cik}
    assert _DISPLAY_NAMES["0000016875"] == "Canadian Pacific Kansas City Limited"
    for name in _DISPLAY_NAMES.values():
        assert "  " not in name and "/" not in name, name
        assert not name.isupper() or len(name) <= 5, name  # "BCE Inc." is fine; "COCA COLA CO" is not

    assert "display_name" in CompanyOverviewOut.model_fields

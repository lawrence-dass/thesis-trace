"""Ops 20 (#205) — "See the full breakdown": revenue to earnings, step by step.

Every expected value below is a LITERAL, worked by hand from the dev store's
figures (story Dev Notes, millions) — never rebuilt with the code under test.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest

from fundamentals.engine import (
    BREAKDOWN_TOTALS,
    EBIT_DERIVED_LABEL,
    LAST_YEAR_NOT_POSITIVE,
    NO_COST_DETAIL_REASON,
    NON_COMPARABLE_COST_REASON,
    NOT_REPORTED_LAST_YEAR,
    STEP_LABELS,
    STEP_LABELS_EBIT_DERIVED,
    breakdown_for_facts,
    fundamentals_for_facts,
    per_dollar,
)


@dataclass
class FakeFact:
    canonical_concept: str
    fiscal_year: int
    value: Decimal
    derivation: str | None = None
    accession_number: str = "0001-25-000001"
    period_end: date = date(2025, 12, 31)
    unit: str = "USD"


def _facts(year: int, derived_ebit: bool = False, **values: str) -> list[FakeFact]:
    return [
        FakeFact(
            concept,
            year,
            Decimal(v),
            derivation="ebit_pbt_plus_interest" if concept == "ebit" and derived_ebit else None,
        )
        for concept, v in values.items()
    ]


def _breakdown(facts):
    fund = fundamentals_for_facts(facts)
    assert fund is not None
    return breakdown_for_facts(facts, fund)


def _table(bd) -> list[tuple]:
    """(kind, label, [(value, pct) per year], change, change_reason) per row."""
    return [
        (
            row.kind,
            row.label,
            [(None if c.value is None else str(c.value), c.pct_of_revenue) for c in row.cells],
            row.change,
            row.change_reason,
        )
        for row in bd.rows
    ]


KO = [
    *_facts(2025, revenue="47941", cogs="18397", gross_profit="29544", ebit="13762",
            profit_before_tax="15998", net_income="13107"),
    *_facts(2024, revenue="47061", cogs="18324", gross_profit="28737", ebit="9992",
            profit_before_tax="13086", net_income="10631"),
]


def test_ko_all_filed_matches_the_mockup_literally() -> None:
    bd = _breakdown(KO)
    assert bd.years == [2025, 2024]
    assert bd.ebit_derived is False
    assert _table(bd) == [
        ("total", "Revenue", [("47941", "100.0"), ("47061", "100.0")], "1.9", None),
        ("step", "Cost of making what it sold", [("-18397", "-38.4"), ("-18324", "-38.9")], None, None),
        ("total", "Gross profit", [("29544", "61.6"), ("28737", "61.1")], "2.8", None),
        ("step", "Running the business (SG&A and other operating costs)",
         [("-15782", "-32.9"), ("-18745", "-39.8")], None, None),
        ("total", "Operating profit", [("13762", "28.7"), ("9992", "21.2")], "37.7", None),
        ("step", "Interest, investments and other non-operating items (net)",
         [("2236", "4.7"), ("3094", "6.6")], None, None),
        ("total", "Profit before tax", [("15998", "33.4"), ("13086", "27.8")], "22.3", None),
        ("step", "Tax and other items", [("-2891", "-6.0"), ("-2455", "-5.2")], None, None),
        ("total", "Earnings", [("13107", "27.3"), ("10631", "22.6")], "23.3", None),
    ]


def test_ko_steps_record_their_endpoints_and_totals_cite_a_figure_per_year() -> None:
    bd = _breakdown(KO)
    steps = [(r.from_key, r.to_key) for r in bd.rows if r.kind == "step"]
    assert steps == [
        ("revenue", "gross_profit"),
        ("gross_profit", "ebit"),
        ("ebit", "profit_before_tax"),
        ("profit_before_tax", "earnings"),
    ]
    for row in bd.rows:
        for cell in row.cells:
            if row.kind == "total":
                assert cell.figure is not None and cell.figure.fact is not None
            else:
                assert cell.figure is None


def test_cp_no_cost_detail_is_one_all_operating_costs_step() -> None:
    facts = [
        *_facts(2025, revenue="15078", ebit="5609", profit_before_tax="5482", net_income="4141"),
        *_facts(2024, revenue="14546", ebit="5179", profit_before_tax="4772", net_income="3718"),
    ]
    bd = _breakdown(facts)
    assert _table(bd) == [
        ("total", "Revenue", [("15078", "100.0"), ("14546", "100.0")], "3.7", None),
        ("absent", "Gross profit", [(None, None), (None, None)], None, None),
        ("step", "All operating costs", [("-9469", "-62.8"), ("-9367", "-64.4")], None, None),
        ("total", "Operating profit", [("5609", "37.2"), ("5179", "35.6")], "8.3", None),
        ("step", "Interest, investments and other non-operating items (net)",
         [("-127", "-0.8"), ("-407", "-2.8")], None, None),
        ("total", "Profit before tax", [("5482", "36.4"), ("4772", "32.8")], "14.9", None),
        ("step", "Tax and other items", [("-1341", "-8.9"), ("-1054", "-7.2")], None, None),
        ("total", "Earnings", [("4141", "27.5"), ("3718", "25.6")], "11.4", None),
    ]
    absent = bd.rows[1]
    assert [c.reason for c in absent.cells] == [NO_COST_DETAIL_REASON, NO_COST_DETAIL_REASON]


SU = [
    *_facts(2025, derived_ebit=True, revenue="52377", cogs="36100", ebit="8646",
            profit_before_tax="7948", net_income="5918"),
    *_facts(2024, derived_ebit=True, revenue="54881", cogs="19100", ebit="8810",
            profit_before_tax="8187", net_income="6016"),
]
SU_FLAGGED = frozenset({("cogs", 2025), ("cogs", 2024)})


def test_su_flagged_cost_gives_no_gross_profit_in_either_year() -> None:
    """Ops 41, dev store (millions). Before: a derived 16,277 / 35,781 gross profit
    row and a "Cost of making what it sold" step. Now Suncor reads like CP, with
    its own reason."""
    fund = fundamentals_for_facts(SU, SU_FLAGGED)
    bd = breakdown_for_facts(SU, fund, SU_FLAGGED)
    assert _table(bd) == [
        ("total", "Revenue", [("52377", "100.0"), ("54881", "100.0")], "-4.6", None),
        ("absent", "Gross profit", [(None, None), (None, None)], None, None),
        ("step", "All operating costs", [("-43731", "-83.5"), ("-46071", "-83.9")], None, None),
        ("total", EBIT_DERIVED_LABEL, [("8646", "16.5"), ("8810", "16.1")], "-1.9", None),
        ("step", "Interest expense", [("-698", "-1.3"), ("-623", "-1.1")], None, None),
        ("total", "Profit before tax", [("7948", "15.2"), ("8187", "14.9")], "-2.9", None),
        ("step", "Tax and other items", [("-2030", "-3.9"), ("-2171", "-4.0")], None, None),
        ("total", "Earnings", [("5918", "11.3"), ("6016", "11.0")], "-1.6", None),
    ]
    absent = bd.rows[1]
    assert [c.reason for c in absent.cells] == [NON_COMPARABLE_COST_REASON, NON_COMPARABLE_COST_REASON]


def test_the_absent_reason_follows_each_years_own_cause() -> None:
    """Latest year flagged, prior year with no cost at all: each cell says why."""
    facts = [
        *_facts(2025, revenue="52377", cogs="36100", net_income="5918"),
        *_facts(2024, revenue="54881", net_income="6016"),
    ]
    flagged = frozenset({("cogs", 2025)})
    bd = breakdown_for_facts(facts, fundamentals_for_facts(facts, flagged), flagged)
    absent = next(r for r in bd.rows if r.key == "gross_profit")
    assert absent.kind == "absent"
    assert [c.reason for c in absent.cells] == [NON_COMPARABLE_COST_REASON, NO_COST_DETAIL_REASON]


def test_an_unflagged_prior_year_still_derives_its_own_gross_profit() -> None:
    """Only the flagged year loses its gross profit: the prior year's cell keeps
    its derived 35,781 under the latest year's absent row."""
    flagged = frozenset({("cogs", 2025)})
    bd = breakdown_for_facts(SU, fundamentals_for_facts(SU, flagged), flagged)
    absent = next(r for r in bd.rows if r.key == "gross_profit")
    assert [(None if c.value is None else str(c.value)) for c in absent.cells] == [None, "35781"]


ZTS = [
    *_facts(2025, derived_ebit=True, revenue="9467", cogs="2666", ebit="3582",
            profit_before_tax="3360", net_income="2673"),
    *_facts(2024, derived_ebit=True, revenue="9256", cogs="2719", ebit="3358",
            profit_before_tax="3133", net_income="2486"),
]


def test_zts_derived_ebit_relabels_exactly_two_rows_and_its_step_is_interest() -> None:
    bd = _breakdown(ZTS)
    assert bd.ebit_derived is True
    assert _table(bd) == [
        ("total", "Revenue", [("9467", "100.0"), ("9256", "100.0")], "2.3", None),
        ("step", "Cost of making what it sold", [("-2666", "-28.2"), ("-2719", "-29.4")], None, None),
        ("total", "Gross profit", [("6801", "71.8"), ("6537", "70.6")], "4.0", None),
        ("step", "Running the business and other items before interest",
         [("-3219", "-34.0"), ("-3179", "-34.3")], None, None),
        ("total", EBIT_DERIVED_LABEL, [("3582", "37.8"), ("3358", "36.3")], "6.7", None),
        ("step", "Interest expense", [("-222", "-2.3"), ("-225", "-2.4")], None, None),
        ("total", "Profit before tax", [("3360", "35.5"), ("3133", "33.8")], "7.2", None),
        ("step", "Tax and other items", [("-687", "-7.3"), ("-647", "-7.0")], None, None),
        ("total", "Earnings", [("2673", "28.2"), ("2486", "26.9")], "7.5", None),
    ]
    # Gross profit in BOTH years follows Ops 19's fundamentals_v1 rule.
    gp = next(r for r in bd.rows if r.key == "gross_profit")
    assert all(c.figure.derivation == "fundamentals_v1.gross_profit_from_revenue_minus_cogs" for c in gp.cells)


def test_shop_a_step_that_goes_up_is_positive_and_a_fall_is_a_negative_change() -> None:
    facts = [
        *_facts(2025, revenue="11556", gross_profit="5555", ebit="1468",
                profit_before_tax="1509", net_income="1231"),
        *_facts(2024, revenue="8880", gross_profit="4472", ebit="1075",
                profit_before_tax="2228", net_income="2019"),
    ]
    bd = _breakdown(facts)
    non_operating = next(r for r in bd.rows if r.key == "ebit_to_profit_before_tax")
    assert [(str(c.value), c.pct_of_revenue) for c in non_operating.cells] == [("41", "0.4"), ("1153", "13.0")]
    pbt = next(r for r in bd.rows if r.key == "profit_before_tax")
    assert pbt.change == "-32.3"


def test_absent_ebit_spans_gross_profit_to_profit_before_tax_in_one_step() -> None:
    # NKE's shape (dev only): no operating-profit line and no rebuild.
    facts = [
        *_facts(2025, revenue="1000", gross_profit="450", profit_before_tax="120", net_income="100"),
        *_facts(2024, revenue="900", gross_profit="400", profit_before_tax="110", net_income="90"),
    ]
    bd = _breakdown(facts)
    assert [(r.kind, r.key) for r in bd.rows] == [
        ("total", "revenue"),
        ("step", "revenue_to_gross_profit"),
        ("total", "gross_profit"),
        ("absent", "ebit"),
        ("step", "gross_profit_to_profit_before_tax"),
        ("total", "profit_before_tax"),
        ("step", "profit_before_tax_to_earnings"),
        ("total", "earnings"),
    ]
    span = bd.rows[4]
    assert span.label == "Operating costs and non-operating items"
    assert [(str(c.value), c.pct_of_revenue) for c in span.cells] == [("-330", "-33.0"), ("-290", "-32.2")]
    absent = bd.rows[3]
    assert absent.label == "Operating profit"
    assert all(c.value is None and c.reason.startswith("Not disclosed") for c in absent.cells)


def test_prior_year_missing_an_endpoint_leaves_that_step_blank_and_no_change() -> None:
    facts = [
        *_facts(2025, revenue="1000", gross_profit="450", ebit="200", profit_before_tax="180", net_income="150"),
        *_facts(2024, revenue="900", gross_profit="400", profit_before_tax="160", net_income="130"),
    ]
    bd = _breakdown(facts)
    into_ebit = next(r for r in bd.rows if r.key == "gross_profit_to_ebit")
    out_of_ebit = next(r for r in bd.rows if r.key == "ebit_to_profit_before_tax")
    for step in (into_ebit, out_of_ebit):
        assert step.cells[1].value is None and step.cells[1].pct_of_revenue is None
        assert step.cells[1].reason is None  # the page prints "—"
    ebit = next(r for r in bd.rows if r.key == "ebit")
    assert ebit.kind == "total"
    assert ebit.cells[1].value is None and ebit.cells[1].reason.startswith("Not disclosed")
    assert (ebit.change, ebit.change_reason) == (None, NOT_REPORTED_LAST_YEAR)
    # The year's other steps are unaffected.
    tax = next(r for r in bd.rows if r.key == "profit_before_tax_to_earnings")
    assert str(tax.cells[1].value) == "-30"


def test_a_total_present_only_last_year_still_shows_last_years_value() -> None:
    facts = [
        *_facts(2025, revenue="1000", profit_before_tax="180", net_income="150"),
        *_facts(2024, revenue="800", ebit="190", profit_before_tax="160", net_income="130"),
    ]
    bd = _breakdown(facts)
    ebit = next(r for r in bd.rows if r.key == "ebit")
    assert ebit.kind == "absent"
    assert ebit.cells[0].value is None and ebit.cells[0].reason.startswith("Not disclosed")
    assert (str(ebit.cells[1].value), ebit.cells[1].pct_of_revenue) == ("190", "23.8")
    assert ebit.cells[1].figure is not None
    # The step still spans the LATEST year's present totals, in both years.
    step = next(r for r in bd.rows if r.kind == "step" and r.to_key == "profit_before_tax")
    assert (step.from_key, step.label) == ("revenue", "Operating costs and non-operating items")
    assert str(step.cells[1].value) == "-640"


@pytest.mark.parametrize("prior_earnings", ["0", "-50"])
def test_change_from_a_zero_or_negative_base_is_withheld_with_its_reason(prior_earnings: str) -> None:
    facts = [
        *_facts(2025, revenue="1000", net_income="100"),
        *_facts(2024, revenue="900", net_income=prior_earnings),
    ]
    earnings = next(r for r in _breakdown(facts).rows if r.key == "earnings")
    assert (earnings.change, earnings.change_reason) == (None, LAST_YEAR_NOT_POSITIVE)


def test_no_prior_year_is_one_column_and_no_change() -> None:
    facts = _facts(2025, revenue="1000", gross_profit="450", net_income="150")
    bd = _breakdown(facts)
    assert bd.years == [2025]
    assert all(len(r.cells) == 1 for r in bd.rows)
    assert all(r.change is None and r.change_reason is None for r in bd.rows)


def test_a_gap_year_is_not_used_as_last_year() -> None:
    facts = [
        *_facts(2025, revenue="1000", net_income="150"),
        *_facts(2023, revenue="900", net_income="130"),
    ]
    assert _breakdown(facts).years == [2025]


def test_percentages_round_half_up_away_from_zero_never_half_even() -> None:
    # ±1/400 = ±0.25%: half-even gives 0.2 / -0.2; half-up gives 0.3 / -0.3.
    facts = [
        *_facts(2025, revenue="400", profit_before_tax="401", net_income="398"),
        *_facts(2024, revenue="400", profit_before_tax="403", net_income="402"),
    ]
    bd = _breakdown(facts)
    up = next(r for r in bd.rows if r.key == "revenue_to_profit_before_tax")
    down = next(r for r in bd.rows if r.key == "profit_before_tax_to_earnings")
    assert [c.pct_of_revenue for c in up.cells] == ["0.3", "0.8"]
    assert [c.pct_of_revenue for c in down.cells] == ["-0.8", "-0.3"]


def test_every_span_has_a_label_and_ebit_derived_flips_exactly_two() -> None:
    pairs = set(itertools.combinations(BREAKDOWN_TOTALS, 2))
    assert len(pairs) == 10
    assert set(STEP_LABELS) == pairs
    assert set(STEP_LABELS_EBIT_DERIVED) == {("gross_profit", "ebit"), ("ebit", "profit_before_tax")}
    for span, label in STEP_LABELS_EBIT_DERIVED.items():
        assert label != STEP_LABELS[span]


def test_a_filed_ebit_never_takes_the_derived_labels() -> None:
    facts = _facts(2025, revenue="1000", gross_profit="450", ebit="200", profit_before_tax="180", net_income="150")
    bd = _breakdown(facts)
    labels = [r.label for r in bd.rows]
    assert "Interest expense" not in labels and EBIT_DERIVED_LABEL not in labels


def test_latest_year_is_ops_19s_with_the_same_figures() -> None:
    fund = fundamentals_for_facts(KO)
    bd = breakdown_for_facts(KO, fund)
    rows = {r.key: r for r in bd.rows}
    bars = {b.stage: b.figure for b in fund.waterfall}
    assert bd.years[0] == fund.fiscal_year
    assert rows["revenue"].cells[0].figure is fund.revenue
    assert rows["earnings"].cells[0].figure is fund.earnings
    assert rows["gross_profit"].cells[0].figure is bars["gross_profit"]
    assert rows["revenue_to_gross_profit"].cells[0].value == -bars["cost_of_revenue"].value
    parts = {p.stage: p for p in per_dollar(fund).parts}
    assert parts["earnings"].figure is rows["earnings"].cells[0].figure


def test_zero_revenue_has_no_breakdown() -> None:
    facts = _facts(2025, revenue="0", net_income="-5")
    fund = fundamentals_for_facts(facts)
    assert breakdown_for_facts(facts, fund) is None

"""A withheld change explains which year's total is missing."""
from tests.test_fundamentals_breakdown import _breakdown, _facts


def test_latest_absent_total_explains_why_its_change_is_withheld():
    bd = _breakdown([
        *_facts(2025, revenue="1000", profit_before_tax="180", net_income="150"),
        *_facts(2024, revenue="800", ebit="190", profit_before_tax="160", net_income="130"),
    ])
    rows = [row for row in bd.rows if row.key == "ebit"]
    assert len(rows) == 1
    assert rows[0].kind == "absent"
    assert rows[0].cells[1].value == 190
    assert rows[0].change is None
    assert rows[0].change_reason == "not reported this year"

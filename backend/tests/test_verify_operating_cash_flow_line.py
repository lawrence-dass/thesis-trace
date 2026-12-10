"""The Ops 43 filing-check script compares a statement only with a figure from the same filing.

The stored `cash_from_operations` is selected per fiscal year, so it can come from a
later filing (a restatement, or the next year's comparative column). Compared with an
earlier filing's statement, a match would prove nothing about that filing (Ops 43 review).
"""

from __future__ import annotations

import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "verify_operating_cash_flow_line.py"
_spec = importlib.util.spec_from_file_location("verify_operating_cash_flow_line", _PATH)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

FILING = "0001047469-18-001219"  # Suncor's FY2017 40-F
LATER = "0001558370-22-002013"  # Suncor's FY2021 40-F


@pytest.mark.parametrize(
    ("stored", "source", "expected", "comparable"),
    [
        (
            Decimal("8966.000000"),
            FILING,
            "== 0001047469-18-001219 FY2017: stored cash_from_operations 8,966M, from this filing",
            True,
        ),
        (
            Decimal("8966.4"),
            FILING,
            "== 0001047469-18-001219 FY2017: stored cash_from_operations 8,966.4M, from this filing",
            True,
        ),
        (
            Decimal("8966.000000"),
            LATER,
            "== 0001047469-18-001219 FY2017: stored cash_from_operations 8,966M comes from "
            "0001558370-22-002013, not this filing; not compared",
            False,
        ),
        (
            None,
            None,
            "== 0001047469-18-001219 FY2017: no stored cash_from_operations for this year; "
            "nothing to compare",
            False,
        ),
    ],
    ids=["same-filing", "fractional-millions", "later-filing", "nothing-stored"],
)
def test_a_statement_is_compared_only_with_a_figure_from_the_same_filing(
    stored: Decimal | None, source: str | None, expected: str, comparable: bool
) -> None:
    assert script.comparison_header(FILING, 2017, stored, source) == (expected, comparable)

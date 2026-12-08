"""Ops 37: how nine Piotroski outcomes become a score and a band (piotroski_v2).

Every expectation is a literal. The cases are the four kinds of year found in the
2026-12-08 audit, plus the one that must NOT change: nine real failures is 0, Weak.
"""

import pytest

from app.models import SignalStatus
from formulas.engine import load_spec
from scoring.piotroski import SignalOutcome, piotroski_band, piotroski_tally

P, F, U = SignalStatus.pass_, SignalStatus.fail, SignalStatus.insufficient_data


def _outcomes(*statuses):
    assert len(statuses) == 9
    return [SignalOutcome(f"s{i}", s) for i, s in enumerate(statuses)]


@pytest.fixture(scope="module")
def spec():
    return load_spec("piotroski_v2")


def test_v2_spec_keeps_v1_signals_and_bands():
    v1, v2 = load_spec("piotroski_v1"), load_spec("piotroski_v2")
    assert v2.formula_version == "piotroski_v2"
    assert v2.raw["signals"] == v1.raw["signals"]
    assert v2.raw["bands"] == v1.raw["bands"]
    assert v2.raw["inputs"] == v1.raw["inputs"]
    assert v2.raw["aggregation"]["exact_score_requires"] == "all_signals_known"


@pytest.mark.parametrize(
    "statuses, passed, failed, unavailable, exact, low, high, band",
    [
        # complete: exact score and its band
        ((P, P, P, P, P, P, P, P, F), 8, 1, 0, 8, 8, 8, "Strong"),
        ((P, P, P, P, P, F, F, F, F), 5, 4, 0, 5, 5, 5, "Middle"),
        # nine real failures stays 0, Weak (it is known, not missing)
        ((F, F, F, F, F, F, F, F, F), 0, 9, 0, 0, 0, 0, "Weak"),
        # partial, band certain: ZTS FY2025 shape, 5 met, 1 unavailable -> 5-6, Middle
        ((P, P, P, P, P, F, F, F, U), 5, 3, 1, None, 5, 6, "Middle"),
        # partial, band uncertain: CPB FY2025 shape, 7 met, 1 unavailable -> 7-8, none
        ((P, P, P, P, P, P, P, F, U), 7, 1, 1, None, 7, 8, None),
        # partial at the bottom edge: 1 met, 1 unavailable -> 1-2 crosses Weak/Middle
        ((P, F, F, F, F, F, F, F, U), 1, 7, 1, None, 1, 2, None),
        # partial, certain Weak: 0 met, 1 unavailable -> 0-1
        ((F, F, F, F, F, F, F, F, U), 0, 8, 1, None, 0, 1, "Weak"),
        # nothing known: 0-9, no score, no band (was "0, Weak" under v1)
        ((U, U, U, U, U, U, U, U, U), 0, 0, 9, None, 0, 9, None),
    ],
)
def test_tally_and_band(spec, statuses, passed, failed, unavailable, exact, low, high, band):
    tally = piotroski_tally(_outcomes(*statuses))
    assert (tally.passed, tally.failed, tally.unavailable) == (passed, failed, unavailable)
    assert tally.exact == exact
    assert (tally.low, tally.high) == (low, high)
    assert piotroski_band(tally, spec) == band

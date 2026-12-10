"""Ops 39b: the methodology page's "How ThesisTrace adapts the F-Score" section is true.

That section tells readers the scorer divides by CLOSING (fiscal-year-end) total assets
where Piotroski's paper uses beginning-of-year or average assets, and that the dilution
test compares net shares outstanding rather than equity issued. Each case below is built
so the two methods give OPPOSITE outcomes, and asserts the closing-asset one. If the
scorer moves to the paper's denominators, these tests fail, and the methodology section
(frontend/app/methodology/[model]/narratives.tsx, PIOTROSKI_ADAPTATION) must change with
it.

`roa_positive`, `cfo_positive` and `accruals` are not pinned here on purpose: each
compares quantities over one shared positive denominator (or none), so no choice of
denominator can change its outcome.

Every figure is a literal. The ZTS figures are its filed FY2023-FY2025 values in
millions of USD (dev store, concepts_v22, checked 2026-12-10).
"""

from decimal import Decimal

import pytest

from app.models import SignalStatus
from formulas.engine import load_spec
from scoring.facts import FactLookup
from scoring.piotroski import compute_piotroski

ZTS = {
    ("net_income", 2024): Decimal("2486"),
    ("net_income", 2025): Decimal("2673"),
    ("total_assets", 2023): Decimal("14286"),
    ("total_assets", 2024): Decimal("14237"),
    ("total_assets", 2025): Decimal("15467"),
    ("revenue", 2024): Decimal("9256"),
    ("revenue", 2025): Decimal("9467"),
}


@pytest.fixture(scope="module")
def spec():
    return load_spec("piotroski_v2")


def _status(values: dict, key: str, year: int, spec) -> SignalStatus:
    outcomes = compute_piotroski(FactLookup(values, {}, {}), year, spec)
    return next(o.status for o in outcomes if o.key == key)


def test_the_zts_fixture_discriminates_between_the_two_denominators():
    """Guards the cases below: if these stop disagreeing, the tests assert nothing."""
    # ROA: closing 17.46% -> 17.28% (falls); beginning 17.40% -> 18.78% (rises).
    assert Decimal("2673") / Decimal("15467") < Decimal("2486") / Decimal("14237")
    assert Decimal("2673") / Decimal("14237") > Decimal("2486") / Decimal("14286")
    # Turnover: closing 0.6501 -> 0.6121 (falls); beginning 0.6479 -> 0.6650 (rises).
    assert Decimal("9467") / Decimal("15467") < Decimal("9256") / Decimal("14237")
    assert Decimal("9467") / Decimal("14237") > Decimal("9256") / Decimal("14286")


def test_roa_trend_uses_closing_assets_zts_fy2025(spec):
    # Beginning assets would pass this test; closing assets fail it.
    assert _status(ZTS, "roa_increasing", 2025, spec) == SignalStatus.fail


def test_asset_turnover_uses_closing_assets_zts_fy2025(spec):
    # Beginning assets (the paper's section 2.3.3) would pass; closing assets fail.
    assert _status(ZTS, "asset_turnover_increasing", 2025, spec) == SignalStatus.fail


def test_leverage_uses_closing_assets_not_average(spec):
    values = {
        ("long_term_debt", 2024): Decimal("100"),
        ("long_term_debt", 2025): Decimal("110"),
        ("total_assets", 2023): Decimal("1000"),
        ("total_assets", 2024): Decimal("1000"),
        ("total_assets", 2025): Decimal("1150"),
    }
    # Closing: 100/1000 = 0.1000 -> 110/1150 = 0.0957, leverage falls (pass).
    # Average (the paper): 100/1000 = 0.1000 -> 110/1075 = 0.1023, leverage rises (fail).
    assert _status(values, "leverage_decreasing", 2025, spec) == SignalStatus.pass_


def test_dilution_compares_net_shares_outstanding(spec):
    # A company that issued 50 shares and bought back 60 has issued equity, which the
    # paper's EQ_OFFER scores as a failure. The net count fell, so ThesisTrace passes it.
    values = {
        ("shares_outstanding", 2024): Decimal("1000"),
        ("shares_outstanding", 2025): Decimal("990"),
    }
    assert _status(values, "shares_not_diluted", 2025, spec) == SignalStatus.pass_

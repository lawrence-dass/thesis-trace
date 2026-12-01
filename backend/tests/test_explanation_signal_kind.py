"""Ops 12: a component is never described as a signal that was "met".

Altman's X1-X5 and Beneish's indices are inputs to a weighted sum. The scorers mark
a computed one `pass`, so before this story the sentence read "Signals met:
Working Capital, EBIT". The wording now comes from each spec's `signal_kind`.
Expected sentences are literals, so a change to any wording line fails here.
"""

from __future__ import annotations

from api.schemas import LensScoreOut, SignalOut
from explanation.template import _lens_sentences
from formulas.engine import load_spec

SCORED_SPECS = {
    "piotroski_v1": "condition",
    "sloan_v1": "condition",
    "altman_v1": "component",
    "beneish_v1": "component",
}


def _sig(key: str, status: str) -> SignalOut:
    return SignalOut(signal_key=key, status=status, value=None, band_label=None, provenance=[])


def _lens(model: str, formula_version: str, signals: list[SignalOut], display: str | None) -> LensScoreOut:
    return LensScoreOut(
        model=model,
        category="quality_health",
        fiscal_year=2024,
        formula_version=formula_version,
        aggregate_value=None if display is None else float(display),
        display_value=display,
        band_label=None,
        applicability="computed",
        signals=signals,
    )


def _text(lens: LensScoreOut) -> str:
    return _lens_sentences(lens)[0]


def test_every_scored_spec_declares_its_signal_kind() -> None:
    assert {v: load_spec(v).signal_kind for v in SCORED_SPECS} == SCORED_SPECS


def test_altman_components_read_as_computed_never_met() -> None:
    lens = _lens(
        "altman",
        "altman_v1",
        [_sig("x1_working_capital", "pass"), _sig("x3_ebit", "pass")],
        "3.10",
    )
    assert _text(lens) == (
        "Altman Z-Score for FY2024 is 3.10. Components computed: Working Capital, EBIT."
    )


def test_a_missing_altman_component_keeps_insufficient_data_wording() -> None:
    lens = _lens(
        "altman",
        "altman_v1",
        [_sig("x1_working_capital", "pass"), _sig("x4_market_value_equity", "insufficient_data")],
        None,
    )
    assert _text(lens) == (
        "Altman Z-Score for FY2024 could not be fully computed (some inputs were insufficient). "
        "Components computed: Working Capital. Insufficient data for: Market Value of Equity."
    )


def test_beneish_indices_read_as_computed_never_met() -> None:
    lens = _lens("beneish", "beneish_v1", [_sig("dsri", "pass"), _sig("lvgi", "pass")], "-2.50")
    assert _text(lens) == (
        "Beneish M-Score for FY2024 is -2.50. Components computed: Days Sales in Receivables, Leverage."
    )


def test_piotroski_conditions_keep_met_and_not_met_word_for_word() -> None:
    lens = _lens(
        "piotroski",
        "piotroski_v1",
        [_sig("roa_positive", "pass"), _sig("shares_not_diluted", "fail")],
        "1",
    )
    assert _text(lens) == (
        "Piotroski F-Score for FY2024 is 1. "
        "Signals met: Positive Return on Assets. Signals not met: No Share Dilution."
    )


def test_sloan_keeps_met_and_not_met() -> None:
    lens = _lens("sloan", "sloan_v1", [_sig("accruals_ratio", "fail")], "0.150000")
    assert _text(lens) == "Sloan accruals ratio for FY2024 is 0.150000. Signals not met: Accruals."


def test_an_unknown_spec_never_claims_a_signal_was_met() -> None:
    lens = _lens("piotroski", "piotroski_v999", [_sig("roa_positive", "pass")], "1")
    text = _text(lens)
    assert "met" not in text
    assert text == "Piotroski F-Score for FY2024 is 1. Components computed: Positive Return on Assets."

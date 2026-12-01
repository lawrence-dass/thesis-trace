"""The Ops 13 sweep must reject a wrong API and report it, never raise (Codex round 2).

scripts/check_component_arithmetic.py is the AC 10 verification; a checker that can pass a
wrong page, or crash instead of naming what is wrong, proves nothing. These drive its
check_api() with a stubbed API response and no database.
"""

from __future__ import annotations

import importlib.util
import json
from collections import Counter
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _sweep():
    path = ROOT / "scripts" / "check_component_arithmetic.py"
    spec = importlib.util.spec_from_file_location("check_component_arithmetic", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sweep = _sweep()


def _lens(**overrides) -> dict:
    lens = {
        "model": "altman", "fiscal_year": 2023, "signal_kind": "component", "constant_display": None,
        "aggregate_value": 1.005, "display_value": "1.00",
        "signals": [{
            "signal_key": "x1_working_capital",
            "input_display": "0.2500", "weight_display": "1.2", "contribution_display": "0.3000",
        }],
    }
    lens.update(overrides)
    return lens


def _check(monkeypatch, lens: dict, score: str = "1.005000") -> list[str]:
    stored = {
        ("TEST", "altman", 2023): (
            SimpleNamespace(aggregate_value=Decimal(score)),
            {"x1_working_capital": SimpleNamespace(
                signal_key="x1_working_capital", input_value=Decimal("0.250000"), contribution=Decimal("0.300000"),
            )},
            sweep.spec("altman_v1"),
        )
    }
    monkeypatch.setattr(sweep, "get", lambda _api, _path: {"scores": [lens]})
    failures: list[str] = []
    sweep.check_api("stub", stored, Counter(), failures)
    return failures


def test_a_correct_response_passes(monkeypatch) -> None:
    assert _check(monkeypatch, _lens()) == []


@pytest.mark.parametrize(
    ("shown", "why"),
    [
        ("1.01", "rounded half-up at a tie; half-even gives 1.00"),
        ("1", "fewer places than the rule prints"),
        ("1.005", "more places than the rule prints"),
    ],
)
def test_check_api_rejects_wrong_display_rounding_and_precision(monkeypatch, shown, why) -> None:
    failures = _check(monkeypatch, _lens(display_value=shown))
    assert failures == [f"TEST altman 2023: display_value {shown!r} != '1.00'"], why


def test_a_score_near_a_band_line_needs_the_extra_place(monkeypatch) -> None:
    """OTEX FY2013's real Altman: 2.98734 prints 2.987, because 2.99 is the Safe line."""
    assert _check(monkeypatch, _lens(aggregate_value=2.98734, display_value="2.987"), "2.987340") == []
    failures = _check(monkeypatch, _lens(aggregate_value=2.98734, display_value="2.99"), "2.987340")
    assert failures == ["TEST altman 2023: display_value '2.99' != '2.987'"]


def test_beneish_reads_its_line_from_the_real_spec() -> None:
    """beneish_v1 writes its only line, -1.78, as `above`/`below` and never `min`/`max`
    (Altman writes its lines both ways, so Altman alone cannot catch a reader that
    skips those keys). -1.7849 rounds to -1.78, which is the line, so it needs a third
    place: half-even gives -1.785."""
    edges = sweep.band_edges(sweep.spec("beneish_v1"))
    assert edges == [Decimal("-1.78"), Decimal("-1.78")]
    assert sweep.expected_display(Decimal("-1.784900"), edges) == "-1.785"


@pytest.mark.parametrize("shown", ["WRONG", "NaN", "Infinity", ""])
def test_check_api_reports_invalid_display_value_without_raising(monkeypatch, shown) -> None:
    failures = _check(monkeypatch, _lens(display_value=shown))
    assert failures == [f"TEST altman 2023: display_value {shown!r} != '1.00'"]


@pytest.mark.parametrize("aggregate", ["WRONG", float("nan"), float("inf"), None, True])
def test_an_invalid_aggregate_is_reported_without_raising(monkeypatch, aggregate) -> None:
    failures = _check(monkeypatch, _lens(aggregate_value=aggregate))
    assert failures == [f"TEST altman 2023: aggregate {aggregate!r} != stored 1.005000"]


def test_the_sweeps_display_rule_reproduces_the_formatters_literal_vectors() -> None:
    """The sweep writes the rule out independently (it must not import the formatter it
    checks). Ops 11's literal vectors are the shared answer key for both."""
    vectors = json.loads((ROOT / "backend/tests/score_format_vectors.json").read_text())
    cases = [c for c in vectors["cases"] if c["model"] != "piotroski"]
    assert len(cases) >= 10  # the key must not be empty
    for case in cases:
        edges = sweep.band_edges({"bands": {"classes": vectors["bands"][case["bands"]]}})
        exact = Decimal(str(case["value"])).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
        assert sweep.expected_display(exact, edges) == case["expected"], case["why"]

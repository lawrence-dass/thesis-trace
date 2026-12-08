"""Verification scripts need failure witnesses; these tests make no HTTP/DB calls."""

from copy import deepcopy
import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def golden_check():
    return load("check_page_against_golden")


@pytest.fixture
def pages():
    # Independent literals from the hand-verified consolidated golden entries.
    values = {
        "CPB": (2025, [("piotroski", 7, "7"), ("altman", 1.850072, "1.85"),
                       ("beneish", -2.704602, "-2.70"), ("sloan", -0.035113, "-0.04")], 0.148864),
        "QSR": (2023, [("piotroski", 6, "6"), ("altman", 1.47166, "1.47"),
                       ("beneish", None, None), ("sloan", 0.017123, "0.02")], 0.222282633),
        "ZTS": (2025, [("piotroski", 5, "5"), ("altman", 5.61532, "5.62"),
                       ("beneish", -2.447666, "-2.45"), ("sloan", -0.015553, "-0.02")], 0.18750233948230743),
    }
    result = {ticker: {
        "scores": [{"model": model, "fiscal_year": year, "aggregate_value": value, "display_value": shown,
                    "formula_version": f"{model}_v1",
                    "signals": [{"provenance": [{"canonical_concept": "total_assets", "member": None}]}]}
                   for model, value, shown in scores],
        "reverse_dcf": {"fiscal_year": year, "implied_growth": growth},
    } for ticker, (year, scores, growth) in values.items()}
    for year, values in {
        2022: [("piotroski", 5, "5"), ("altman", 2.466500, "2.47"), ("beneish", -2.700457, "-2.70"), ("sloan", -0.035893, "-0.04")],
        2023: [("piotroski", 7, "7"), ("altman", 2.624182, "2.62"), ("beneish", -2.589791, "-2.59"), ("sloan", -0.023800, "-0.02")],
        2024: [("piotroski", 4, "4"), ("altman", 1.890526, "1.89"), ("beneish", -2.498133, "-2.50"), ("sloan", -0.045286, "-0.05")],
    }.items():
        result["CPB"]["scores"].extend({"model": model, "fiscal_year": year, "aggregate_value": value,
            "display_value": shown, "formula_version": f"{model}_v1", "signals": []} for model, value, shown in values)
    result["QSR"]["scores"].extend({"model": model, "fiscal_year": 2025, "aggregate_value": value,
        "display_value": shown, "formula_version": f"{model}_v1", "signals": []} for model, value, shown in [
            ("piotroski", 6, "6"), ("altman", 1.440319, "1.44"), ("beneish", None, None), ("sloan", -0.025434, "-0.03")])
    result["QSR"]["reverse_dcf"] = {"fiscal_year": 2025, "implied_growth": 0.1702800542}
    # Ops 37: every pinned Piotroski year lacks Rising Gross Margin, so piotroski_v2
    # serves no score, the range passed..passed+1, and a band only when both share it.
    ranges = {("CPB", 2025): (7, 8, None), ("CPB", 2022): (5, 6, "Middle"), ("CPB", 2023): (7, 8, None),
              ("CPB", 2024): (4, 5, "Middle"), ("QSR", 2023): (6, 7, "Middle"),
              ("QSR", 2025): (6, 7, "Middle"), ("ZTS", 2025): (5, 6, "Middle")}
    for (ticker, year), (low, high, band) in ranges.items():
        s, = [s for s in result[ticker]["scores"] if (s["model"], s["fiscal_year"]) == ("piotroski", year)]
        s.update(aggregate_value=None, display_value=None, formula_version="piotroski_v2", band_label=band,
                 score_range={"low": low, "high": high})
    return result


def install_pages(monkeypatch, module, pages):
    monkeypatch.setattr(module, "get", lambda _api, path: deepcopy(pages[path.split("/")[2]]))


def test_golden_control_matches_literal_values(golden_check, pages, monkeypatch, capsys):
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 0
    assert "28 scores read, 0 failed" in capsys.readouterr().out


def test_a_missing_insufficient_model_is_not_a_verified_absence(golden_check, pages, monkeypatch, capsys):
    pages["QSR"]["scores"] = [s for s in pages["QSR"]["scores"] if (s["model"], s["fiscal_year"]) != ("beneish", 2023)]
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL QSR FY2023 beneish" in capsys.readouterr().out


@pytest.mark.parametrize("served", [
    {"aggregate_value": 5, "display_value": "5", "score_range": None},  # the v1 lower bound
    {"score_range": {"low": 5, "high": 7}},                              # a wrong range
    {"band_label": None},                                                # a certain band withheld
])
def test_an_incomplete_piotroski_year_must_be_served_as_its_range(golden_check, pages, monkeypatch, capsys, served):
    s, = [s for s in pages["ZTS"]["scores"] if s["model"] == "piotroski"]
    s.update(served)
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL ZTS FY2025 piotroski" in capsys.readouterr().out


def test_a_wrong_served_display_cannot_pass(golden_check, pages, monkeypatch, capsys):
    pages["CPB"]["scores"][1]["display_value"] = "999999 WRONG"
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL CPB FY2025 altman" in capsys.readouterr().out


def test_display_expectations_preserve_boundaries_and_unsigned_zero(golden_check):
    assert golden_check.expected_display("altman", 1.814, "altman_v1") == "1.814"
    assert golden_check.expected_display("altman", 1.845, "altman_v1") == "1.84"
    assert golden_check.expected_display("sloan", -0.000001, "sloan_v1") == "0.00"


def test_duplicate_model_years_cannot_hide_another_value(golden_check, pages, monkeypatch, capsys):
    pages["CPB"]["scores"].append(deepcopy(pages["CPB"]["scores"][0]))
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL CPB scores: duplicate" in capsys.readouterr().out


@pytest.mark.parametrize("broken", [[], None, "missing"])
def test_bad_scores_produce_a_named_verdict(golden_check, pages, monkeypatch, capsys, broken):
    if broken == "missing":
        del pages["CPB"]["scores"]
    else:
        pages["CPB"]["scores"] = broken
    install_pages(monkeypatch, golden_check, pages)
    failure = None
    try:
        result = golden_check.main("unused")
    except (KeyError, TypeError, IndexError) as error:
        failure = type(error).__name__
    assert failure is None, f"A crash is not a verdict: {failure}"
    assert result == 1
    assert "FAIL CPB" in capsys.readouterr().out


@pytest.mark.parametrize("broken", [{}, {"acquired_brands": None}, "http_error"])
def test_subject_read_failures_are_named_and_do_not_stop_the_sweep(monkeypatch, capsys, broken):
    module = load("verify_render_subjects")
    monkeypatch.setattr(module, "SUBJECTS", {"CPB": module.cpb, "KO": module.absent("not_reviewed")})

    def get(_api, path):
        if path == "/companies":
            return [{"ticker": "CPB"}, {"ticker": "KO"}]
        if "CPB" in path:
            if broken == "http_error":
                raise OSError("HTTP 404")
            return broken
        return {"acquired_brands": {"status": "insufficient_data", "reason_code": "not_reviewed", "brands": []}}

    monkeypatch.setattr(module, "get", get)
    failure = None
    try:
        result = module.main("unused")
    except (KeyError, TypeError, OSError) as error:
        failure = type(error).__name__
    assert failure is None, f"A crash is not a verdict: {failure}"
    assert result == 1
    output = capsys.readouterr().out
    assert "FAIL CPB" in output
    assert "PASS KO" in output


def test_empty_subject_sweep_has_a_named_failure(monkeypatch, capsys):
    module = load("verify_render_subjects")
    monkeypatch.setattr(module, "SUBJECTS", {})
    monkeypatch.setattr(module, "get", lambda *_: [])
    assert module.main("unused") == 1
    assert "FAIL" in capsys.readouterr().out


def test_empty_golden_sweep_has_a_named_failure(golden_check, monkeypatch, capsys):
    monkeypatch.setattr(golden_check, "FILERS", ())
    assert golden_check.main("unused") == 1
    assert "FAIL scores" in capsys.readouterr().out


def test_a_corrupted_switch_year_cannot_pass(golden_check, pages, monkeypatch, capsys):
    row = next(s for s in pages["CPB"]["scores"] if (s["model"], s["fiscal_year"]) == ("altman", 2024))
    row["aggregate_value"] = 999999
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL CPB FY2024 altman" in capsys.readouterr().out


def test_latest_qsr_and_its_reverse_dcf_are_checked(golden_check, pages, monkeypatch, capsys):
    row = next(s for s in pages["QSR"]["scores"] if (s["model"], s["fiscal_year"]) == ("altman", 2025))
    row["aggregate_value"] = 999999
    pages["QSR"]["reverse_dcf"]["implied_growth"] = 999999
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    output = capsys.readouterr().out
    assert "FAIL QSR FY2025 altman" in output
    assert "FAIL QSR FY2025 reverse_dcf" in output


def test_missing_switch_year_baseline_cannot_silently_shrink(golden_check, pages, monkeypatch, capsys, tmp_path):
    data = yaml.safe_load(golden_check.GOLDEN.read_text())
    data["render_checks"] = [c for c in data["render_checks"] if (c["ticker"], c["fiscal_year"]) != ("CPB", 2024)]
    incomplete = tmp_path / "incomplete.yaml"
    incomplete.write_text(yaml.safe_dump(data))
    monkeypatch.setattr(golden_check, "GOLDEN", incomplete)
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL golden coverage: missing required model years [('CPB', 2024)]" in capsys.readouterr().out


def test_latest_reverse_dcf_cannot_skip_a_year(golden_check, pages, monkeypatch, capsys):
    pages["QSR"]["reverse_dcf"]["fiscal_year"] = 2024
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL QSR FY2025 reverse_dcf: API serves FY2024" in capsys.readouterr().out


def test_latest_score_year_requires_a_baseline(golden_check, pages, monkeypatch, capsys):
    future = deepcopy(pages["QSR"]["scores"][0])
    future["fiscal_year"] = 2026
    pages["QSR"]["scores"].append(future)
    install_pages(monkeypatch, golden_check, pages)
    assert golden_check.main("unused") == 1
    assert "FAIL QSR: latest score year has no golden baseline" in capsys.readouterr().out

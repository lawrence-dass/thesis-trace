"""The null scalar member field is not evidence about the raw fact's dimensions."""

from types import SimpleNamespace

from tests.test_render_checks import load


def fact(*, derived=False):
    return SimpleNamespace(fiscal_year=2024, canonical_concept="revenue",
                           selected_from_raw_fact_id=None if derived else "raw-id",
                           derivation="assets_minus_equity" if derived else None)


def test_a_dimensioned_source_fails_even_when_the_api_member_would_be_null(capsys):
    module = load("check_consolidated_sources")
    rows = [(fact(), SimpleNamespace(dimensions={"segment-axis": "snacks"}))]
    assert module.check_sources("CPB", rows) == 1
    assert "FAIL CPB FY2024 revenue: dimensioned raw source" in capsys.readouterr().out


def test_direct_sources_are_checked_and_declared_derivations_are_distinguished(capsys):
    module = load("check_consolidated_sources")
    rows = [(fact(), SimpleNamespace(dimensions={})), (fact(derived=True), None)]
    assert len(rows) == 2
    assert module.check_sources("CPB", rows) == 0
    assert "PASS CPB: 1 direct sources, 1 declared derived facts, 0 failures" in capsys.readouterr().out


def test_an_empty_source_check_fails(capsys):
    module = load("check_consolidated_sources")
    assert module.check_sources("CPB", []) == 1
    assert "FAIL CPB: no direct canonical sources read" in capsys.readouterr().out


def test_a_missing_source_is_not_skipped(capsys):
    module = load("check_consolidated_sources")
    rows = [(fact(), None), (fact(), SimpleNamespace(dimensions={}))]
    assert module.check_sources("CPB", rows) == 1
    assert "FAIL CPB FY2024 revenue: missing direct raw source" in capsys.readouterr().out

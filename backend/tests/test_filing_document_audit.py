"""Mutation verdicts distinguish assertions from crashes."""
import importlib.util
from pathlib import Path
import pytest


@pytest.mark.parametrize("message,caught", [
    ("assert 0 == 1", True), ("AssertionError: wrong row", True),
    ("Failed: DID NOT RAISE", True), ("RuntimeError: 503 from EDGAR", False),
    ("KeyError: missing", False), ("TypeError: invalid fixture", False),
])
def test_audit_only_credits_named_assertions(tmp_path, message, caught):
    source = Path(__file__).resolve().parents[2] / "scripts/verify_filing_document_guards.py"
    spec = importlib.util.spec_from_file_location("audit", source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    report = tmp_path / "verdict.xml"
    report.write_text(f'<testsuite><testcase name="target"><failure message="{message}" /></testcase></testsuite>')
    assert mod.assertion_verdict(2, report, "target") is caught

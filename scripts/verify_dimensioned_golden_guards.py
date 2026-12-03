"""Prove Story 13.6a's dimensioned golden tests fail when the code or the data is wrong.

Run with ``make py F=scripts/verify_dimensioned_golden_guards.py``.

Same kill contract as verify_segment_payload_guards.py, whose reporter this reuses:
the named test fails in the CALL phase on an AssertionError (or DID NOT RAISE), with
no errors or skips. A case changes the TEXT one file is read as, in memory, before
anything imports it: a production module, the golden YAML, or the harness itself.
No tracked file is touched.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_segment_payload_guards import BACKEND, Reports  # noqa: E402  (adds backend to the path)

TESTS = ["tests/test_golden_dimensioned.py"]
MATCH = "test_dimensioned_figures_match_golden"
BITES = "test_a_corrupted_dimensioned_figure_is_rejected"
FORMAT = "test_the_format_rejects_anything_misspelled_missing_or_empty"
BRANDS, SEGMENTS, RUN = "brands/store.py", "segments/store.py", "pipeline/run.py"
GOLDEN, HARNESS = "tests/golden/phase1_golden.yaml", "tests/test_golden_dimensioned.py"
# The newest US-GAAP spec, found rather than named: the next mapping story adds another.
MAPPING = str(
    max(
        (BACKEND / "canonicalization/mappings/specs").glob("us-gaap_v*.yaml"),
        key=lambda path: int(path.stem.rsplit("_v", 1)[1]),
    ).relative_to(BACKEND)
)

# name -> (file, old text, new text, test that must fail)
CASES = {
    # The golden data: one wrong expectation fails the suite (AC 4).
    "golden_brand_value": (GOLDEN, "value: 620000000\n", "value: 620000001\n", MATCH),
    "golden_segment_value": (GOLDEN, "value: 5258000000\n", "value: 5258000001\n", MATCH),
    # The production path, including deleting it outright.
    "member_path_deleted": (
        RUN, "        await persist_inline_facts(session, facts, accession_number=accession_number)",
        "        pass", MATCH),
    "brand_alias_unmapped": (
        MAPPING, "        - cpb:TrademarksSnydersOfHanoverMember\n",
        "        - cpb:SomeOtherMember\n", MATCH),
    "brand_stage_skipped": (
        RUN, "brands = await materialize_brand_carrying_values(session, parsed.cik)",
        "brands = {}", MATCH),
    "segment_stage_skipped": (
        RUN, "segments = await materialize_segment_payloads(session, parsed.cik)",
        "segments = {}", MATCH),
    "figures_never_committed": (RUN, "    await session.commit()\n", "", MATCH),
    "brand_value_shifted": (
        BRANDS, "value=round_ratio(to_decimal(winner.row.value), spec.formula),",
        "value=round_ratio(to_decimal(winner.row.value) + 1, spec.formula),", MATCH),
    "segment_value_shifted": (
        SEGMENTS, "value=row.value,  # the filed amount, carried exactly",
        "value=row.value + 1,", MATCH),
    "segment_member_citation_lost": (
        SEGMENTS, "member_as_filed=row.member_as_filed,", "member_as_filed=None,", MATCH),
    # The harness itself: each check is needed.
    "stored_comparison_off": (HARNESS, "    assert not wrong, f", "    assert True, f", BITES),
    "filing_comparison_off": (
        HARNESS, '    assert found == {(_amount(figure["value"]), figure["unit"])}, (',
        "    assert True, (", BITES),
    "unrecognized_context_content_ignored": (
        HARNESS, "        if any(_has_other_context_content(c) for c in containers):",
        "        if False:", "test_independent_reader_rejects_context_qualifiers"),
    "golden_decimals_loaded_as_float": (
        HARNESS, "yaml.load(GOLDEN_FILE.read_text(), Loader=_GoldenLoader)",
        "yaml.safe_load(GOLDEN_FILE.read_text())", "test_golden_decimal_lexemes_are_preserved"),
    "golden_amount_uses_binary_float": (
        HARNESS, "    return Decimal(str(value))", "    return Decimal(float(value))",
        "test_golden_decimal_lexemes_are_preserved"),
    "only_first_instance_forwarded": (
        HARNESS, '            for i in entry["instances"]\n',
        '            for i in entry["instances"][:1]\n', "test_run_entry_forwards_every_declared_instance"),
    "last_figure_replaces_corruption_proof": (
        HARNESS, 'if f["fiscal_year"] == 2025 and (f["store"], f["member_key"], f["figure"]) in proof_keys}',
        'if f["fiscal_year"] == 2025}', "test_corruption_controls_allow_additional_valid_figures"),
    "missing_row_accepted": (
        HARNESS, "    assert len(rows) == 1, f", "    if not rows:\n        return\n    assert True, f", BITES),
    "empty_list_accepted": (
        HARNESS, '    assert entries, "no dimensioned golden entries"', "    entries = entries or []", FORMAT),
    "empty_figures_accepted": (HARNESS, "        assert entry[\"figures\"], f", "        assert True, f", FORMAT),
    "unread_figure_key_accepted": (
        HARNESS, "            assert set(figure) == FIGURE_KEYS, f", "            assert True, f", FORMAT),
}


def install_mutant(case: str) -> None:
    name, old, new, _ = CASES[case]
    target = BACKEND / name
    if target.read_text().count(old) != 1:
        raise RuntimeError(f"mutation anchor changed for {case}: {old!r}")
    read_text = Path.read_text

    def mutated_text(self, *args, **kwargs):
        text = read_text(self, *args, **kwargs)
        return text.replace(old, new) if self.resolve() == target else text

    if target.suffix == ".yaml":
        Path.read_text = mutated_text
        return
    if name == HARNESS:
        # pytest compiles test modules itself, so feed its rewriter the mutated bytes.
        read_bytes = Path.read_bytes

        def mutated_bytes(self):
            data = read_bytes(self)
            return data.replace(old.encode(), new.encode()) if self.resolve() == target else data

        Path.read_bytes = mutated_bytes
        # A cached .pyc would bypass the read.
        sys.dont_write_bytecode = True
        import _pytest.assertion.rewrite as rewrite

        rewrite._read_pyc = lambda *args, **kwargs: None
        return
    get_code = SourceFileLoader.get_code

    def mutated_code(self, fullname):
        if Path(self.path).resolve() != target:
            return get_code(self, fullname)
        source = read_text(target).replace(old, new)
        return compile(source, f"<mutated {name}: {case}>", "exec")

    SourceFileLoader.get_code = mutated_code


def run_case(case: str) -> int:
    install_mutant(case)
    expected = CASES[case][3]
    reports, output = Reports(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        result = pytest.main(["-q", "--tb=short", "-p", "no:randomly", *TESTS], plugins=[reports])
    failed = {nodeid.split("::")[-1].split("[")[0] for nodeid in reports.failures}
    if (result != pytest.ExitCode.TESTS_FAILED or reports.errors or reports.skipped
            or expected not in failed):
        print(output.getvalue()[-3000:])
        print(f"FAILED AUDIT: {case}; expected {expected}, failed {sorted(failed)}")
        return 1
    print(f"KILLED {case}: {len(reports.failures)} failing ({', '.join(sorted(failed))})")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--case":
        raise SystemExit(run_case(sys.argv[2]))
    failures = 0
    for case in CASES:
        failures += subprocess.run([sys.executable, __file__, "--case", case], check=False).returncode != 0
    if failures:
        raise SystemExit(f"{failures} mutation(s) survived")
    print(f"All {len(CASES)} dimensioned-golden mutations killed.")

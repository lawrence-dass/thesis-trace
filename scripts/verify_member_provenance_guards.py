"""Prove Story 13.7a's member-provenance tests fail when the citation code is wrong.

Run with ``make py F=scripts/verify_member_provenance_guards.py``.

Same kill contract as verify_segment_payload_guards.py, whose reporter this reuses:
the named test fails in the CALL phase on an AssertionError (or DID NOT RAISE), with
no errors or skips. A case rewrites the source of one or more production modules in
memory before import; no tracked file is touched.

Where a validator would stop a mutant by raising (an error, not a kill), the case also
switches that validator off, proving the TEST catches the wrong value on its own.

Equivalent guards remain explicit for clarity: without the early source-id check,
the outer join returns no row for a null id; axis presence is also implied by the
identity checks. Neither removal changes the output. A null raw id is handled by
the outer join, without `get(None)` or SQLAlchemy's warning. Missing objects are
NOT equivalent to exceptions: tests explicitly assert safe fallback, so removing
those guards yields a named AssertionError instead of credit for a crash.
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

TESTS = ["tests/test_member_provenance.py", "tests/test_golden_dimensioned.py"]
BUILDER, SCHEMAS = "api/member_provenance.py", "api/schemas.py"
QSR_TEST = "test_a_qsr_brand_cites_its_brand_not_its_class_member"
BROKEN = "test_a_broken_link_means_no_citation_and_no_value"
GOLDEN = "test_dimensioned_figures_match_golden"
ADDITIVE = "test_existing_provenance_only_gains_a_null_member"
CITATION_VALIDATOR = ("    if self.dimensions.get(self.axis) != self.member:", "    if False:")
FIGURE_VALIDATOR = (
    "        if self.value is not None and (self.provenance is None or self.provenance.member is None):",
    "        if False:",
)


def _drop(line: str) -> tuple[str, str]:
    return (line, "")


# name -> ([(file, old, new), ...], test that must fail)
CASES = {
    "unresolvable_reason_changed": (
        [(BUILDER, 'UNRESOLVABLE = "provenance_unresolvable"', 'UNRESOLVABLE = "review_wrong_reason"')], BROKEN),
    "one_scalar_member_key_omitted": (
        [(SCHEMAS, "from pydantic import BaseModel, model_validator",
          "from pydantic import BaseModel, model_serializer, model_validator"),
         (SCHEMAS, "\n\nclass MemberFigureOut(BaseModel):",
          '\n\n    @model_serializer(mode="wrap")\n'
          '    def _omit_one_member(self, handler):\n'
          '        result = handler(self)\n'
          '        if self.canonical_concept == "total_assets":\n'
          '            result.pop("member", None)\n'
          '        return result\n\n\nclass MemberFigureOut(BaseModel):')], ADDITIVE),
    "class_member_cited": (
        [(BUILDER, "member=dimensions[axis],", "member=fact.member_as_filed,"), (SCHEMAS, *CITATION_VALIDATOR)],
        QSR_TEST),
    "class_member_cited_golden": (
        [(BUILDER, "member=dimensions[axis],", "member=fact.member_as_filed,"), (SCHEMAS, *CITATION_VALIDATOR)],
        GOLDEN),
    "citation_validator_off": ([(SCHEMAS, *CITATION_VALIDATOR)], "test_member_citation_must_name_the_fact_s_member_on_its_axis"),
    "taxonomy_dropped": ([(BUILDER, 'xbrl_concept=f"{raw.taxonomy}:{raw.concept}",', "xbrl_concept=raw.concept,")], QSR_TEST),
    "taxonomy_dropped_golden": (
        [(BUILDER, 'xbrl_concept=f"{raw.taxonomy}:{raw.concept}",', "xbrl_concept=raw.concept,")], GOLDEN),
    "issuer_unchecked": ([(BUILDER, *_drop("        fact.issuer_cik == row.issuer_cik\n        and "))], BROKEN),
    "filing_issuer_unchecked": ([(BUILDER, *_drop("        and filing.issuer_cik == row.issuer_cik\n"))],
                                "test_the_filing_must_belong_to_the_figure_issuer"),
    "missing_member_unchecked": (
        [(BUILDER, "    if source is None:\n        return None\n", "")],
        "test_a_missing_lookup_is_an_absence_not_an_exception"),
    "missing_raw_or_filing_unchecked": (
        [(BUILDER, "    if raw is None or filing is None:\n        return None\n", "")],
        "test_a_missing_lookup_is_an_absence_not_an_exception"),
    "filed_zero_withheld": (
        [(BUILDER, "    if row.value is None:", "    if not row.value:")],
        "test_valid_contexts_and_historical_sources_are_not_withheld"),
    "period_unchecked": ([(BUILDER, *_drop("        and fact.period_end == row.period_end\n"))], BROKEN),
    "value_unchecked": ([(BUILDER, *_drop("        and fact.value == row.value\n"))], BROKEN),
    "year_unchecked": ([(BUILDER, *_drop("        and fact.fiscal_year == row.fiscal_year\n"))], BROKEN),
    "unit_unchecked": ([(BUILDER, *_drop("        and fact.unit == row.unit\n"))], BROKEN),
    "raw_unit_unchecked": ([(BUILDER, *_drop("        and raw.unit == fact.unit\n"))], BROKEN),
    "identity_unchecked": ([(BUILDER, *_drop("        and _identity_agrees(row, fact, dimensions, axis)\n"))], BROKEN),
    "normalized_context_unchecked": (
        [(BUILDER, "    if fact.context_key != normalized:", "    if False:")], BROKEN),
    "brand_measure_unchecked": (
        [(BUILDER, '    return row.figure == spec.raw.get("figure") and fact.canonical_concept in spec.raw.get("inputs", [])',
          "    return True")], BROKEN),
    "segment_identity_unchecked": (
        [(BUILDER, "        return (row.member_key, row.canonical_concept, axis) == (",
          "        return True or (row.member_key, row.canonical_concept, axis) == (")],
        "test_a_segment_must_match_the_sources_member_and_measure"),
    "raw_accession_unchecked": (
        [(BUILDER, *_drop("        and raw.accession_number == fact.accession_number\n"))], BROKEN),
    "raw_period_unchecked": ([(BUILDER, *_drop("        and raw.period_end == fact.period_end\n"))], BROKEN),
    "raw_value_unchecked": ([(BUILDER, *_drop("        and raw.value == fact.value\n"))], BROKEN),
    "raw_dimensions_unchecked": ([(BUILDER, *_drop("        and raw.dimensions == dimensions\n"))], BROKEN),
    "segment_copy_unchecked": (
        [(BUILDER, "    if (row.accession_number, row.member_as_filed) != (fact.accession_number, fact.member_as_filed):",
          "    if False:")],
        "test_a_segment_figure_cites_its_fact_and_must_agree_with_its_own_copy"),
    "figure_validator_off": ([(SCHEMAS, *FIGURE_VALIDATOR)], "test_a_value_without_a_member_citation_cannot_be_built"),
    "uncited_value_served": (
        [(BUILDER, "    if provenance is None:\n        return MemberFigureOut(value=None, reason=UNRESOLVABLE)\n", ""),
         (SCHEMAS, *FIGURE_VALIDATOR)], BROKEN),
    "own_reason_replaced": (
        [(BUILDER, "reason=row.reason or UNRESOLVABLE)", "reason=UNRESOLVABLE)")],
        "test_an_insufficient_row_keeps_its_own_reason_and_no_citation"),
    "own_reason_replaced_golden": ([(BUILDER, "reason=row.reason or UNRESOLVABLE)", "reason=UNRESOLVABLE)")], GOLDEN),
}


def install_mutant(case: str) -> None:
    edits, _ = CASES[case]
    by_file: dict[Path, list[tuple[str, str]]] = {}
    for name, old, new in edits:
        target = (BACKEND / name).resolve()
        if target.read_text().count(old) != 1:
            raise RuntimeError(f"mutation anchor changed for {case}: {old!r}")
        by_file.setdefault(target, []).append((old, new))
    get_code = SourceFileLoader.get_code

    def mutated_code(self, fullname):
        target = Path(self.path).resolve()
        if target not in by_file:
            return get_code(self, fullname)
        source = target.read_text()
        for old, new in by_file[target]:
            source = source.replace(old, new)
        return compile(source, f"<mutated {target.name}: {case}>", "exec")

    SourceFileLoader.get_code = mutated_code
    sys.dont_write_bytecode = True


def run_case(case: str) -> int:
    install_mutant(case)
    expected = CASES[case][1]
    reports, output = Reports(), io.StringIO()
    tests = [f"tests/test_read_api.py::{ADDITIVE}"] if expected == ADDITIVE else TESTS
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        result = pytest.main(["-q", "--tb=short", "-p", "no:randomly", "-p", "no:cacheprovider", *tests],
                             plugins=[reports])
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
    print(f"All {len(CASES)} member-provenance mutations killed.")

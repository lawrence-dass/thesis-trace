"""Assertion-only mutation audit for Story 13.8b; never reads dev/production.

Run sequentially with other tests: make py F=scripts/verify_disposition_guards.py.
Every case restores the original source in finally, including failed installs/runs.
"""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/disposition_data_quality.py"
OLD = "tests/test_disposition_data_quality.py"
CASES = [
    ("missing_entry", 'if r.key not in entry_keys', 'if False', OLD, "test_an_open_row_with_no_entry_is_refused"),
    ("full_unit_tolerance", 'abs(fine - coarse) * 2 <= unit', 'abs(fine - coarse) <= unit', OLD,
     "test_a_precision_pair_is_one_figure_within_half_a_coarse_unit"),
    ("hide_accepted", '"accepted": "needs_review"', '"accepted": "dismissed"', OLD,
     "test_apply_writes_each_verdict_and_a_second_apply_changes_nothing"),
    ("dismiss_unresolved", 'if current is None:', 'if False:', OLD,
     "test_dismissing_a_pair_whose_year_does_not_resolve_is_refused"),
    ("ignore_dimensions", 'dimensioned = bool(f.dimensions)', 'dimensioned = False', OLD,
     "test_the_evidence_fails_on_a_dimensioned_source_and_passes_without_one"),
    ("rewrite_on_reapply", 'changes = not ours', 'changes = True', OLD,
     "test_apply_writes_each_verdict_and_a_second_apply_changes_nothing"),
    ("unrelated_source", '(f.taxonomy, f.concept) == (r.source_taxonomy, r.source_concept)', 'True',
     "tests/test_disposition_evidence.py", "test_evidence_cannot_borrow_an_unrelated_concepts_value"),
    ("quarterly_source", 'and _is_full_year_duration(f)', '', "tests/test_disposition_evidence.py",
     "test_evidence_cannot_borrow_quarterly_values"),
    ("empty_evidence", 'if len(values) < 2:', 'if False:', "tests/test_disposition_evidence.py",
     "test_evidence_with_empty_values_is_not_a_verdict"),
    ("overwrite_manual_review", 'if ours and (row.detail.get("resolution") != resolution',
     'if False and (row.detail.get("resolution") != resolution', "tests/test_disposition_preservation.py",
     "test_later_manual_resolution_is_not_overwritten"),
    ("stale_plan", '"and status = :old_status and detail = cast(:old_detail as jsonb) "', '" "',
     "tests/test_disposition_preservation.py", "test_apply_refuses_a_stale_plan_and_rolls_back_the_batch"),
    ("skip_prewrite_evidence", 'if "--evidence" in argv and await evidence(session, date(2026, 9, 8)):',
     'if False:', "tests/test_disposition_command.py", "test_cli_evidence_failure_never_commits_dispositions"),
    ("blank_explanation", 'if not r["cause"].strip() or not r["evidence"].strip():', 'if False:',
     "tests/test_disposition_spec.py", "test_a_disposition_requires_nonempty_cause_and_evidence"),
    ("dry_run_writes", 'do_apply = "--apply" in argv', 'do_apply = True',
     "tests/test_disposition_command.py", "test_cli_dry_run_and_apply_follow_the_explicit_flag"),
    ("old_mapping", 'and c.mapping_version = :mv', '', "tests/test_disposition_current_version.py",
     "test_only_live_current_version_facts_support_closing_a_warning"),
    ("superseded_fact", 'and not c.superseded', '', "tests/test_disposition_current_version.py",
     "test_only_live_current_version_facts_support_closing_a_warning"),
    ("changed_issuer", '"and accession_number is not distinct from :old_accession "', '" "',
     "tests/test_disposition_preservation.py", "test_a_row_moved_to_another_issuer_after_planning_is_refused"),
]


def main():
    failed = 0
    for name, before, after, file, test in CASES:
        original = SOURCE.read_text()
        if original.count(before) != 1:
            print(f"FAIL {name}: mutation anchor is not unique", flush=True)
            failed += 1
            continue
        try:
            SOURCE.write_text(original.replace(before, after, 1))
            result = subprocess.run(["make", "test-one", f"T={file}::{test}"], cwd=ROOT,
                                    capture_output=True, text=True, timeout=120)
            output = result.stdout + result.stderr
            assertions = ("E       assert", "E       AssertionError", "E       Failed: DID NOT RAISE")
            caught = (result.returncode != 0 and any(a in output for a in assertions)
                      and any(test in n for n in re.findall(r"FAILED ([^\n]+)", output)))
            if caught:
                print(f"KILLED {name}: exit {result.returncode}, {test}", flush=True)
            else:
                print(f"FAIL {name}: exit {result.returncode}; no named assertion verdict\n{output[-1500:]}", flush=True)
                failed += 1
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
            failed += 1
        finally:
            SOURCE.write_text(original)
    print(f"{len(CASES) - failed}/{len(CASES)} disposition mutations killed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

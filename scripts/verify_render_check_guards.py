"""Prove the render verification fails through named assertions, not crashes.

    make py F=scripts/verify_render_check_guards.py

Each mutation is restored in finally. Run sequentially with other test/audit runs.
Only guarded make test-one targets are used; no API/provider/database sweep occurs.
The two zero-score guards overlap; removing just one is not a meaningful mutation.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PAGE = "scripts/check_page_against_golden.py"
SUBJECTS = "scripts/verify_render_subjects.py"
SOURCES = "scripts/check_consolidated_sources.py"
TESTS = "tests/test_render_checks.py"
SOURCE_TESTS = "tests/test_consolidated_source_check.py"
CASES = [
    ("subject_read_guard_removed", SUBJECTS,
     'except (OSError, KeyError, TypeError, ValueError) as error:\n            print(f"FAIL {ticker:5s}',
     'except LookupError as error:\n            print(f"FAIL {ticker:5s}', TESTS,
     "test_subject_read_failures_are_named_and_do_not_stop_the_sweep"),
    ("empty_subject_guard_removed", SUBJECTS, "if read == 0:", "if False:", TESTS,
     "test_empty_subject_sweep_has_a_named_failure"),
    ("display_unchecked", PAGE, "and shown == display", "", TESTS,
     "test_a_wrong_served_display_cannot_pass"),
    ("missing_null_score_accepted", PAGE, "s is not None and same(got, want)",
     "same(got, want) and (s is not None or want is None)", TESTS,
     "test_a_missing_insufficient_model_is_not_a_verified_absence"),
    ("duplicate_rows_accepted", PAGE, "if len(by_model) != len(scores):", "if False:", TESTS,
     "test_duplicate_model_years_cannot_hide_another_value"),
    ("display_rounding_changed", PAGE, "rounding=ROUND_HALF_EVEN", 'rounding="ROUND_HALF_UP"', TESTS,
     "test_display_expectations_preserve_boundaries_and_unsigned_zero"),
    ("source_dimensions_unchecked", SOURCES, "if raw.dimensions:", "if False:", SOURCE_TESTS,
     "test_a_dimensioned_source_fails_even_when_the_api_member_would_be_null"),
    ("empty_sources_accepted", SOURCES, "if not direct:", "if False:", SOURCE_TESTS,
     "test_an_empty_source_check_fails"),
    ("switch_years_unchecked", PAGE,
     'checks = [golden[ticker], *(c for c in extra if c["ticker"] == ticker)]',
     'checks = [golden[ticker]]', TESTS, "test_a_corrupted_switch_year_cannot_pass"),
    ("missing_baseline_accepted", PAGE, "if missing:", "if False:", TESTS,
     "test_missing_switch_year_baseline_cannot_silently_shrink"),
    ("latest_reverse_dcf_skipped", PAGE, 'elif g.get("require_reverse_dcf"):', "elif False:", TESTS,
     "test_latest_reverse_dcf_cannot_skip_a_year"),
    ("latest_year_baseline_unchecked", PAGE,
     'if max(s["fiscal_year"] for s in body["scores"]) not in {c["fiscal_year"] for c in checks}:',
     "if False:", TESTS, "test_latest_score_year_requires_a_baseline"),
]


def main() -> int:
    failures = 0
    for name, filename, before, after, test_file, test in CASES:
        path = ROOT / filename
        original = path.read_text()
        if original.count(before) != 1:
            print(f"FAIL {name}: anchor is not unique", flush=True)
            failures += 1
            continue
        try:
            path.write_text(original.replace(before, after, 1))
            try:
                result = subprocess.run(["make", "test-one", f"T={test_file}::{test}"],
                                        cwd=ROOT, text=True, capture_output=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as error:
                print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
                failures += 1
                continue
        finally:
            path.write_text(original)
        output = result.stdout + result.stderr
        failed_nodes = re.findall(r"FAILED ([^\n]+)", output)
        caught = result.returncode != 0 and "E       AssertionError" in output and any(test in n for n in failed_nodes)
        if caught:
            print(f"KILLED {name}: exit {result.returncode}, {test}", flush=True)
        else:
            print(f"FAIL {name}: exit {result.returncode}; no named assertion verdict", flush=True)
            print(output[-2000:], flush=True)
            failures += 1
    print(f"{len(CASES) - failures}/{len(CASES)} render-check mutations killed", flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())

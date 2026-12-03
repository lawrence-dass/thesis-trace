"""Prove Story 13.5c's tests fail on BEHAVIOR when each guarantee is broken.

Run with ``make py F=scripts/verify_segment_kind_guards.py``.

Same kill contract as verify_segment_payload_guards.py, whose reporter this
reuses: the named test fails in the CALL phase on an AssertionError (or DID NOT
RAISE), with no errors or skips. Each case registers a mutated in-memory copy of
one module before the tests import it. No tracked file is touched.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import subprocess
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_segment_payload_guards import BACKEND, Reports  # noqa: E402  (adds backend to the path)

TESTS = ["tests/test_segment_kinds.py"]
KINDS, RUN, CLI = "segments.kinds", "pipeline.run", "segments.__main__"
REJECTS = "test_the_loader_rejects"
STORED = "test_every_universe_filer_gets_its_one_expected_row"
RERUN = "test_a_second_run_refreshes_one_row_and_leaves_other_versions_alone"
REFRESH = "set_={c: statement.excluded[c] for c in values if c not in _KEY_COLUMNS},"


def _refresh_without(*columns: str) -> str:
    return REFRESH.replace("_KEY_COLUMNS", f"_KEY_COLUMNS | {set(columns)!r}")


# name -> (module, old text, new text, test that must fail)
CASES = {
    "payload_filer_may_have_no_entry_or_kind": (
        KINDS, "if cik not in filers or filers[cik].kind is None:", "if False:", REJECTS),
    "payload_filer_may_have_a_reason_instead": (
        KINDS, "if cik not in filers or filers[cik].kind is None:", "if cik not in filers:", REJECTS),
    "unknown_kind_accepted": (
        KINDS, "if kind is not None and kind not in KINDS:", "if False:", REJECTS),
    "unknown_reason_accepted": (
        KINDS, "if reason_code is not None and reason_code not in REASON_CODES:", "if False:", REJECTS),
    "unread_key_accepted": (KINDS, "    if unread:", "    if False:", REJECTS),
    "duplicate_filer_accepted": (KINDS, "if key in seen:", "if False:", REJECTS),
    "both_or_neither_accepted": (
        KINDS, "if (kind is None) == (reason_code is None):", "if False:", REJECTS),
    "missing_note_accepted": (
        KINDS, "if not isinstance(note, str) or not note.strip():", "if False:", REJECTS),
    "unquoted_cik_accepted": (
        KINDS, "if not isinstance(cik, str) or len(cik) != 10 or not cik.isdigit():", "if False:", REJECTS),
    "undeclared_may_default_a_kind": (
        KINDS, "if undeclared.kind is not None:", "if False:", REJECTS),
    "extra_top_level_key_accepted": (KINDS, "if set(data) != _TOP_KEYS:", "if False:", REJECTS),
    "undeclared_filer_gets_a_kind": (
        KINDS, "self.filers.get(issuer_cik, self.undeclared)",
        "self.filers.get(issuer_cik, SegmentKind('brand', None, 'x'))", STORED),
    "upsert_keeps_old_answer": (
        KINDS, REFRESH, _refresh_without("status", "kind", "reason_code"), RERUN),
    "upsert_keeps_old_note": (KINDS, REFRESH, _refresh_without("note"), RERUN),
    "upsert_keeps_old_timestamp": (KINDS, REFRESH, _refresh_without("computed_at"), RERUN),
    "pipeline_skips_the_kind": (
        RUN, "segment_kind = await materialize_segment_kind(session, parsed.cik)",
        "segment_kind = 'no_segment_axis'",
        "test_run_issuer_commits_the_kind_for_a_filer_with_no_payloads"),
    "pipeline_skips_payload_bearing_issuers": (
        RUN, "segment_kind = await materialize_segment_kind(session, parsed.cik)",
        "segment_kind = await materialize_segment_kind(session, parsed.cik)"
        " if not segments['written'] else None",
        "test_run_issuer_commits_a_kind_beside_its_filed_payloads"),
    "pipeline_commits_payloads_before_the_kind": (
        RUN, "    segment_kind = await materialize_segment_kind(session, parsed.cik)",
        "    await session.commit()\n"
        "    segment_kind = await materialize_segment_kind(session, parsed.cik)",
        "test_a_kind_write_failure_rolls_back_its_filed_payloads"),
    "make_segments_skips_filers_without_payloads": (
        CLI, '            print(f"{issuer.ticker} segment kind:',
        '                print(f"{issuer.ticker} segment kind:',
        "test_make_segments_writes_a_kind_for_every_stored_issuer"),
}


def install_mutant(case: str) -> None:
    name, old, new, _ = CASES[case]
    path = BACKEND / (name.replace(".", "/") + ".py")
    source = path.read_text()
    if source.count(old) != 1:
        raise RuntimeError(f"mutation anchor changed for {case}: {old!r}")
    package, leaf = name.rsplit(".", 1)
    module = types.ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = package
    parent = importlib.import_module(package)
    sys.modules[name] = module
    setattr(parent, leaf, module)
    exec(compile(source.replace(old, new), f"<mutated {name}: {case}>", "exec"), module.__dict__)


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
    print(f"All {len(CASES)} segment-kind mutations killed.")

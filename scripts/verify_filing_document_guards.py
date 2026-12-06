"""Assertion-only mutation audit for Ops 18a; never reads dev/production or EDGAR.

Run sequentially with other tests: make py F=scripts/verify_filing_document_guards.py.
Every case restores the original source in finally, including failed runs.
"""
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
T = "tests/test_filing_documents.py"
REPO = "backend/raw_store/repository.py"
SUB = "backend/ingestion/submissions.py"
CASES = [
    ("none_over_value", REPO,
     "primary = doc.primary_document if doc.primary_document is not None else filing.primary_document",
     "primary = doc.primary_document", T, "test_writer_never_replaces_a_known_value_with_none"),
    ("another_issuer", REPO, "select(Filing).where(Filing.issuer_cik == cik)", "select(Filing)", T,
     "test_writer_never_touches_another_issuer"),
    ("rewrite_unchanged", REPO, "if (primary, inline) == (filing.primary_document, filing.is_inline_xbrl):",
     "if False:", T, "test_writer_fills_stored_filings_and_is_idempotent"),
    ("skip_older_pages", "backend/ingestion/edgar.py",
     'for extra in (main.get("filings") or {}).get("files") or ():', "for extra in ():", T,
     "test_fetch_requests_main_json_then_each_named_page"),
    ("ignore_recent", SUB, "return recent if recent is not None else page", "return page", T,
     "test_parser_reads_recent_and_every_older_page"),
    ("blank_is_a_document", SUB, "(document.strip() or None)", "document", T,
     "test_parser_reads_recent_and_every_older_page"),
    ("zero_flag_unknown", SUB, 'if raw in (0, "0", False):', "if False:", T,
     "test_parser_reads_recent_and_every_older_page"),
    ("missing_flag_false", SUB, "    return None\n\n\ndef parse_submissions", "    return False\n\n\ndef parse_submissions",
     T, "test_parser_missing_flag_is_unknown_not_false"),
    ("fetch_failure_raises", "backend/pipeline/run.py",
     'print(f"WARN {ticker}: submissions fetch skipped: {exc}")', "raise", T,
     "test_pipeline_fetch_failure_warns_and_returns_none"),
    ("pipeline_never_applies", "backend/pipeline/run.py", "        if filing_documents is not None\n",
     "        if False\n", T, "test_run_issuer_writes_documents_in_the_same_run_and_none_leaves_them"),
    ("dry_run_writes", "scripts/filing_documents.py", 'do_apply = "--apply" in argv', "do_apply = True", T,
     "test_cli_dry_run_writes_nothing_and_apply_writes_from_the_snapshot"),
    ("prod_fetches", "scripts/prod_db.py",
     'script = [sys.executable, str(ROOT / "scripts" / "filing_documents.py")]',
     'script = [sys.executable, str(ROOT / "scripts" / "filing_documents.py"), "--fetch"]',
     "tests/test_prod_db.py", "test_filing_documents_lists_by_default_and_writes_only_with_yes"),
]

REVIEW = "tests/test_filing_document_"
CASES.extend([
    ("snapshot_error_crashes", "scripts/filing_documents.py", "except Exception as error:", "except KeyError as error:",
     REVIEW + "empty.py", "test_invalid_snapshot_is_a_named_failure_not_a_crash"),
    ("preview_issues_updates", "scripts/filing_documents.py", "dry_run=not do_apply", "dry_run=False",
     REVIEW + "preview.py", "test_dry_run_executes_no_database_writes"),
    ("preview_omits_coverage", "scripts/filing_documents.py", "await coverage(session, documents)", "None",
     REVIEW + "coverage.py", "test_dry_run_reports_coverage_and_names_missing_accessions"),
    ("empty_store_passes", "scripts/filing_documents.py", "if not issuers or not (await", "if False and not (await",
     REVIEW + "empty.py", "test_empty_backfill_fails_with_a_named_verdict"),
    ("snapshot_not_normalized", "scripts/filing_documents.py", "from ingestion.submissions import parse_filing_document",
     "from ingestion.submissions import FilingDocument as parse_filing_document", REVIEW + "snapshot.py",
     "test_blank_snapshot_document_cannot_erase_a_known_document"),
])
pipeline = (ROOT / "backend/pipeline/run.py").read_text()
start = pipeline.index("    parsed = parse_company_facts(payload)")
end = pipeline.index("    await seed_concept_mappings(session)", start)
before = pipeline[start:end]
document_block = before[before.index("    documents = ("):]
after = before.replace(document_block, "").replace(
    "    parsed = parse_company_facts(payload)\n", "    parsed = parse_company_facts(payload)\n" + document_block
)
CASES.append(("apply_before_filings_exist", "backend/pipeline/run.py", before, after,
              REVIEW + "first_run.py", "test_first_ingestion_stores_both_literal_filing_documents"))


def assertion_verdict(returncode: int, report: Path, test: str) -> bool:
    """Credit only a named assertion failure, never an execution/setup exception."""
    try:
        root = ElementTree.parse(report).getroot()
    except (OSError, ElementTree.ParseError):
        return False
    if returncode == 0 or root.find(".//error") is not None:
        return False
    for case in root.findall(".//testcase"):
        failure = case.find("failure")
        if case.get("name", "").split("[")[0] == test and failure is not None:
            if failure.get("message", "").startswith(("AssertionError", "assert ", "Failed: DID NOT RAISE")):
                return True
    return False


def main():
    failed = 0
    for name, path, before, after, file, test in CASES:
        source = ROOT / path
        original = source.read_text()
        if original.count(before) != 1:
            print(f"FAIL {name}: mutation anchor is not unique ({original.count(before)})", flush=True)
            failed += 1
            continue
        try:
            source.write_text(original.replace(before, after, 1))
            with tempfile.TemporaryDirectory(prefix="filing-doc-mut-") as directory:
                report = Path(directory) / "verdict.xml"
                result = subprocess.run(["make", "test-one", f"T={file}::{test} --junitxml={report}"], cwd=ROOT,
                                        capture_output=True, text=True, timeout=180)
                output = result.stdout + result.stderr
                caught = assertion_verdict(result.returncode, report, test)
            if caught:
                print(f"KILLED {name}: {test}", flush=True)
            else:
                print(f"FAIL {name}: exit {result.returncode}, not caught\n{output[-1200:]}", flush=True)
                failed += 1
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
            failed += 1
        finally:
            source.write_text(original)
    print(f"{len(CASES) - failed}/{len(CASES)} filing-document mutations killed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

"""Assertion-only mutation audit for Ops 18b (the citation card); reads no live data.

Run on its own (it rewrites sources): make py F=scripts/verify_citation_card_guards.py
Each case breaks one line the story exists to change, runs the test file that must catch
it, and credits only a named ASSERTION failure in that test (never a crash or a setup
error). Every case restores the original source in `finally`.
"""
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
API = "backend/api/citations.py"
BT = "tests/test_citations_api.py"
LOGIC = "frontend/app/components/ui/citations.ts"
CHIP = "frontend/app/components/ui/CitationChip.tsx"
FT = "app/components/ui/CitationChip.test.ts"
RT = "app/components/ui/CitationChip.render.test.tsx"
PAGE = "frontend/app/company/[ticker]/CompanyReport.tsx"
PT = "app/company/[ticker]/page.snapshot.test.tsx"

# (name, file, before, after, runner, test file, test name substring)
CASES = [
    ("restated_ignores_value", API, "(func.count(func.distinct(CanonicalFact.value)) > 1)",
     "(func.count(func.distinct(CanonicalFact.value)) > 99)", "py", BT, "test_citation_map_entries_are_literal"),
    ("restated_ignores_tag", API, "| (func.count(func.distinct(tag)) > 1)", "| (func.count(func.distinct(tag)) > 99)",
     "py", BT, "test_citation_map_entries_are_literal"),
    ("superseded_rows_served", API, "                CanonicalFact.superseded.is_(False),\n", "", "py", BT,
     "test_citation_map_entries_are_literal"),
    ("old_versions_served", API, "                CanonicalFact.mapping_version == MAPPING_VERSION,\n", "", "py", BT,
     "test_citation_map_entries_are_literal"),
    ("fundamentals_rule_adds", API, 'CitationRuleOut(operation="subtract", operands=list(operands))',
     'CitationRuleOut(operation="add", operands=list(operands))', "py", BT,
     "test_rules_carry_each_declared_operand_list"),
    ("operands_swapped", "backend/fundamentals/engine.py", "DERIVATION_GROSS_PROFIT: (REVENUE_CONCEPT, COST_CONCEPT),",
     "DERIVATION_GROSS_PROFIT: (COST_CONCEPT, REVENUE_CONCEPT),", "py", BT,
     "test_fundamentals_rule_operands_match_the_arithmetic"),
    ("ifrs_tag_hardcoded_to_us_gaap", API, 'source_tag=f"{taxonomy}:{concept}" if taxonomy and concept else None,',
     'source_tag=f"us-gaap:{concept}" if taxonomy and concept else None,', "py", BT,
     "test_ifrs_filing_keeps_its_taxonomy_and_form"),
    ("form_hardcoded_to_ten_k", API, "form_type=filing.form_type,", 'form_type="10-K",', "py", BT,
     "test_ifrs_filing_keeps_its_taxonomy_and_form"),
    ("any_accession_matches", LOGIC, "candidate && candidate.accession_number === chip.accessionNumber ? candidate : null",
     "candidate ?? null", "js", FT, "a different accession for the same concept and year is not a match"),
    ("restated_value_shown", LOGIC, "const trusted = fact && !fact.restated ? fact : null;", "const trusted = fact;",
     "js", FT, "a restated key shows the filing but never a value or a tag"),
    ("restated_inputs_listed", LOGIC, "derivation && !fact?.restated && (trusted || apiRule) ? index.rules[derivation] : undefined",
     "derivation ? index.rules[derivation] : undefined", "js", FT, "a restated derived key lists no inputs"),
    ("viewer_unless_false", LOGIC, "if (isInlineXbrl === true) {", "if (isInlineXbrl !== false) {", "js", FT,
     "opens a filing EDGAR does not flag Inline XBRL as the plain document"),
    ("any_document_name", LOGIC, "!/^[A-Za-z0-9._-]+$/.test(primaryDocument) || ", "", "js", FT,
     "falls back to the folder when the document is unknown or not a plain file name"),
    ("no_comparative_note", LOGIC, "if (filing && filing.fiscal_year !== chip.fiscalYear) {", "if (false) {", "js", FT,
     "path 4"),
    ("no_forty_f_note", LOGIC, 'if (filing?.form_type.startsWith("40-F")) {', "if (false) {", "js", FT, "path 3"),
    ("never_negated", LOGIC, 'negated: rule?.operation === "subtract" && i > 0,', "negated: false,", "js", FT,
     "path 2"),
    ("unavailable_reads_as_old", LOGIC, "} else if (!index.loaded) {", "} else if (false) {", "js", FT,
     "with no map at all"),
    ("escape_ignored", CHIP, 'if (e.key === "Escape") close(true);', "if (false) close(true);", "js", RT,
     "Esc closes it"),
    ("outside_click_ignored", CHIP, "!wrapperRef.current?.contains(e.target as Node) && !cardRef.current?.contains(e.target as Node)", "false", "js", RT,
     "a click outside closes it"),
    ("focus_not_returned", CHIP, "if (returnFocus) chipRef.current?.focus();", "if (false) chipRef.current?.focus();",
     "js", RT, "✕ closes it and returns focus"),
    # Each chip keeping its own open state, ignoring the provider's single open card.
    ("cards_stay_open", CHIP,
     "  const open = setOpenId ? openId === id : localOpen;\n"
     "  const setOpen = (next: boolean) => (setOpenId ? setOpenId(next ? id : null) : setLocalOpen(next));",
     "  const open = localOpen;\n  const setOpen = (next: boolean) => setLocalOpen(next);",
     "js", RT, "opening a second card closes the first"),
    ("old_derived_inputs_listed", LOGIC, "&& (trusted || apiRule)", "", "js",
     "app/components/ui/CitationFallback.test.ts", "an earlier derived citation never lists"),
    ("api_rule_inputs_from_any_filing", LOGIC,
     "(!apiRule || found.accession_number === chip.accessionNumber)", "true", "js",
     "app/components/ui/CitationFallback.test.ts", "an API-only rule lists only inputs from the chip's own filing"),
    ("missing_operand_claims_filing_absence", CHIP, '"not in the current facts"',
     '"not a filed figure this year"', "js", "app/components/ui/CitationMissing.render.test.tsx",
     "a missing operand states only"),
    ("card_back_inside_clipping_parent", CHIP, "</span>, document.body,", "</span>, wrapperRef.current!,",
     "js", "app/components/ui/CitationPortal.render.test.tsx", "the citation dialog escapes"),
    ("card_not_clamped_to_phone", "frontend/app/components/ui/citationPosition.ts",
     "Math.max(margin, Math.min(anchor.left, viewport.width - card.width - margin))", "anchor.left", "js",
     "app/components/ui/citationPosition.test.ts", "keeps a phone card inside"),
    ("report_accepts_stale_map", PAGE, "citationMap?.generation === data.generation", "Boolean(citationMap)",
     "js", PT, "rejects an older cached map even when its accession matches"),
    ("report_ignores_changes_generation", PAGE,
     '(changes.state !== "ok" || changes.generation === data.generation)', "true", "js", PT,
     "rejects a map matching overview when successful changes came from another generation"),
    ("report_reads_commits_between_queries", "backend/api/snapshot.py",
     "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY",
     "SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ ONLY", "py", "tests/test_citation_snapshot.py",
     "test_commit_between_restated_and_current_queries_cannot_mix_snapshots"),
    ("ordinary_helpers_back_in_route_exports", "frontend/app/company/[ticker]/page.tsx",
     'export { default, generateStaticParams } from "./CompanyReport";',
     'export { default, generateStaticParams, sectionFreshness } from "./CompanyReport";', "js",
     "app/routeExports.test.ts", "keeps testable report helpers out of Next route exports"),
    ("stored_decimal_through_float", API, 'value=format(fact.value, "f"),', 'value=str(float(fact.value)),',
     "py", BT, "test_citation_operand_keeps_every_stored_decimal_digit"),
    ("card_decimal_through_number", LOGIC, 'String(value).split(".")', 'String(Number(value)).split(".")',
     "js", "app/components/ui/CitationPrecision.test.ts", "preserves all six stored decimal digits"),
]


def assertion_verdict(report: Path, test: str) -> bool:
    """True only when the named test failed on an assertion (pytest or vitest JUnit)."""
    try:
        root = ElementTree.parse(report).getroot()
    except (OSError, ElementTree.ParseError):
        return False
    for case in root.iter("testcase"):
        if test not in case.get("name", ""):
            continue
        failure = case.find("failure")
        if failure is None:
            return False
        kind = failure.get("type", "") + " " + failure.get("message", "")
        return "AssertionError" in kind or failure.get("message", "").startswith(("assert ", "expected "))
    return False


def run(runner: str, file: str, report: Path) -> subprocess.CompletedProcess:
    if runner == "py":
        cmd, cwd = ["make", "test-one", f"T={file} --junitxml={report}"], ROOT
    else:
        cmd = ["npx", "vitest", "run", file, "--reporter=junit", f"--outputFile={report}"]
        cwd = ROOT / "frontend"
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300)


def main() -> int:
    failed = 0
    for name, path, before, after, runner, file, test in CASES:
        source = ROOT / path
        original = source.read_text()
        if original.count(before) != 1:
            print(f"FAIL {name}: mutation anchor is not unique ({original.count(before)})", flush=True)
            failed += 1
            continue
        try:
            source.write_text(original.replace(before, after, 1))
            with tempfile.TemporaryDirectory(prefix="citation-mut-") as directory:
                report = Path(directory) / "verdict.xml"
                result = run(runner, file, report)
                caught = result.returncode != 0 and assertion_verdict(report, test)
            if caught:
                print(f"KILLED {name}: {test}", flush=True)
            else:
                output = result.stdout + result.stderr
                print(f"FAIL {name}: exit {result.returncode}, not caught\n{output[-800:]}", flush=True)
                failed += 1
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
            failed += 1
        finally:
            source.write_text(original)
    print(f"{len(CASES) - failed}/{len(CASES)} citation-card mutations killed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

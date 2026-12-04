"""Prove the dimensioned golden tests (Stories 13.6a, 13.6b) fail when the code or the data is wrong.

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
CONTEXT = "test_a_wrong_context_is_rejected"
MISSING = "test_a_wrong_missing_figure_is_rejected"
COMPANY_WIDE = "test_a_company_wide_impairment_is_not_a_brand_or_segment_one"
UNREADABLE = "test_an_absence_does_not_skip_a_context_it_cannot_read"
NAMED = "test_a_filing_that_names_a_brand_or_another_segment_is_not_absent"
GAINED = "test_an_absent_filer_that_gains_a_row_is_rejected"
BRANDS, SEGMENTS, RUN = "brands/store.py", "segments/store.py", "pipeline/run.py"
GOLDEN, HARNESS = "tests/golden/phase1_golden.yaml", "tests/test_golden_dimensioned.py"
IMPAIRMENT_SPEC = "formulas/specs/brand_impairment_v2.yaml"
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
    # Citation verification independently covers the stored fields now, including
    # unit. Bypass BOTH comparisons to prove the negative controls reject actual
    # acceptance, rather than crediting a different assertion's message mismatch.
    "stored_comparison_off": (HARNESS, "    assert not wrong, f", "    return\n    assert not wrong, f", BITES),
    "filing_comparison_off": (
        HARNESS, '    assert found == {(_amount(figure["value"]), figure["unit"])}, (',
        "    assert True, (", BITES),
    "unrecognized_context_content_ignored": (
        HARNESS, '            "readable": not any(_has_other_context_content(c) for c in containers),',
        '            "readable": True,', "test_independent_reader_rejects_context_qualifiers"),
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
        HARNESS, '                keys = FIGURE_KEYS | ({"context"} & set(figure))\n                assert set(figure) == keys, f',
        '                keys = FIGURE_KEYS | ({"context"} & set(figure))\n                assert True, f', FORMAT),
    # 13.6c: a missing figure's keys are checked by the same rule.
    "unread_missing_figure_key_accepted": (
        HARNESS, '                keys = NO_VALUE_KEYS | ({"context"} & set(figure))\n                assert set(figure) == keys, f',
        '                keys = NO_VALUE_KEYS | ({"context"} & set(figure))\n                assert True, f', FORMAT),
    # --- Story 13.6b: the golden data ---
    "golden_reason": (
        GOLDEN, "reason: no_impairment_disclosed_for_brand\n", "reason: filer_tags_no_impairment\n", MATCH),
    "golden_two_dimension_value": (GOLDEN, "value: 6224000000\n", "value: 6224000001\n", MATCH),
    "golden_fact_count": (GOLDEN, "dimensioned_facts: 36\n", "dimensioned_facts: 35\n", MATCH),
    # The production path behind each new shape.
    "kettle_typo_era_unmapped": (
        MAPPING, "        - cpb:TrademarkssKettleMember\n", "        - cpb:SomeOtherMember\n", MATCH),
    "disclosure_first_era_unmapped": (
        MAPPING, "        - cpb:TradeNamesCarryingValueWith10OrLessExcessFairValueCoverageMember\n",
        "        - cpb:SomeOtherMember\n", MATCH),
    "impairment_stage_skipped": (
        RUN, "brand_impairments = await materialize_brand_impairments(session, parsed.cik)",
        "brand_impairments = {}", MATCH),
    "disclosure_stage_runs_the_wrong_spec": (
        RUN, "session, parsed.cik, formula_version=DISCLOSURE_FORMULA_VERSION", "session, parsed.cik", MATCH),
    "segment_kind_stage_skipped": (
        RUN, "segment_kind = await materialize_segment_kind(session, parsed.cik)",
        "segment_kind = {}", MATCH),
    "impairment_reason_swapped": (
        "brands/impairment.py", '    "filer_only": "impairment_reported_only_at_filer_level",\n    "none": "filer_tags_no_impairment",',
        '    "none": "impairment_reported_only_at_filer_level",\n    "filer_only": "filer_tags_no_impairment",', MATCH),
    # The harness: a context is compared whole.
    "context_ignored_in_the_store": (
        HARNESS, '"source dimensions": _context(figure),', '"source dimensions": source.dimensions,', CONTEXT),
    "context_ignored_in_the_filing": (
        HARNESS, "== (figure[\"filed_concept\"], members, figure", "== (figure[\"filed_concept\"], f.members, figure",
        CONTEXT),
    # The harness: a missing figure.
    "reason_comparison_off": (HARNESS, "        assert got == want, f", "        assert True, f", MISSING),
    "charged_brand_accepted": (HARNESS, "    assert not charged, f", "    assert True, f", MISSING),
    "unnamed_brand_accepted": (
        HARNESS, "    assert any(set(context.items()) <= set(f.members) for f in now), (", "    assert True, (",
        MISSING),
    "unreported_concept_accepted": (HARNESS, "    assert reported, f", "    assert True, f", MISSING),
    "charged_brands_accepted_as_filer_only": (
        HARNESS, "        assert not per_brand, f", "        assert True, f", MISSING),
    "brand_level_unproved": (
        HARNESS, "        assert set(per_brand) & set(reported), f", "        assert True, f", COMPANY_WIDE),
    "segment_charge_accepted_as_company_wide": (
        HARNESS, "        assert all(not f.members for f in reported), f", "        assert True, f", COMPANY_WIDE),
    "unreadable_context_skipped_for_a_figure": (
        HARNESS, '    assert all(f.readable and f.cik == cik for f in facts), f"{label}',
        '    assert True, f"{label}', UNREADABLE),
    "unreadable_context_skipped_for_a_filer": (
        HARNESS, '    assert all(f.readable and f.cik == cik for f in facts), f"{entry',
        '    assert True, f"{entry', UNREADABLE),
    # The harness: a filer that resolves nothing.
    "filing_count_off": (HARNESS, '    assert count == absent["dimensioned_facts"], (', "    assert True, (", NAMED),
    "filed_brand_accepted": (HARNESS, "    assert not on[BRAND_AXIS], f", "    assert True, f", NAMED),
    "filed_segment_accepted": (
        HARNESS, '    assert on[SEGMENT_AXIS] == set(absent["segment_members"]), (', "    assert True, (", NAMED),
    "stored_count_off": (
        HARNESS, '    assert stored == absent["dimensioned_facts"], (', "    assert True, (",
        "test_an_absence_rejects_duplicate_stored_facts"),
    "stored_identity_off": (
        HARNESS, "    assert found == expected, (", "    assert True, (",
        "test_an_absence_rejects_substituted_stored_facts"),
    "gained_row_accepted": (HARNESS, "        assert not rows, f", "        assert True, f", GAINED),
    "only_brand_rows_checked": (
        HARNESS, "    for table in (BrandFigure, SegmentPayload):", "    for table in (BrandFigure,):", GAINED),
    "only_segment_rows_checked": (
        HARNESS, "    for table in (BrandFigure, SegmentPayload):", "    for table in (SegmentPayload,):", GAINED),
    "segment_kind_ignored": (
        HARNESS, '    assert got == [("insufficient_data", None, absent["segment_kind_reason"])], (',
        "    assert True, (", GAINED),
    "filing_missing_from_company_facts": (
        HARNESS, '        assert instance["accession"] in accessions, (', "        assert True, (",
        "test_a_company_facts_fixture_without_the_filing_is_rejected"),
    "accession_in_metadata_accepted": (
        HARNESS, '        assert instance["accession"] in accessions, (',
        '        assert f\'"{instance["accession"]}"\' in json.dumps(payload), (',
        "test_an_accession_outside_a_fact_is_not_a_filing"),
    "missing_figure_year_ignored": (
        HARNESS, '    assert date.fromisoformat(figure["period_end"]).year == figure["fiscal_year"], (',
        "    assert True, (", "test_a_missing_figure_cannot_borrow_another_year"),
    "zero_facts_accepted": (HARNESS, '            assert absent["dimensioned_facts"] > 0, f', "            assert True, f", FORMAT),
    "qsr_level_none_accepted": (
        HARNESS, '                assert figure["level"] in ("brand", "filer_only"), f', "                assert True, f", FORMAT),
    # --- Story 13.6c: QSR's impairment is company-wide (D-x) ---
    "golden_qsr_reason_reverted": (
        GOLDEN, 'fiscal_year: 2025\n        period_end: "2025-12-31"\n'
        "        reason: impairment_reported_only_at_filer_level\n        level: filer_only\n"
        '        accession: "0001618756',
        'fiscal_year: 2025\n        period_end: "2025-12-31"\n'
        "        reason: filer_tags_no_impairment\n        level: filer_only\n"
        '        accession: "0001618756', MATCH),
    "golden_qsr_level_none": (
        GOLDEN, 'fiscal_year: 2025\n        period_end: "2025-12-31"\n'
        "        reason: impairment_reported_only_at_filer_level\n        level: filer_only\n"
        '        accession: "0001618756',
        'fiscal_year: 2025\n        period_end: "2025-12-31"\n'
        "        reason: impairment_reported_only_at_filer_level\n        level: none\n"
        '        accession: "0001618756', MATCH),
    "golden_qsr_level_brand": (
        GOLDEN, "        level: filer_only\n        accession: \"0001618756-26-000017\"\n"
        "        axis: us-gaap:StatementBusinessSegmentsAxis\n        member_as_filed: us-gaap:TradeNamesMember\n"
        "        context:\n          us-gaap:StatementBusinessSegmentsAxis: qsr:TimHortonsMember\n"
        "          us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis: us-gaap:TradeNamesMember\n"
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store",
        "        level: brand\n        accession: \"0001618756-26-000017\"\n"
        "        axis: us-gaap:StatementBusinessSegmentsAxis\n        member_as_filed: us-gaap:TradeNamesMember\n"
        "        context:\n          us-gaap:StatementBusinessSegmentsAxis: qsr:TimHortonsMember\n"
        "          us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis: us-gaap:TradeNamesMember\n"
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store", MATCH),
    "golden_qsr_context_dropped": (
        GOLDEN, "        context:\n          us-gaap:StatementBusinessSegmentsAxis: qsr:TimHortonsMember\n"
        "          us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis: us-gaap:TradeNamesMember\n"
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store",
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store", MATCH),
    "spec_qsr_level_reverted": (
        IMPAIRMENT_SPEC, '  "0001618756":  # QSR\n    level: filer_only\n',
        '  "0001618756":  # QSR\n    level: none\n', MATCH),
    "spec_version_not_bumped": (
        "brands/impairment.py", 'FORMULA_VERSION = "brand_impairment_v2"',
        'FORMULA_VERSION = "brand_impairment_v1"', MATCH),
    "missing_figure_context_ignored": (
        HARNESS, "    brand = (figure[\"axis\"], context[figure[\"axis\"]])",
        "    brand = (figure[\"axis\"], figure[\"member_as_filed\"])", "test_qsrs_missing_impairment_reads_the_brand_from_its_context"),
    "missing_figure_identity_ignored": (
        HARNESS, "        assert identity_source.dimensions == _context(figure), (",
        "        assert True, (", "test_a_missing_brand_cannot_borrow_another_brands_context"),
    "brand_formula_version_ignored": (
        HARNESS, '        query = query.where(BrandFigure.formula_version == BRAND_FORMULAS[figure["figure"]])',
        "        query = query", "test_a_brand_figure_under_another_formula_is_not_current"),
    "golden_qsr_impairment_cites_another_brand": (
        GOLDEN, "        context:\n          us-gaap:StatementBusinessSegmentsAxis: qsr:TimHortonsMember\n"
        "          us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis: us-gaap:TradeNamesMember\n"
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store",
        "        context:\n          us-gaap:StatementBusinessSegmentsAxis: qsr:BurgerKingMember\n"
        "          us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis: us-gaap:TradeNamesMember\n"
        "        filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment\n      - store", MATCH),
    "per_brand_checks_only_the_figure_axis": (
        HARNESS, "    per_brand = [f for f in impairments if set(context) & set(dict(f.members))]",
        "    per_brand = [f for f in impairments if figure[\"axis\"] in dict(f.members)]",
        "test_qsrs_missing_impairment_reads_the_brand_from_its_context"),
    "class_axis_checks_only_the_named_concept": (
        HARNESS, "    per_brand = [f for f in impairments if set(context) & set(dict(f.members))]",
        '    per_brand = [f for f in impairments if figure["axis"] in dict(f.members) or '
        '(f.concept == figure["filed_concept"] and set(context) & set(dict(f.members)))]',
        "test_qsrs_missing_impairment_reads_the_brand_from_its_context"),
    "filer_entry_dropped": (GOLDEN, "  - ticker: SHOP\n    fixture: shop_real_company_facts.json\n    instances:",
        "  - ticker: SHOPX\n    fixture: shop_real_company_facts.json\n    instances:",
        "test_every_us_gaap_filer_in_the_epic_is_pinned"),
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

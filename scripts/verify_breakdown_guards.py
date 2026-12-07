"""Assertion-only mutation audit for Ops 20; reads no live financial data.

Run alone, after stopping source edits and browser checks:
    make py F=scripts/verify_breakdown_guards.py

Each mutant must fail its named test on an assertion. Crashes, setup errors,
skips, absent reports and non-unique anchors never count as kills. The shared
runner uses the existing test-only database guards, never DATABASE_URL as a
fallback. Every mutated source is restored in finally, including interruption.
--check-anchors only reads sources; --case selects one or more named mutations.
"""

import argparse
from pathlib import Path
import subprocess
import tempfile

from verify_citation_card_guards import assertion_verdict, run

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "backend/fundamentals/engine.py"
API = "backend/api/repository.py"
VIEW = "frontend/app/components/FundamentalsBreakdown.tsx"
CARD = "frontend/app/components/Fundamentals.tsx"
BT = "tests/test_fundamentals_breakdown.py"
PT = "tests/test_breakdown_precision.py"
RT = "app/components/FundamentalsBreakdown.render.test.tsx"
ZT = "app/components/FundamentalsBreakdown.zero-revenue.render.test.tsx"

# (name, source, unique before, after, runner, test selector, assertion name)
# The first nine cases cover the original eight T6 checks, with separate zero
# and negative prior-value assertions. Mutating <= 0 to < 0 would divide by zero;
# that crash is not evidence that a test asserted the required behavior.
CASES = [
    ("step_sign_inverted", ENGINE,
     "value = _breakdown_difference(totals[to_key].value, totals[from_key].value)",
     "value = _breakdown_difference(totals[from_key].value, totals[to_key].value)",
     "py", BT, "test_ko_all_filed_matches_the_mockup_literally"),
    ("percentage_ties_round_half_even", ENGINE,
     "if remainder * 2 >= denominator:",
     "if remainder * 2 > denominator or (remainder * 2 == denominator and tenths % 2 != 0):",
     "py", BT, "test_percentages_round_half_up_away_from_zero_never_half_even"),
    ("negative_prior_change_computed", ENGINE,
     "elif prior_figure.value <= 0:", "elif prior_figure.value == 0:",
     "py", f"{BT}::test_change_from_a_zero_or_negative_base_is_withheld_with_its_reason[-50]",
     "test_change_from_a_zero_or_negative_base_is_withheld_with_its_reason[-50]"),
    ("zero_prior_change_invented", ENGINE,
     "                change_reason = LAST_YEAR_NOT_POSITIVE\n",
     '                change = "0.0"\n                change_reason = LAST_YEAR_NOT_POSITIVE\n',
     "py", f"{BT}::test_change_from_a_zero_or_negative_base_is_withheld_with_its_reason[0]",
     "test_change_from_a_zero_or_negative_base_is_withheld_with_its_reason[0]"),
    ("derived_ebit_ignored", ENGINE,
     'ebit_derived = getattr(ebit_fact, "derivation", None) == EBIT_FROM_PBT_PLUS_INTEREST',
     "ebit_derived = False", "py", BT,
     "test_zts_derived_ebit_relabels_exactly_two_rows_and_its_step_is_interest"),
    ("absent_total_advances_previous", ENGINE,
     "            ))\n            continue\n        if previous is not None:",
     "            ))\n            previous = key\n            continue\n        if previous is not None:",
     "py", BT, "test_cp_no_cost_detail_is_one_all_operating_costs_step"),
    ("missing_endpoint_step_becomes_zero", ENGINE,
     "        if from_key not in totals or to_key not in totals:\n"
     "            return BreakdownCell(value=None, pct_of_revenue=None)",
     "        if from_key not in totals or to_key not in totals:\n"
     '            return BreakdownCell(value=Decimal(0), pct_of_revenue="0.0")',
     "py", BT, "test_prior_year_missing_an_endpoint_leaves_that_step_blank_and_no_change"),
    ("step_carries_citation", ENGINE,
     "        return BreakdownCell(\n            value=value,\n",
     "        return BreakdownCell(\n            value=value,\n            figure=totals[to_key],\n",
     "py", BT, "test_ko_steps_record_their_endpoints_and_totals_cite_a_figure_per_year"),
    ("disclosure_open_by_default", VIEW,
     '<details className="group border-t border-[var(--color-border)] pt-3" data-testid="fundamentals-breakdown">',
     '<details open className="group border-t border-[var(--color-border)] pt-3" data-testid="fundamentals-breakdown">',
     "js", RT, "is a closed native disclosure with a keyboard-reachable summary"),
    # Review regressions: exact Decimal operations, honest provenance, available
    # prior-year amounts, and the normal/fallback component integration paths.
    ("negative_percentage_uses_unary_minus_at_default_precision", ENGINE,
     "result = result.copy_negate()", "result = -result", "py", PT,
     "test_negative_percentage_keeps_all_digits_and_one_decimal_at_default_precision"),
    ("negative_percentage_uses_unary_minus_at_low_precision", ENGINE,
     "result = result.copy_negate()", "result = -result", "py", PT,
     "test_negative_percentage_does_not_round_again_when_applying_its_sign"),
    ("change_difference_uses_ambient_precision", ENGINE,
     "return _percent_one_decimal(_breakdown_difference(latest, prior), prior)",
     "return _percent_one_decimal(latest - prior, prior)", "py", PT,
     "test_change_does_not_round_its_difference_before_percentage_rounding"),
    ("step_difference_uses_ambient_precision", ENGINE,
     "value = _breakdown_difference(totals[to_key].value, totals[from_key].value)",
     "value = totals[to_key].value - totals[from_key].value", "py", PT,
     "test_breakdown_signed_steps_preserve_exact_differences_at_low_precision"),
    ("canonical_derivation_erased", API,
     '            derivation=getattr(f, "derivation", None),',
     "            derivation=None,", "py", "tests/test_breakdown_provenance.py",
     "test_overview_retains_canonical_derivations_for_both_breakdown_years"),
    ("nonpositive_prior_revenue_discards_year", ENGINE,
     "        if prior_revenue is not None\n", "        if prior_revenue is not None and prior_revenue > 0\n",
     "py", "tests/test_breakdown_prior_revenue.py",
     "test_reported_nonpositive_prior_revenue_keeps_figures_and_valid_changes[0]"),
    ("missing_total_share_prints_percent_sign", VIEW,
     'pct={cell.pct_of_revenue === null ? null : `${minus(cell.pct_of_revenue)}%`}',
     'pct={cell.pct_of_revenue === null ? "%" : `${minus(cell.pct_of_revenue)}%`}',
     "js", ZT, "retains reported amounts and explains unavailable shares without printing a bare percent sign"),
    ("missing_step_share_prints_percent_sign", VIEW,
     'pct={cell.pct_of_revenue === null ? null : `${signed(cell.pct_of_revenue)}%`}',
     'pct={cell.pct_of_revenue === null ? "%" : `${signed(cell.pct_of_revenue)}%`}',
     "js", ZT, "retains reported amounts and explains unavailable shares without printing a bare percent sign"),
    ("latest_absent_change_loses_reason", ENGINE,
     "change_reason=NOT_REPORTED_THIS_YEAR if prior is not None and key in prior else None,",
     "change_reason=None,", "py", "tests/test_breakdown_absent_change.py",
     "test_latest_absent_total_explains_why_its_change_is_withheld"),
    ("normal_card_omits_breakdown", CARD,
     '          <PerDollarView data={data} perDollar={perDollar} companyName={companyName ?? "The company"} cik={cik} />\n'
     "          {breakdown}\n",
     '          <PerDollarView data={data} perDollar={perDollar} companyName={companyName ?? "The company"} cik={cik} />\n',
     "js", RT, "keeps the nine-row disclosure between the per-dollar view and market value"),
    ("fallback_disclosure_after_market_value", CARD,
     '            <StatTile label="Earnings" figure={data.earnings} cik={cik} />\n'
     "          </div>\n          {breakdown}\n"
     '          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">\n'
     '            <StatTile label="Market value" figure={data.market_value} cik={cik} />\n'
     "          </div>\n",
     '            <StatTile label="Earnings" figure={data.earnings} cik={cik} />\n'
     "          </div>\n"
     '          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">\n'
     '            <StatTile label="Market value" figure={data.market_value} cik={cik} />\n'
     "          </div>\n          {breakdown}\n",
     "js", RT, "keeps the disclosure before market value when there is no per-dollar split"),
    ("unexercised_span_label_changes", ENGINE,
     '("ebit", "earnings"): _COSTS_INTEREST_TAX,', '("ebit", "earnings"): "WRONG",',
     "py", "tests/test_breakdown_span_labels.py", "test_breakdown_span_uses_its_literal_label[ebit-earnings-False-"),
    ("table_chip_loses_its_own_derivation", VIEW,
     'derivation={cell.figure.provenance.derivation ?? null}', 'derivation={null}',
     "js", "app/components/FundamentalsBreakdown.provenance.render.test.tsx",
     "the served canonical rule stays derived when the map cannot supply it: null"),
    ("caption_reverses_signed_tax_step", VIEW,
     "Tax and other items is earnings minus profit before tax.",
     "Tax and other items is profit before tax minus earnings.",
     "js", RT, "describes the signed tax step in the same direction as its displayed amount"),
]


def write_source(source: Path, contents: str) -> None:
    source.write_text(contents)
    # Equal-sized mutants installed in the same second can otherwise reuse a
    # previous mutant's timestamp-based bytecode and test the wrong source.
    if source.suffix == ".py":
        for cache in (source.parent / "__pycache__").glob(f"{source.stem}.*.pyc"):
            cache.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-anchors", action="store_true")
    parser.add_argument("--case", action="append", choices=[case[0] for case in CASES])
    args = parser.parse_args()
    cases = [case for case in CASES if not args.case or case[0] in args.case]
    failed = 0
    for name, path, before, after, runner, file, test in cases:
        source = ROOT / path
        try:
            original = source.read_text()
        except OSError as error:
            print(f"FAIL {name}: cannot read source ({type(error).__name__})", flush=True)
            failed += 1
            continue
        count = original.count(before)
        if count != 1:
            print(f"FAIL {name}: mutation anchor is not unique ({count})", flush=True)
            failed += 1
            continue
        if args.check_anchors:
            print(f"READY {name}", flush=True)
            continue
        try:
            write_source(source, original.replace(before, after, 1))
            with tempfile.TemporaryDirectory(prefix="breakdown-mut-") as directory:
                report = Path(directory) / "verdict.xml"
                result = run(runner, file, report)
                caught = result.returncode != 0 and assertion_verdict(report, test)
            if caught:
                print(f"KILLED {name}: {test}", flush=True)
            else:
                output = result.stdout + result.stderr
                print(f"FAIL {name}: exit {result.returncode}, not an assertion kill\n{output[-800:]}", flush=True)
                failed += 1
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
            failed += 1
        finally:
            write_source(source, original)
    action = "anchors ready" if args.check_anchors else "mutations killed"
    print(f"{len(cases) - failed}/{len(cases)} breakdown {action}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

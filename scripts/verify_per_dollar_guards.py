"""Assertion-only mutation audit for Ops 19; reads no live financial data.

Run alone, after stopping source edits and browser checks:
    make py F=scripts/verify_per_dollar_guards.py

Each mutant must fail its named test on an assertion. A crash, collection error,
skipped test, missing report, or non-unique anchor never counts as a kill. Backend
tests use the existing test-only database guards; DATABASE_URL is never a fallback.
Every source is restored in finally, including on interruption. --check-anchors
checks the current source without mutating it or running any tests.
"""

import argparse
from pathlib import Path
import subprocess
import tempfile

from verify_citation_card_guards import assertion_verdict, run

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "backend/fundamentals/engine.py"
API = "backend/api/repository.py"
CARD = "frontend/app/components/Fundamentals.tsx"
BT = "tests/test_fundamentals.py"
AT = "tests/test_citations_api.py"
PT = "tests/test_per_dollar_precision.py"
RT = "app/components/Fundamentals.render.test.tsx"
LT = "app/components/Fundamentals.loss.render.test.tsx"

# (name, source, unique before, after, runner, test file, assertion test name)
# The first thirteen cases reproduce the author's stated mutation checks against
# the current exact-remainder implementation. The remaining cases pin review findings.
CASES = [
    ("floor_to_half_up", ENGINE,
     "tenths.append(int(quotient))",
     'tenths.append(int((value * 1000 / whole).to_integral_value(rounding="ROUND_HALF_UP")))',
     "py", BT, "test_per_dollar_otex_loses_the_extra_tenth_by_largest_remainder"),
    ("floor_to_truncate", ENGINE,
     "            if remainder < 0:\n                quotient -= 1\n                remainder += whole\n",
     "", "py", BT,
     "test_per_dollar_negative_part_with_a_remainder_floors_toward_negative_infinity"),
    ("smallest_remainder_gets_tenth", ENGINE,
     "key=lambda i: (-remainders[i], i)", "key=lambda i: (remainders[i], i)",
     "py", BT, "test_per_dollar_ccj_gets_the_missing_tenth_by_largest_remainder"),
    ("ties_go_to_later_part", ENGINE,
     "key=lambda i: (-remainders[i], i)", "key=lambda i: (-remainders[i], -i)",
     "py", BT, "test_per_dollar_tie_goes_to_the_earlier_part"),
    ("bar_always_true", ENGINE,
     "bar = all(value > 0 for value in values)", "bar = True",
     "py", BT, "test_per_dollar_a_loss_year_keeps_signed_rows_and_draws_no_bar"),
    ("bar_includes_zero", ENGINE,
     "bar = all(value > 0 for value in values)", "bar = all(value >= 0 for value in values)",
     "py", BT, "test_per_dollar_break_even_draws_no_bar"),
    ("absent_stage_becomes_zero", ENGINE,
     "        bar for bar in fund.waterfall if bar.stage in PER_DOLLAR_STAGES and bar.figure.value is not None\n",
     "        WaterfallBar(bar.stage, bar.bar_type, FundamentalsFigure(Decimal(0), None, None, bar.figure.reason))\n"
     "        if bar.figure.value is None else bar\n"
     "        for bar in fund.waterfall if bar.stage in PER_DOLLAR_STAGES\n",
     "py", BT, "test_per_dollar_cp_has_two_parts_and_never_a_zero_cost_part"),
    ("parts_need_not_add_up", ENGINE,
     "        if sum(values) != revenue:\n", "        if False:\n",
     "py", BT, "test_per_dollar_refuses_parts_that_do_not_add_up_to_revenue"),
    ("every_part_cites_earnings", API,
     "figure=figure_by_stage[p.stage]", 'figure=figure_by_stage["earnings"]',
     "py", AT, "test_overview_serves_per_dollar_cents_citing_what_the_waterfall_cites"),
    ("segment_width_from_amount", CARD,
     "width: `${p.cents}%`", "width: `${p.figure.value}%`",
     "js", RT, "KO: three segments sized and labelled from the served cents"),
    ("middle_definition_always_gross_profit", CARD,
     "return part.figure.provenance?.derivation === OTHER_FROM_REVENUE",
     "return false", "js", RT,
     "CP: two segments, the not-disclosed reason, and the revenue-based definition"),
    ("zero_cents_segment_drawn", CARD,
     '.filter((p) => p.cents !== "0.0")', ".filter(() => true)",
     "js", RT, "a part whose cents are 0.0 keeps its row but gets no segment"),
    ("lost_sentence_keeps_minus", CARD,
     "{unsigned(earnings.cents)}", "{earnings.cents}", "js", RT,
     "a loss year: no bar, the reason instead, signed rows and 'lost N¢'"),
    ("equal_remainders_use_recurring_division", ENGINE,
     "remainders.append(remainder)",
     "remainders.append(value * 100 / whole - Decimal(int(quotient)) * _TENTH)",
     "py", PT, "test_per_dollar_unequal_magnitudes_with_equal_remainders_use_bar_order"),
    # The exact anchor and assertion name follow the amount-sign review fix.
    ("loss_words_follow_rounded_cents", CARD,
     "const lost = earnings !== undefined && earnings.figure.value !== null && earnings.figure.value < 0;",
     'const lost = earnings !== undefined && earnings.cents.startsWith("-");',
     "js", LT, "a loss allocated zero cents still says lost"),
    ("add_up_guard_uses_ambient_precision", ENGINE,
     "context.prec = max(context.prec, _per_dollar_precision([*values, revenue]))",
     "context.prec = context.prec", "py", PT,
     "test_per_dollar_add_up_guard_ignores_low_ambient_decimal_precision"),
    ("company_name_not_passed", "frontend/app/company/[ticker]/CompanyReport.tsx",
     "          companyName={data.display_name ?? data.name}\n", "", "js",
     "app/company/[ticker]/page.fundamentals.test.tsx", "uses the overview's display name"),
    ("fundamentals_cik_not_passed", "frontend/app/company/[ticker]/CompanyReport.tsx",
     "          data={data.fundamentals}\n          cik={data.cik}\n",
     "          data={data.fundamentals}\n", "js",
     "app/company/[ticker]/page.fundamentals.test.tsx", "opens the derived middle part's inputs"),
    ("both_part_and_waterfall_values_zero", API,
     "return FundamentalsFigureOut(value=_f(figure.value), provenance=provenance)",
     "return FundamentalsFigureOut(value=0.0, provenance=provenance)", "py", AT,
     "test_overview_serves_per_dollar_cents_citing_what_the_waterfall_cites"),
    ("figure_identity_loop_gets_no_parts", ENGINE,
     "return PerDollar(parts=parts, bar=bar, bar_reason=None if bar else NEGATIVE_PART_REASON)",
     "return PerDollar(parts=[], bar=bar, bar_reason=None if bar else NEGATIVE_PART_REASON)",
     "py", BT, "test_per_dollar_part_figures_are_the_waterfall_figures"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-anchors", action="store_true")
    parser.add_argument("--case", action="append", choices=[case[0] for case in CASES])
    args = parser.parse_args()
    cases = [case for case in CASES if not args.case or case[0] in args.case]
    failed = 0
    for name, path, before, after, runner, file, test in cases:
        source = ROOT / path
        original = source.read_text()
        count = original.count(before)
        if count != 1:
            print(f"FAIL {name}: mutation anchor is not unique ({count})", flush=True)
            failed += 1
            continue
        if args.check_anchors:
            print(f"READY {name}", flush=True)
            continue
        try:
            source.write_text(original.replace(before, after, 1))
            with tempfile.TemporaryDirectory(prefix="per-dollar-mut-") as directory:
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
            source.write_text(original)
    action = "anchors ready" if args.check_anchors else "mutations killed"
    print(f"{len(cases) - failed}/{len(cases)} per-dollar {action}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

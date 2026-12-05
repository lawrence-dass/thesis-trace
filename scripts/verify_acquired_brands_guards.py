"""Deliberately break the acquired-brands path; require named assertion failures.

Run with make py F=scripts/verify_acquired_brands_guards.py. Files are restored in
finally, even on a timeout. Backend cases run only through the guarded test target.
Do not run concurrently with another test/audit in this checkout.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOGIC = "frontend/app/components/acquiredBrandsCard.ts"
COMPONENT = "frontend/app/components/AcquiredBrands.tsx"


@dataclass(frozen=True)
class Case:
    name: str
    path: str
    before: str
    after: str
    test: str
    backend: bool = False


CASES = [
    Case("unchanged_equality_removed", LOGIC,
         "owned.every((y) => cited(y.carrying) && y.carrying.value === latest.value)", "true",
         "never claims 'unchanged' when the largest brand's value moved after acquisition"),
    Case("compact_amount_replaced_with_to_fixed", LOGIC, "const amount = compactAmount(figure.value);",
         'const amount = (figure.value / 1_000_000_000).toFixed(2) + "B";',
         "rounds half-up on the rendered unit (PR #74's toFixed trap)"),
    Case("status_icon_removed", COMPONENT, "{status.icon}", "{null}",
         "brand-level filer: sentence, icon-and-words statuses, honest odd rows, the filer's own statement"),
    Case("status_words_removed", COMPONENT, "{writeDownParts(series).map((part, i) => part.figure",
         "{[].map((part, i) => part.figure",
         "brand-level filer: sentence, icon-and-words statuses, honest odd rows, the filer's own statement"),
    Case("absence_inferred_from_no_rows", "backend/api/acquired_brands.py",
         "absence = BRAND_COVERAGE.absence_for(issuer_cik)",
         'absence = __import__("brands.coverage", fromlist=["BrandAbsence"]).BrandAbsence("no_brand_intangibles", "No brand figures.")',
         "test_no_rows_means_the_declared_reason[0000021344-not_reviewed]", backend=True),
    Case("uncited_value_emitted", "backend/api/acquired_brands.py",
         "carrying=await member_figure_out(session, carrying) if carrying else None,",
         'carrying=__import__("api.schemas", fromlist=["MemberFigureOut"]).MemberFigureOut.model_construct(value=float(carrying.value) if carrying.value is not None else None, unit=carrying.unit) if carrying else None,',
         "test_an_uncited_value_is_withheld_and_caveats_and_basis_are_kept", backend=True),
    Case("disclosure_drawn_as_brand", LOGIC, "const rows = payload.brands.map((series) => {",
         "const rows = [...payload.brands, ...(payload.disclosure ? [payload.disclosure] : [])].map((series) => {",
         "sorts by latest value, keeps the stub to its own year, and puts a brand with no value last"),
    Case("unknown_impairment_treated_as_absent", LOGIC,
         'return year?.impairment?.reason ?? "impairment_not_recorded";', "return null;",
         "never turns an unresolved or missing impairment into a filed absence"),
    Case("summary_citation_removed", COMPONENT,
         '<CitedAmount key={i} figure={part.figure} cik={cik} className="font-semibold text-[var(--color-brand-link)]" />',
         "<span key={i}>{part.text}</span>",
         "links every displayed amount, including the summary, statuses and disclosure"),
    Case("disclosure_citation_removed", COMPONENT,
         '<CitedAmount figure={d.latest.carrying!} cik={cik} className="font-semibold text-[var(--color-brand-link)]" />',
         "<span>{moneyText(d.latest.carrying!)}</span>",
         "links every displayed amount, including the summary, statuses and disclosure"),
    Case("fair_value_bar_label_removed", COMPONENT,
         "<small className=\"block text-caption font-normal text-[var(--color-ink-muted)]\">fair value after a write-down</small>",
         "<small />", "labels fair value and missing separate carrying value in the visible bars"),
    Case("acquisition_dated_from_available_value", LOGIC,
         "series.years.slice(pre + 1).find((y) => !isPre(y))",
         "series.years.slice(pre + 1).find((y) => cited(y.carrying))",
         "dates acquisition from ownership even when that year's amount is withheld"),
    Case("stub_width_zero", LOGIC, "lostPct: max > 0 ? (r.lost / max) * 100 : 0,", "lostPct: 0,",
         "keeps carrying values and write-down stubs on the same literal scale"),
    Case("extra_table_rows_deleted", COMPONENT, "{extra.map((s, i) => row(s, i === 0))}", "{null}",
         "keeps the filer total and residual in the table and out of the bars"),
    Case("newest_year_effect_deleted", "frontend/app/components/ui/ScrollToNewest.tsx",
         "el.scrollLeft = el.scrollWidth;", "el.scrollLeft = 0;",
         "opens and reopens the analyst table at its newest year"),
    Case("newest_year_toggle_listener_deleted", "frontend/app/components/ui/ScrollToNewest.tsx",
         'details?.addEventListener("toggle", toNewest);', "",
         "opens and reopens the analyst table at its newest year"),
    Case("empty_aggregate_answer", LOGIC,
         "if (!shown.length) return [txt(`No cited combined brand value is shown for ${name} in FY${year}.`)];",
         "if (!shown.length) return [];", "keeps an honest answer when every carrying value is withheld"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=[c.name for c in CASES])
    args = parser.parse_args()
    cases = [c for c in CASES if not args.case or c.name in args.case]
    failures = 0
    for case in cases:
        path = ROOT / case.path
        original = path.read_text()
        if original.count(case.before) != 1:
            print(f"FAIL {case.name}: mutation anchor must occur exactly once", flush=True)
            failures += 1
            continue
        command = ["make", "test-one", f"T=tests/test_acquired_brands.py::{case.test}"] if case.backend else ["make", "web-test"]
        try:
            path.write_text(original.replace(case.before, case.after, 1))
            try:
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as error:
                failures += 1
                print(f"FAIL {case.name}: could not obtain a verdict: {error}", flush=True)
                continue
        finally:
            path.write_text(original)
        output = result.stdout + result.stderr
        # Vitest names the assertion directly. Backend mutations run ONLY their
        # target node, so another test's assertion cannot mask its exception.
        failed = re.findall(r"FAILED ([^\n]+)", output) if case.backend else re.findall(
            r" FAIL +([^\n]+)\nAssertionError:", output
        )
        caught = result.returncode != 0 and "AssertionError" in output and any(case.test in name for name in failed)
        if caught:
            first = next(name for name in failed if case.test in name)
            print(f"KILLED {case.name}: exit {result.returncode}, {first}", flush=True)
        else:
            failures += 1
            print(f"FAIL {case.name}: exit {result.returncode}; expected assertion in {case.test!r}", flush=True)
            print(output[-2500:], flush=True)
    print(f"{len(cases) - failures}/{len(cases)} acquired-brands mutations killed", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

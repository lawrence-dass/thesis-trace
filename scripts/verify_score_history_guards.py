"""Ops 21 assertion-only mutation audit; no live financial data or provider calls.

Run alone: make py F=scripts/verify_score_history_guards.py
Every named test must fail on an assertion; crashes and missing reports are FAIL.
Each source is restored, with Python bytecode invalidated, even on interruption.
"""

import argparse
from pathlib import Path
import subprocess
import tempfile

from verify_breakdown_guards import write_source
from verify_citation_card_guards import assertion_verdict, run

ROOT = Path(__file__).resolve().parents[1]
H = "backend/api/score_history.py"
R = "backend/api/repository.py"
C = "frontend/app/components/ModelTrendCard.tsx"
P = "frontend/app/company/[ticker]/CompanyReport.tsx"
BT = "tests/test_score_history.py"
FT = "app/company/[ticker]/page.trends.test.tsx"
GROUP = "groups all four models in their own sections and keeps Python's stale FY/reading/counts/strings"
BODY = "keeps every year's own explanation, caveat, trajectory, methodology and filing/market sources"
CHART = "draws separate segments at gaps, keeps outliers in range, and labels the zones at their y positions"

# name, source, unique anchor, mutation, runner, file, named assertion test
CASES = [
    ("zero_is_not_scored", H, "scored = [y for y in years if y.aggregate_value is not None]",
     "scored = [y for y in years if y.aggregate_value]", "py", BT,
     "test_zero_is_scored_and_caveat_never_alters_it"),
    ("latest_run_replaces_latest_score", H, "latest_scored_fiscal_year=scored[0].fiscal_year if scored else None,",
     "latest_scored_fiscal_year=years[0].fiscal_year if scored else None,", "py", BT,
     "test_latest_scored_year_is_not_latest_observed_and_gaps_are_explicit"),
    ("absent_calendar_years_disappear", H, "for year in range(last, first - 1, -1):",
     "for year in sorted(by_year, reverse=True):", "py", BT,
     "test_latest_scored_year_is_not_latest_observed_and_gaps_are_explicit"),
    ("stored_display_rebuilt_from_float", H, "display_value=score.display_value if score else None,",
     "display_value=str(score.aggregate_value) if score and score.aggregate_value is not None else None,",
     "py", BT, "test_overview_history_uses_stored_decimal_formatter_and_preserves_yearly_content"),
    ("stored_band_erased", H, "band_label=score.band_label if score else None,",
     "band_label=None,", "py", BT, "test_latest_scored_year_is_not_latest_observed_and_gaps_are_explicit"),
    ("historical_spec_replaced_by_current", H, "raw = spec_raw(version)",
     'raw = spec_raw(f"{model}_v1")', "py", BT,
     "test_historical_versions_keep_their_bands_and_disable_shared_shading"),
    ("mixed_bands_shaded_as_one", H, 'elif any(d["classes"] != shared["classes"] for d in definitions):',
     "elif False:", "py", BT, "test_historical_versions_keep_their_bands_and_disable_shared_shading"),
    ("streak_bridges_a_missing_year", H,
     "if year.aggregate_value is None or year.band_label != latest.band_label:\n                        break",
     "if year.aggregate_value is None or year.band_label != latest.band_label:\n                        continue",
     "py", BT, "test_band_streak_breaks_at_null_absent_year_or_changed_stored_band"),
    ("excluded_reason_becomes_insufficient", H, 'if score.applicability == "excluded_out_of_scope":',
     "if False:", "py", BT, "test_never_scored_and_excluded_have_no_invented_scored_fy"),
    ("overview_omits_history", R, "model_histories=histories_for_scores(scores, _spec_raw),",
     "model_histories=[],", "py", "tests/test_overview_query_count.py",
     "test_overview_query_count_does_not_grow_with_history"),
    ("headline_uses_newest_unscored_year", C,
     "const latest = history.years.find((y) => y.fiscal_year === history.latest_scored_fiscal_year);",
     "const latest = history.latest_scored_fiscal_year === null ? undefined : history.years[0];",
     "js", FT, GROUP),
    ("chart_bridges_null_year", C, "      segment = [];", "      // deliberately retain the previous segment",
     "js", FT, CHART),
    ("chart_domain_drops_extreme_scores", C,
     "const low = Math.min(...values, ...edges, domain[0]);\n  const high = Math.max(...values, ...edges, domain[1]);",
     "const low = Math.min(...edges, domain[0]);\n  const high = Math.max(...edges, domain[1]);",
     "js", FT, CHART),
    ("chart_omits_positioned_zone_labels", C,
     '<text x="510" y={labelY} dominantBaseline="middle" fontSize="11" fill="var(--color-ink-muted)">{band.label}</text>',
     '<text x="510" y={labelY} dominantBaseline="middle" fontSize="11" fill="var(--color-ink-muted)">WRONG</text>',
     "js", FT, CHART),
    ("chart_shrinks_phone_labels", C, 'className="block w-full min-w-[720px]"',
     'className="block w-full"', "js", FT, CHART),
    ("history_open_by_default", C, '<details className="group/history border-t border-[var(--color-border)] pt-3">',
     '<details open className="group/history border-t border-[var(--color-border)] pt-3">',
     "js", FT, GROUP),
    ("history_counts_recomputed_by_frontend", C,
     "See every year ({history.scored_count} scored of {history.total_count})",
     "See every year ({lenses.length} scored of {lenses.length})", "js", FT, GROUP),
    ("yearly_content_loses_cik", P, "<SignalBreakdown lens={lens} cik={cik} />",
     "<SignalBreakdown lens={lens} />", "js", FT, BODY),
    ("yearly_explanation_uses_wrong_year", P,
     'explanation={explanationByModel.get(`${lens.model}-${lens.fiscal_year}`)?.text}\n          cik={data.cik}',
     'explanation={explanationByModel.get(`${lens.model}-2025`)?.text}\n          cik={data.cik}',
     "js", FT, BODY),
    ("yearly_caveat_erased", P,
     '{showsCaveatReason(lens) ? <p className=', '{false ? <p className=', "js", FT, BODY),
    ("yearly_methodology_link_lost", P, 'href={`/methodology/${lens.model}`} className=',
     'href="/methodology/WRONG" className=', "js", FT, BODY),
    ("old_api_years_disappear", P,
     "...lenses.filter((lens) => !historyModels.has(lens.model)).map((lens) => (",
     "...lenses.filter(() => false).map((lens) => (", "js", FT,
     "keeps the existing yearly cards when the old API lacks history metadata"),
    ("trend_line_is_flat_while_points_are_not", C,
     'else segment.push(`${x(i)},${y(year.aggregate_value)}`);',
     'else segment.push(`${x(i)},${y(values[0])}`);', "js", FT, CHART),
    ("point_tooltip_reformats_the_score", C,
     '<title>{`FY${year.fiscal_year}: ${year.display_value}; ${year.band_label ?? "No stored band"}`}</title>',
     '<title>{`FY${year.fiscal_year}: ${year.aggregate_value?.toFixed(2)}; ${year.band_label ?? "No stored band"}`}</title>',
     "js", FT, CHART),
    ("headline_reformats_the_score", C, "{scoreText(latest)}</span>",
     "{latest.aggregate_value?.toFixed(2)}</span>", "js", FT, GROUP),
    ("year_table_reformats_the_score", C, '{scoreText(year) ?? "—"}</span>',
     '{year.aggregate_value?.toFixed(2) ?? "—"}</span>', "js", FT, GROUP),
    ("year_accessible_name_loses_score_and_band", C, "aria-label={rowName}",
     'aria-label={`FY${year.fiscal_year} ${label} breakdown`}', "js", FT, BODY),
    ("historical_formula_version_is_hidden", C,
     "Formula version: {year.formula_version}", "Formula version: WRONG", "js", FT, BODY),
    ("never_scored_headline_uses_synthetic_latest_slot", C,
     "const latestStored = history.years.find((year) => year.formula_version !== null);",
     "const latestStored = history.years[0];", "js", FT,
     "dates an older excluded run separately from a later missing run without a fabricated score or chart"),
    ("known_exclusion_reading_uses_synthetic_latest_slot", H,
     'reading = f"No scored year is available. FY{latest_run.fiscal_year}: " + _missing_reason(latest_run)',
     'reading = "No scored year is available. " + years[0].missing_reason', "py", BT,
     "test_never_scored_and_excluded_have_no_invented_scored_fy"),
    ("single_year_duplicates_axis_label", C,
     '{years.length === 1 ? <text x="252"', '{false ? <text x="252"', "js", FT,
     "centres the one year label with a single-year score"),
    ("compressed_zone_labels_are_not_separated", C,
     '  zones.forEach((zone, i) => {\n'
     '    zone.labelY = Math.max(zone.centre, i === 0 ? 22 : zones[i - 1].labelY + 16);\n'
     '  });\n'
     '  for (let i = zones.length - 1; i >= 0; i--) {\n'
     '    zones[i].labelY = Math.min(zones[i].labelY, i === zones.length - 1 ? 140 : zones[i + 1].labelY - 16);\n'
     '  }',
     '  // Zone labels deliberately overlap at their original centres.', "js", FT,
     "separates compressed band labels for a literal large outlier without moving their zone centres or clipping scores"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-anchors", action="store_true")
    parser.add_argument("--case", action="append", choices=[c[0] for c in CASES])
    args = parser.parse_args()
    cases = [c for c in CASES if not args.case or c[0] in args.case]
    failed = 0
    for name, path, before, after, runner, test_file, test in cases:
        source = ROOT / path
        original = source.read_text()
        count = original.count(before)
        if count != 1:
            print(f"FAIL {name}: anchor count {count}", flush=True)
            failed += 1
            continue
        if args.check_anchors:
            print(f"READY {name}", flush=True)
            continue
        try:
            write_source(source, original.replace(before, after, 1))
            with tempfile.TemporaryDirectory(prefix="score-history-mut-") as directory:
                report = Path(directory) / "verdict.xml"
                result = run(runner, test_file, report)
                caught = result.returncode != 0 and assertion_verdict(report, test)
            if caught:
                print(f"KILLED {name}: {test}", flush=True)
            else:
                print(f"FAIL {name}: exit {result.returncode}; no named assertion verdict\n"
                      f"{(result.stdout + result.stderr)[-1000:]}", flush=True)
                failed += 1
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {name}: no verdict ({type(error).__name__})", flush=True)
            failed += 1
        finally:
            write_source(source, original)
    result = "anchors ready" if args.check_anchors else "mutations killed"
    print(f"{len(cases) - failed}/{len(cases)} score-history {result}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())

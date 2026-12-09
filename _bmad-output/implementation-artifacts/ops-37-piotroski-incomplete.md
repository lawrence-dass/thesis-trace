# Ops 37: an incomplete Piotroski score never shows a definite number

Status: review
Date: 2026-12-08
Issue: closes #241 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

The F-Score counts passing tests and assigns a band whatever the coverage
(`scoring/piotroski.py:115-124`, `scoring/runner.py:121-152`). An unavailable test counts
as a failure in effect, so a partial year shows a lower bound as if it were exact, and a
year with all nine tests unavailable shows **0, Weak**. Accuracy audit finding 1
(`docs/v1-release-accuracy-audit.md`), verified locally 2026-12-08: of 210 company-years
(NKE excluded), 85 are complete, 77 partial with a certain band, 41 partial with an
uncertain band, 7 with nothing known. Six of the 13 latest-year headlines are partial.

**Rule (Lawrence, 2026-12-08, option "range + band if certain"):** a complete year keeps
its exact score and band. An incomplete year shows no exact score. It shows the possible
scores, from passes to passes plus unavailable, and how many tests are unavailable. It
shows a band only when every possible score falls in that band. Nothing known means
insufficient data.

## Boundaries

- The nine tests, their inputs and the band cutoffs do not change. Only how the total and
  band are formed from the nine outcomes changes. Ops 39a/39b own the test definitions.
- A new spec version (`piotroski_v2`) records the changed aggregation policy. One new
  version only; a second one is a split trigger.
- Altman, Beneish and Sloan are untouched (each already has one aggregate or none).
- Production data changes only through `make prod-*` targets, one step at a time, with an
  explicit yes before each write.

## Acceptance criteria

1. **Spec.** `piotroski_v2.yaml` has v1's signals and bands, plus a stated aggregation
   policy: exact score only when all nine tests are known; otherwise a range
   `[passes, passes + unavailable]`; band only when both ends fall in one band.
2. **Stored runs.** A Piotroski run stores `aggregate_value` only when complete, and a
   band only when certain under AC 1. Pass, fail and unavailable counts are derivable from
   the stored results without recomputation by the frontend.
3. **API.** Every response carrying a Piotroski score (overview verdicts and lenses,
   history, comparison, what-changed) also carries the passed, failed and unavailable
   counts and, when incomplete, the range. Complete years serve exactly what they serve
   today (literal regression values).
4. **Pages.** A partial year reads like "5–6 · 1 test unavailable" with its band when
   certain (ZTS FY2025: Middle) and no band when not. A nothing-known year reads
   "Insufficient data" and lists the nine tests. A complete year with nine real failures
   still reads 0, Weak. This holds on the report headline, lens row, verdict glyph, trend
   card, year table and comparison.
5. **Downstream.** Streaks count a year only when its band is known. Trend arrows never
   compare a range as a number. What-changed reports a coverage change, not a score drop
   to nothing. Explanations describe the range. Rewards/risks keep skipping a year
   with no exact score: letting a certain band through needs a rewards_risks spec
   change (a second spec version, so a split), and no latest year needs it today:
   every incomplete latest year is Middle or uncertain, and Middle yields no
   reward or risk. Deferred to the backlog.
6. **README.** The "Missing signals are explicit" row describes the new behaviour (the
   #241 comment).
7. **Live verification.** After a dev rescore, the seven nothing-known years (BCE FY2015,
   CCJ FY2015, CP FY2007, OTEX FY2006, QSR FY2011, SHOP FY2014, SU FY2015), ZTS FY2025
   and CPB's latest year render correctly in a browser. Recorded in
   `engineering-findings.yaml`.
8. **Checks after the last edit** (`make test`, `make lint`, `make web-test`), with each
   key line mutated and the catching test named in the PR body.

## Tasks

- [x] T1 Spec v2 + aggregation functions in `scoring/piotroski.py`, unit tests with literal
      expectations (complete, partial-certain, partial-uncertain, nothing known, 9 fails).
- [x] T2 Runner stores per AC 2; methodology/version references move to v2.
- [x] T2b Golden `render_checks` and `scripts/check_page_against_golden.py` accept a
      range: all six required years (CPB FY2022-25, QSR FY2025, ZTS FY2025) lack the
      gross-margin test, so their pinned `f_score` values are lower bounds.
- [x] T3 API: counts and range on every Piotroski-carrying schema (AC 3).
- [x] T4 Downstream: history streaks, trajectory, what-changed, rewards/risks,
      explanation template (AC 5).
- [x] T5 Frontend surfaces (AC 4) with tests.
- [x] T6 README row (AC 6); commit the two audit docs on this branch.
- [x] T7 Dev rescore and browser check of the AC 7 years; record the finding.
- [x] T8 Checks after the last edit, mutations, PR closing #241, Codex one-liner.
- [x] T9 After merge, with a yes for each step: production deploy and rescore, then
      verify the seven years on the production API. Done 2026-12-08; results are in
      `engineering-findings.yaml` (`production_verification`).

## Verification

Recorded in `engineering-findings.yaml` (`piotroski_total_counted_unknown_tests_as_failures`).
Two things the browser check found, both fixed on this branch: the seven "0, Weak" years
were stale v1 runs `make rescore` never reached (its historical repair now selects current
v1 runs missed by the normal scoring loop), and a range year showed "No prior year" beside it (a range year and the next year
now carry no trend arrow). Suite counts and mutations are in the PR body.

## Review focus

- `scoring/rescore.py::_restore_stale_piotroski` runs on production at T9: it re-scores
  only current `piotroski_v1` runs missed by the normal scoring loop, and prints a skip
  message for a year with no canonical fact left.
- `has_result` replaced `aggregate_value is not None` in verdict selection, history and
  streaks; a missed caller would headline an older complete year over a newer range.
- The history chart's range bar and the verdict glyph's dashed spoke are visual: checked
  on ZTS and CPB in a browser only, not by a screenshot test.
- Not verified: production (T9), and what-changed volume there (dev: OTEX only).

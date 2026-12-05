---
baseline_commit: 104147e
---

# Story 13.8a: Every filer rendered, chosen by code path

Status: review

GitHub: #189 (milestone M2: Page ready, due 2027-01-08). Estimate 1 day.

## Story

As Lawrence (investor),
I want the feature verified in a real browser across the filers that exercise different paths,
so that the epic closes on evidence rather than on a green suite.

## Scope boundary (read first)

**One outcome: Epic 13's page is verified in a browser for every path a filer can take, and every
defect that verification finds has been routed somewhere.** This is a verification story. It adds
one subject-check script and one findings record, and changes product code only to fix a defect in a
surface this epic built.

**Decisions:**

- **D-ad, dev only (Lawrence, 2026-12-04).** Verify against the dev store on `make api` / `make web`.
  Production is NOT rendered here: #201 is merged but not deployed (Render auto-deploy is off), and
  the production render belongs to M3's release. Do not deploy, and do not touch the production DB.
- **D-ae, reuse 13.7b's evidence, fill the gaps.** `story_13_7b_render` and 13.7b's Codex review
  already rendered CPB, QSR, ZTS, OTEX, BCE and KO at 360/390 px in both themes, keyboard included.
  This story does not repeat that sweep. It adds what is missing: **SHOP and CP** (the two absence
  paths not yet rendered), **desktop width** for all subjects, **the other five page sections**
  (the "nothing else regressed" clause), and **CPB's non-calendar year end**. It re-renders the
  already-covered subjects once at desktop width against current `main`, because 13.7b's Codex
  fixes landed after the first render.
- **D-af, the tag switches are checked where they are visible (Lawrence, 2026-12-04, option A).**
  CPB's two switches (`cpb_segment_members_stable_but_tags_switch`: segment operating income
  FY2024→FY2025, segment capex FY2023→FY2024) are in **segment** figures, and no page surface renders
  segment figures. The Acquired Brands section reads only `segment_kind`. So the browser can't show
  them. What it can show is that the switches did not leak into **consolidated** figures (Story 13.1's
  contamination guard): CPB's Past Performance and Financial Health figures for FY2022-FY2025 must
  equal the golden values. Evidence correction (Codex, 2026-12-04): the existing `dimensioned`
  golden entries pin segment revenue, not these operating-income/capex switches. The switches
  have literal old/new-tag and canonicalization tests in `test_segment_mapping.py`, plus the
  earlier 13.5a spot-check record. Record those limits rather than claiming a segment render.

## Acceptance Criteria

1. **Every subject is chosen by the path it exercises, and that is checked, not assumed.** A script
   reads each subject's overview payload and fails unless each one reaches its intended path:
   CPB `ok` + brand-level impairment + disclosure; QSR `ok` + `filer_only` + segment kind `brand`;
   ZTS `ok` + a single `aggregate` row; OTEX, SHOP and CP `insufficient_data` /
   `no_brand_intangibles`; BCE `insufficient_data` / `out_of_scope_ifrs`; KO `insufficient_data` /
   `not_reviewed`. It exits non-zero if it reads no subjects or any subject is missing
   (`check_explanation_wording.py` pattern, 2026-12-01 learning).
2. **All six US-GAAP filers are rendered live**: QSR (brands as segments, the lead case), CPB
   (intangibles axis, non-calendar year end), ZTS (geographic segments, aggregate only), and OTEX,
   SHOP and CP, each showing its honest absence card. Each is rendered at 1280 px. SHOP and CP are
   also rendered at 360 px in light and dark mode, plus a keyboard pass (Tab reaches the section's nav link and any
   Term).
3. **At least one IFRS filer (BCE) shows the out-of-scope path correctly.** BCE/SU/CCJ being out of
   scope is designed behaviour, not a defect.
4. **Nothing else regressed.** For every subject, each of the other five sections (Overview,
   Valuation, Past Performance, Financial Health, Integrity & Evidence) renders with content. No
   console errors, no hydration errors. Every nav link lands on a unique anchor. For CPB, QSR and ZTS
   (the filers whose dimensioned facts could contaminate consolidated ones), the Past Performance
   and Financial Health figures shown for their latest fiscal year match `phase1_golden.yaml`.
5. **CPB's year end is labelled correctly.** CPB's fiscal year ends in late July/early August
   (52/53 weeks). The Acquired Brands year table, its `FreshnessNote` and Financial Health all name
   the same fiscal year for the same period end, with no off-by-one against the period-end date.
   *(Amended 2026-12-04 by Lawrence, review F5: "Past Performance" became "Financial Health".
   Past Performance shows a fiscal year only when an earlier scored state exists, and CPB's is
   `no_prior_state`, so it carries no year/date pair to compare.)*
6. **CPB's tag switches are checked per D-af.** The consolidated figures across the switch years
   (FY2022-FY2025) match golden values. The finding records that segment figures are not a rendered
   surface. Cite the actual mapping tests and earlier spot-check record; do not attribute these
   two switches to the revenue-only golden entries (evidence correction above).
7. **Defects are routed by where they live.** A defect in a surface this epic built (the Acquired
   Brands section, 13.7a citations, `brand_coverage_v1`) is fixed in this story, with a test that
   fails without the fix. A defect in a pre-existing surface is recorded in
   `engineering-findings.yaml` with its reachability assessed. It is fixed here only if it is
   user-facing AND caused by this epic's changes. Anything else becomes a backlog item, not a
   frozen-list item (release plan rule 2). The exception is a wrong figure or a broken page: those
   join the list, and Lawrence is told at once.
8. **Every defect is dispositioned before the story closes.** None is left merely noticed. The
   findings record lists each one with its disposition: fixed (commit), recorded (finding key), or
   backlog (where). The two already-deferred items, the phone-width Financial Health overflow and
   13.7a's one-SELECT-per-brand-value, are re-confirmed and listed. `data_quality_issues` rows are
   13.8b's, and a row seen during rendering is noted for 13.8b, not dispositioned here.

## Tasks / Subtasks

- [x] **1. Subject check script** (AC 1): `scripts/verify_render_subjects.py`, run with
      `make py F=scripts/verify_render_subjects.py`. Reads `GET /api/companies/{ticker}` (the
      `/api` prefix matters, see the 2026-10-08 learning) from `make api`. Asserts the path per
      subject listed in AC 1 with literal expectations. Reads fields by key, never `.get(..., [])`.
      Prints a named PASS/FAIL line per subject and exits non-zero on any FAIL or on zero subjects
      read. Positive control: CPB must have at least one brand row.
- [x] **2. Start servers** on `make api` (:8001) and `make web` (:3001), never :8000. If a port is
      taken, check `lsof -iTCP:<port>` before assuming anything. Run task 1 and save its output for
      the PR body.
- [x] **3. Render the gap subjects** (AC 2, 3): SHOP and CP at 1280 px, then at 360 px in light and
      dark. Keyboard pass on each. Check the absence card's wording against
      `brand_coverage_v1.yaml`'s declared reason, and that no number appears in the section.
- [x] **4. Desktop re-render of the covered subjects** (AC 2, 3): CPB, QSR, ZTS, OTEX, BCE and KO at
      1280 px against current `main` (Codex's 13.7b fixes included). Confirm the 13.7b findings
      still hold: the sentence, bars, status icon + words, the accordion and the disclosure callout.
- [x] **5. Regression sweep** (AC 4): for all eight subjects (task 3 + task 4), each of the five
      other sections has content. Read the console for errors (filter for `error|hydrat`). Click
      every nav link once. For CPB, QSR and ZTS, compare the latest-year Past Performance and
      Financial Health figures on the page with `phase1_golden.yaml` (literal values, written into
      the findings record).
- [x] **6. CPB year end and tag switches** (AC 5, 6): check the fiscal-year labels against
      `period_end` in CPB's overview payload in the three places named in AC 5. Compare CPB's
      consolidated FY2022-FY2025 figures with golden. Write the D-af record, citing the 13.5a/13.6b
      evidence names (the golden `dimensioned` block covers revenue, not the two switches).
      AC 6 passes. AC 5 (amended, F5) passes: Acquired Brands and Financial Health each read
      "FY2025 data, as of 2025-08-03", and no other date appears in either section.
- [x] **7. Fix any epic-built defect** (none found; no product code changed) (AC 7): one commit each, with a test that fails without the fix
      (mutate the fix, confirm the failure, restore). If a fix needs a second spec/mapping version or
      grows past half a day, stop and propose a split (story workflow rule 2).
- [x] **8. Record and disposition** (AC 6, 7, 8): add `story_13_8a_render` to
      `engineering-findings.yaml`: subjects and why each was chosen, widths, themes, script output
      summary, golden comparisons, the D-af note, and a `defects` list with a disposition for every
      entry, including the two carried from `story_13_7b_render.deferred`. Note any
      `data_quality_issues` row seen, marked "for 13.8b".
- [x] **9. Records:** sprint-status `13-7b: done  # merged #201, 2026-12-04, #188` and
      `13-8a: review` when the PR opens. PR body says `Closes #189`. Fill in "Review focus" below if
      the render changed it.
- [x] **10. Pre-review checks** after the last edit: `make test`, `make lint`, frontend tests and
      `tsc`, and task 1's script once more. If no product code changed, say so in the PR body and
      skip mutations. Otherwise mutate each fix as in task 7. Results go in the PR body.
- [x] **11. Live-data DoD** (a figure is rendered to a user; this story is the DoD for Epic 13):
  - [x] 11.1 `engineering-findings.yaml`: re-read `story_13_7b_render`,
        `acquisition_epic_scoped_to_us_gaap_filers` and `cpb_segment_members_stable_but_tags_switch`
        before rendering.
  - [x] 11.2 Per-year coverage against live `data.sec.gov`: **not applicable.** There is no new
        concept and no EDGAR fetch. Missing consolidated-year expectations were independently
        derived from retained raw observations; see the review section for the source limits.
  - [x] 11.3 Before calling any gap a defect, grep the mapping spec's `note` and
        `brand_coverage_v1.yaml` (Allied Brands / Pop Secret FY2024 fair values are filed facts;
        BCE/SU/CCJ out of scope by decision).
  - [x] 11.4 Golden fixture: additional consolidated `render_checks` baselines, source operands
        and limitations are recorded in `backend/tests/golden/render_{cpb,qsr}_evidence.md`.
  - [x] 11.5 Render: tasks 3-6, subjects chosen by code path (AC 1); AC 5 as amended (F5).
  - [x] 11.6 Record: task 8.
  - [x] 11.7 Triage: task 7/8, blocking only if it contradicts these ACs or shows a wrong figure.

## Dev Notes

- **Subjects and the path each one exercises:**

  | Subject | Path | Already rendered (13.7b) | Needed here |
  |---|---|---|---|
  | CPB | named brands, brand-level impairment, pre-acquisition Rao's, fair-value rows, disclosure; 52/53-week year end | 360/390, both themes | 1280, year-end labels, golden comparison |
  | QSR | brands as segments, `filer_only`, Firehouse pre-acquisition | 360/390, both themes | 1280, golden comparison |
  | ZTS | aggregate only, geographic segments | 360/390, both themes | 1280, golden comparison |
  | OTEX | `no_brand_intangibles` (names its technology/customer intangibles) | 360/390, both themes | 1280 |
  | SHOP | `no_brand_intangibles` | **never** | 1280, 360 light/dark, keyboard |
  | CP | `no_brand_intangibles` (CAD reporter) | **never** | 1280, 360 light/dark, keyboard |
  | BCE | `out_of_scope_ifrs` | 360/390, both themes | 1280 |
  | KO | `not_reviewed` | 360/390, both themes | 1280 |

- **Declarations:** `backend/brands/specs/brand_coverage_v1.yaml`. SHOP is CIK `0001594805` and CP is
  `0000016875`, both `no_brand_intangibles`.
- **Page sections** (`frontend/app/company/[ticker]/page.tsx`, `SECTIONS`): overview, valuation,
  past-performance, acquired-brands, financial-health, integrity-evidence.
- **Expected, not defects:** the Financial Health citation-chip overflow at 360/390 px (page scrolls
  sideways, outside this section, pre-existing). The overview's per-brand-value SELECTs (CPB ~95,
  118 ms). Both are in `story_13_7b_render.deferred`. Re-confirm them, don't re-raise them.
- **Isolated ports**, if :8001/:3001 are busy: `make api API_PORT=8017` /
  `make web WEB_PORT=3017 API_PORT=8017` (13.7b's Codex review used these).
- **Verification scripts fail loudly** (2026-12-01 learnings): a check counts only if it prints a
  named FAIL line. An empty read is a failure, and a crash is not a catch.
- **Files:** NEW `scripts/verify_render_subjects.py`, `scripts/check_page_against_golden.py` (task 5/6:
  golden-year scores), `scripts/check_consolidated_sources.py` (SELECT-only raw-source dimension
  check), `scripts/verify_render_check_guards.py` (assertion-only mutations). UPDATE `engineering-findings.yaml`,
  `sprint-status.yaml`, this story file. Product code only per task 7.

### Out of scope / deferred

- **Production render**: M3 release step, after #201 is deployed (D-ad).
- **Rendering segment figures** (CPB's switches, QSR per-brand revenue): no page surface shows them.
  It would be a new feature and is not on the frozen list.
- **The Financial Health overflow at phone width**: backlog (pre-existing, not a wrong figure).
- **Batching 13.7a's citation queries**: backlog.
- **Dispositioning `data_quality_issues` rows**: Story 13.8b.
- **Reviewing KO, NKE, AAPL, MSFT, NVDA for brands**: a new survey, not on the frozen list.
- **SU and CCJ**: BCE covers the shared out-of-scope path. The same declaration drives all three.

### References

- [Source: `_bmad-output/planning-artifacts/epics.md#Story 13.8a`]
- [Source: `engineering-findings.yaml#story_13_7b_render`]
- [Source: `engineering-findings.yaml#cpb_segment_members_stable_but_tags_switch`]
- [Source: `engineering-findings.yaml#acquisition_epic_scoped_to_us_gaap_filers`]
- [Source: `13-7b-the-acquisition-performance-section.md#Codex review (2026-12-04)`]
- [Source: `.claude/context/project-context.md`: 2026-08-13 (Story 6.6, spot-check by code path),
  2026-10-08 and 2026-12-01 (empty reads, loud scripts)]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (Claude Code), 2026-12-04.

### Debug Log References

- The Chrome window would not resize below 1920 px (maximized, DPR 2), so every width
  was rendered in a same-origin iframe of the exact width, as 13.7b's Codex review did.

### Completion Notes List

- No defect found in an Epic 13 surface; no product code changed. Full record:
  `engineering-findings.yaml#story_13_8a_render`.
- `verify_render_subjects.py` 8/8 PASS; `check_page_against_golden.py` 188 scores, 0 failed.
  Each was mutated once and printed named FAIL lines.
- The two carried deferrals were re-confirmed: hiding Financial Health alone takes CP's 151 px
  phone overflow to 0.
- For 13.8b: brand filers CPB/QSR/ZTS show 0 data-quality rows; the others show only
  `ambiguous_selection` (OTEX 1, SHOP 19, CP 9, BCE 2, KO 3).

### File List

- `scripts/verify_render_subjects.py` (new)
- `scripts/check_page_against_golden.py` (new)
- `scripts/check_consolidated_sources.py` (new, review)
- `scripts/verify_render_check_guards.py` (new, review)
- `backend/tests/test_render_checks.py` (new, review)
- `backend/tests/test_consolidated_source_check.py` (new, review)
- `backend/tests/golden/phase1_golden.yaml` (`render_checks` baselines, review)
- `backend/tests/golden/render_cpb_evidence.md` (new, review)
- `backend/tests/golden/render_qsr_evidence.md` (new, review)
- `_bmad-output/implementation-artifacts/engineering-findings.yaml`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/implementation-artifacts/13-8a-every-filer-rendered-chosen-by-code-path.md`

## Codex review (2026-12-04)

Reviewed original head `62d44ca` against `104147e`, following `docs/CODE_REVIEW.md`, with
independent read-only review lenses. No product defect was reproduced and no product code changed.
The original verification did not establish AC 4/6, and AC 5 remains unresolved as written.

Confirmed findings and fixes:

- **F1, should-fix — crashes/empty checks were not verdicts.** `{}`, null scores, an HTTP error
  and zero subjects either raised or lacked a FAIL line. The first negative-test run was
  `make test-one T=tests/test_render_checks.py`: 9 failed, 1 passed (exit 2), including
  `test_subject_read_failures_are_named_and_do_not_stop_the_sweep` and
  `test_bad_scores_produce_a_named_verdict`. Fixed in `cb9f996`: report named failures and continue
  to the other subjects, with literal offline regression fixtures.
- **F2, should-fix — omitted null-score rows and wrong displayed scores passed.** Removing QSR
  FY2023 Beneish still matched null; changing CPB's Altman `display_value` to `999999 WRONG` was
  unchecked. The same red run failed `test_a_missing_insufficient_model_is_not_a_verified_absence`
  and `test_a_wrong_served_display_cannot_pass`. Fixed in `7e1b97f`: require each row and compare
  display strings independently from golden values and published spec band edges.
- **F3, should-fix — the source-dimension check could never observe its defect.** Scalar API
  provenance does not populate `member`; its all-null scan could pass a dimensioned raw source.
  The comment's claim was wrong, not the scalar API's established contract. Fixed in `50dde35`:
  replace that scan with a localhost-only, server-enforced read-only raw-source join. Literal
  dimensioned/empty/missing-source regressions fail correctly. The dev sweep checks 15,459 rows,
  including explicitly counted derivations, with zero failures and `transaction_read_only=on`.
- **F4, blocking — required years were untested.** The original script checked CPB FY2025 and
  QSR FY2023, not CPB FY2022–24 or the latest QSR FY2025. A payload with those years corrupted to
  999999 still returned exit 0, `28 scores read, 0 failed`
  (`make py F=.review_missing_years.py`, review-only scratch). Fixed in `25a8c07`: independent
  literal baselines now cover all four CPB switch years and QSR FY2025, including its latest
  reverse DCF. Re-running the corrupted payload returns checker exit 1 with named FY2022–24 CPB
  and FY2025 QSR FAILs. Missing baselines and silently skipped latest-year reverse DCF also fail.
  The original record's attribution of both segment switches to revenue goldens was false;
  corrected to the actual mapping tests and earlier evidence without changing settled D-af.
- **F5, blocking — AC 5 cannot be verified on its named third surface.** CPB's Acquired Brands
  table contains FY2025 and its FreshnessNote says `FY2025 data, as of 2025-08-03`.
  Past Performance shows `no_prior_state`/no earlier record and has no fiscal-year/date pair.
  Financial Health has the matching FY2025/date, but substituting it silently would change the
  criterion. Asked Lawrence to approve that substitution (recommended). **Resolved 2026-12-04:
  Lawrence approved option A**; AC 5 amended, re-verified per section (each of Acquired Brands
  and Financial Health reads "FY2025 data, as of 2025-08-03" and holds no other date).

Additional review evidence:

- All eight subjects re-rendered at 1280px; all six sections have content, six nav targets each,
  zero duplicate IDs and no desktop overflow. SHOP and CP absence cards are 312px wide in a
  360px viewport in both themes, retain their wording and show no money. Native Tab x9/Enter
  reaches/activates Acquired Brands on both with a 2px outline and correct `aria-current`.
- Next's development browser log channel was checked with a labelled positive-control warning;
  the sweep produced no error/hydration entries. CP's existing 151px phone overflow disappears
  when Financial Health alone is hidden; SHOP has none. No prior six-subject mobile sweep repeated.
- The consolidated comparison reads 188 stored score rows, checks 28 model/year pairs and three
  matching-year reverse-DCF values, with zero failures. Historical QSR FY2023 reverse DCF is
  explicitly skipped; its FY2025 value is checked. The 12-case mutation audit requires named
  assertion failures, rejects crashes and restores each changed file (`997ca4d`, `8be6893`).
- Added expectations are independent arithmetic from retained undimensioned raw observations and
  stored market prices, derived before selecting aggregates. Source tags, periods, units and
  accessions are recorded beside the literals. This is not fresh external filing authentication
  or an assertion that the trimmed XML fixtures contain every operand. No provider fetches,
  dev/production writes, deployment or merge. Existing phone overflow and per-value citation
  query deferrals remain in `story_13_7b_render`; data-quality dispositions remain 13.8b's.

Final checks after this record's last edit: backend suite, lint, frontend tests/types/lint,
both API checks, the read-only source check and all 12 mutations. Exact outputs are reported
in the review response. Status remains `review` until merge; with AC 5 amended (F5), every
criterion is met.

### Author check of the Codex round (2026-12-04)

Each of the seven commits was read and its claim reproduced at `58b4cf6`: `make test` 1034 passed;
subject check 8/8; golden comparison 188 scores, 0 failed; read-only source check 15,459 rows,
0 failures; mutation audit 12/12 killed with every file restored. F3 confirmed against the code:
`member` is populated only in `api/member_provenance.py`, so score provenance is always null and
the original leak check (and its inverted-predicate mutation) could not discriminate. QSR's
reverse DCF matching to ten digits is expected: the independent bisection uses the same interval
and stopping rule. The "known under-citation finding" is `piotroski_signals_under_cite_their_inputs`
(Ops 17). Nit, left as is: the new baselines live in `phase1_golden.yaml`'s separate, labelled
`render_checks` block rather than their own file.

### Codex round 2 (2026-12-05)

Reviewed `85cc781` against the first-round head `58b4cf6`. Only the story and findings record
changed; scripts, baselines and product code are identical. Four independent review lenses found
no new issue. Lawrence's recorded amendment to AC 5 is settled; no further acceptance decision
is needed.

- **F1–F4 remain fixed.** Re-ran `make py F=scripts/verify_render_check_guards.py`: all 12 mutations
  are caught by named assertion failures, and every mutated file is restored. The final API and
  read-only source sweeps, backend suite, lint and frontend checks are re-run after this record;
  exact results are included in the review response.
- **F5 is resolved.** Rendered CPB on the existing dev server. Opened the year table and compared
  literal text: the table includes FY2025; Acquired Brands and Financial Health both read
  `Reflects FY2025 data, as of 2025-08-03.` The localhost overview independently reports
  `(latest_fiscal_year, latest_period_end) = (2025, 2025-08-03)` and all nine FY2025 brand rows
  have that period end (`make py F=.review-r2-date.py`, exit 0, review-only scratch removed).
- **ACs 1–8 are met.** Unchanged render evidence and settled deferrals from round 1 remain valid;
  the amended AC 5 closes the remaining AC 8 disposition. No product change, provider request,
  dev/production write, deployment or merge. Story and sprint remain `review` until merge.

Verdict: **APPROVE**, subject to the final checks succeeding. No new findings or additional
deferred work. Production rendering and fresh external source authentication remain unverified
under the existing scope decisions.

## Review focus

- `verify_render_subjects.py` / `check_page_against_golden.py`: does each assertion pin its value
  literally, and does each fail on an empty or missing subject rather than passing?
- AC 5 was amended by Lawrence (F5, option A): Financial Health replaces Past Performance.
- Not verified: production (D-ad). Mobile for the six subjects 13.7b already covered was not repeated.

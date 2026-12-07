---
title: 'Ops 21: Model scores as trend cards, every year folded inside'
type: feature
created: '2026-12-06'
status: done
route: dispatch
baseline_commit: e2e357629a3e390a11f2c0f37a2f5105c43951cb
review_loop_iteration: 0
context:
  - '{project-root}/CLAUDE.md'
---

Status: done (merged #212; deployed dep-dcb4pph7lnhs73djhcd0 and verified in production 2026-12-07)
Issue: #206.

<frozen-after-approval reason="Lawrence authorized issue #206 and its previously chosen Option A">

## Intent

The company report repeats one card per model per year, hiding trends inside a long
page. Replace that repetition with one trend card per model, a folded year table,
and each year's existing breakdown and citations. Follow the chosen inline mockup
`.mockups/score-history/a-inline.html`; it is design evidence, not production logic.

## Boundaries & Constraints

- Keep the Overview hero unchanged. Altman/Piotroski remain in Financial Health;
  Beneish/Sloan remain in Integrity & Evidence. Never blend models.
- Python owns readings, counts, published thresholds and score display strings.
  Reuse stored scores/bands and the sole score formatter; never rescore on read.
  SVG coordinate math is presentation only. No client score formatting/classification.
- Reuse yearly explanation, SignalBreakdown, citations/CIK, methodology link,
  trajectory, applicability and caveat. Keep existing `scores` response intact.
- No migration, provider fetch, mapping/formula change, rescore or dev/prod write.
  No deploy or merge. Scope is the existing four models and available stored years.

## I/O & Edge-Case Matrix

| State | Expected behavior |
|---|---|
| Latest run insufficient, earlier score present | Headline shows the scored year's own FY; reading explicitly states the recent gap. |
| Null score or absent intervening run | Gap breaks the line; no zero, interpolation or invented breakdown. |
| Never scored / excluded | Explicit missing/applicability state, no fabricated score or scored FY. |
| Zero score / caveat | Zero counts as scored; caveat annotates without altering the value. |
| Different historical band definitions | Preserve each point's stored band; omit shared shading with a reason rather than apply today's thresholds to history. |
| Old API lacks history | Existing yearly content survives as a deployment fallback. |

</frozen-after-approval>

## Code Map

- `backend/api/repository.py`: loaded runs/results, formatting, trajectory and Verdict.
- `backend/api/schemas.py`: additive `model_histories` contract, default empty.
- `backend/api/score_history.py` (new): pure history API presentation and spec bands.
- `frontend/app/company/[ticker]/CompanyReport.tsx`: group models, preserve category,
  freshness, generation-matched CitationProvider and model/year explanation keys.
- `frontend/app/components/ModelTrendCard.tsx` (new): card, custom SVG and folded table.
- `CompanyReport.LensCard` and `SignalBreakdown`: reuse existing content, not rewrite.
- `ui/Gauge.tsx`, `Badge`, `TrajectoryChip`, `scoreText`: reuse presentation conventions.

## Tasks & Acceptance

**Execution:**
- [x] T1 `backend/api/score_history.py`, `api/schemas.py`, `api/repository.py`: serve
  per-model history/reading/bands from already-loaded rows, preserving raw scores.
- [x] T2 `backend/tests/test_score_history.py`, overview/query tests: literal examples
  for matrix states, versioned bands, gap years and unchanged bounded query count.
- [x] T3 `frontend/app/components/ModelTrendCard.tsx`, `CompanyReport.tsx`: implement
  chosen layout and reuse the yearly body, preserving all callers and fallback.
- [x] T4 frontend render tests: real page wiring, stale FY, exact served strings,
  counts, gaps, yearly explanations/citations/caveats/trajectory and old API.
- [x] T5 `scripts/verify_score_history_guards.py`: assertion-only mutations of the
  selection, gaps, formatting boundary, grouping and historical-content wiring.
- [x] T6 browser: OTEX, KO, CP; dark/light, 375px and desktop, disclosures and sources.
- [x] T7 story/engineering findings: record evidence and limitations; full checks
  after the last edit, commit/push and prepare an unmerged review PR closing #206.

**Acceptance Criteria:**
1. Given stored runs, when overview loads, then additive history uses existing queries,
   stored scores/bands, each run's formula version and the existing formatter.
2. Given a covered report, when it renders, then one card per model replaces the
   repeated cards in their existing sections and the Overview hero is unchanged.
3. Given any history, when the headline renders, then the latest scored year is
   explicit; an API-authored factual reading states stale or missing history.
4. Given scored/gap years, when charted, then the domain includes every score, gaps
   break lines, zones are labelled and points expose FY, served score and stored band.
5. Given history, when its native closed disclosure opens, then “See every year
   (N scored of M)” reveals all calendar-year slots newest first, with score/band
   or explicit missing/applicability state and reasons.
6. Given a stored year, when its row opens, then its original explanation, breakdown,
   filing/market sources, CIK, methodology, trajectory and caveat remain available.
7. Given the matrix states, when shown, then each specified behavior holds.
8. Given phone/keyboard use, when opening history/year, then named controls are
   focusable, content stays reachable inside the card and values exist in the table.
9. Given an older API/cache, when history metadata is missing, then existing yearly
   cards still render and citation-generation guards remain unchanged.

## Implementation Notes

Work only in `.worktrees/206-score-trends`. The parent owns T5–T7 (audit, browser,
final checks, commits and PR); implementation handoff covers T1–T4. No remote operations
or background servers from the implementation agent. Keep temporary files in this worktree.

Initial parent verification: 22/22 assertion-only mutations killed. Strengthened tests to
assert actual gap-segment coordinates, nonempty citation controls and literal disclosure
counts; zero has a positive control so filtering it fails an assertion, not a crash.
Browser: OTEX four cards/21 slots each, Altman 17 scored and a four-year Distress streak;
Beneish headline FY2019 explicitly stale. KO four FY2025 headlines; CP Altman caveat and
Beneish 0/19 explicit missing-input state. At 375px the card is 327px (x=24..351),
its 720px chart scrolls in 285px; opened rows also remain 285px. OTEX's folded FY2019
source card shows AssetsCurrent 1,561,328,000 USD, its own 2019 10-K/accession and a
CIK-correct SEC path, inside x=12..363. No external filing was opened. Dark/light,
native disclosure click/open/close and focusable chart controls checked; physical
keyboard activation, production and live provider reconciliation remain unverified.

## Spec Change Log

- Kept the schema-shaped history projection in `backend/api/score_history.py` so the
  domain trajectory package does not depend on API schemas; behavior and scope are unchanged.

## Review Triage Log

| Review item | Verdict and evidence | Route |
|---|---|---|
| B1 closed-row accessible name | high: the explicit summary aria-label replaces its visible score, band, applicability and trajectory; include the served row context. | patch |
| B2 visible point tooltip on focus/tap | low, declined: named focusable points and the keyboard-reachable visible year table already expose the values; adding a separate interactive tooltip duplicates that access and exceeds a direct correction. | rejected |
| B3 compressed zone labels | medium: the valid 10-billion-point fixture compresses adjacent zone centres to less than the 11px label height. Separate labels with leaders to the unchanged zones. | patch |
| B4 single-year duplicate axis labels | low: both endpoint labels print the same year while its point is centred; use one centred label. | patch |
| B5 numeric y-axis | low, declined: the chosen mockup uses named bands and point/table values, with no numeric axis; no wrong value was demonstrated. Extra threshold display fields/axis machinery are unnecessary here. | rejected |
| B6 historical formula identity | medium: mixed definitions correctly suppress shading, but no visible row identifies its already-served formula version. Show it in the opened year. | patch |
| B7 excluded headline pending state | medium: the generic pending badge hides the existing known exclusion when no year scored. Preserve the latest stored applicability, explicitly dated as a stored run. | patch with B8 |
| B8 synthetic newest slot masks reason | medium: the existing older-excluded fixture's newest slot is absent, so reading chooses "No stored run" instead of the known exclusion. State the last stored reason and date without claiming a current scored year. | patch with B7 |
| B9 physical keyboard browser coverage | low, verification limitation retained: native summaries and focusable chart region are tested, clicks exercised both levels; physical keyboard activation remains explicitly unverified for independent review. | documented |
| G1 line heights unasserted | medium: replacing only segment Y with the first score's Y survives X/count assertions. Assert vertices match their point coordinates and literal score ordering produces the expected vertical ordering. | patch |

Edge-case layer reported no findings. All layers used the same model capability.

All retained patches were applied and checked. Closed controls name the complete served
row context; compressed labels are separated by 16px with leaders to their true centres;
single-year axes have one label; opened rows name their formula version. A never-scored
history dates the latest actual run's reason/applicability and preserves later absent
slots. Line vertices are checked against the independently rendered score points and
their expected vertical order. No product decisions or frozen intent were changed.

## Verification

Final results after the last edit: `make test` **1190 passed** (one existing pending
golden-coverage warning); `make lint` clean; `make web-test` **381 passed, 36 files**;
`make web-types` and `make web-lint` clean; mutation audit **32/32 assertion-only kills**.
The expanded audit covers all retained review patches and rejects crashes as verdicts.
It restores every source and invalidates Python bytecode between mutations. No financial
provider calls or dev/production writes were made. All nine ACs are met; status stays
review and nothing is merged or deployed. An older backend/cache keeps the yearly cards.
Final browser recheck confirmed the full accessible FY2026 row name and altman_v1,
separated zone labels, and CP's dated latest stored missing-data run at 375px (card
x=24..351). The driver focused native summaries but its Enter/Space commands did not
activate native default actions; physical keyboard activation remains unverified rather
than being replaced with custom key handlers. Production and external destinations
remain unverified. Backend must be deployed for the new layout; no migration/rescore.

Implementation handoff: focused backend matrix, repository and query tests passed
(17 tests; bounded history queries remain 12/12). The frontend suite passed 378 tests,
including six real company-page history tests; backend/frontend lint and frontend
types passed. T5–T7 remain with the parent for mutation audit, browser verification,
final full checks and review PR.

`make test`, `make lint`, `make web-test`, `make web-types`, `make web-lint`,
`make py F=scripts/verify_score_history_guards.py`; browser subjects as T6.
Tests use the guarded test database. Live provider access and production are excluded.

## Review focus

- Latest scored FY versus latest observed year; null/absent years and valid zero.
- Stored bands and spec versions; coordinate math must not become score arithmetic.
- Every historical breakdown retains its own explanation, CIK and citation context.
- Real company-page grouping and old-API fallback, not isolated component tests alone.

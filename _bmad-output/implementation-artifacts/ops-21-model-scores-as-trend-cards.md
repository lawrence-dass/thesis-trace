---
title: 'Ops 21: Model scores as trend cards, every year folded inside'
type: feature
created: '2026-12-06'
status: in-progress
route: dispatch
baseline_commit: e2e357629a3e390a11f2c0f37a2f5105c43951cb
review_loop_iteration: 0
context:
  - /Users/lawrence/Documents/projects/ThesisTrace/.worktrees/206-score-trends/CLAUDE.md
---

Status: in-progress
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
- [ ] T5 `scripts/verify_score_history_guards.py`: assertion-only mutations of the
  selection, gaps, formatting boundary, grouping and historical-content wiring.
- [ ] T6 browser: OTEX, KO, CP; dark/light, 375px and desktop, disclosures and sources.
- [ ] T7 story/engineering findings: record evidence and limitations; full checks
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

## Spec Change Log

- Kept the schema-shaped history projection in `backend/api/score_history.py` so the
  domain trajectory package does not depend on API schemas; behavior and scope are unchanged.

## Review Triage Log

## Verification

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

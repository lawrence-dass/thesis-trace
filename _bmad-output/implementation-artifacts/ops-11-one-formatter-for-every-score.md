# Ops 11: One formatter for every score

Status: review

**Deploy order: backend first.** Render Manual Deploy before (or with) the Vercel frontend.
Until then the frontend shows unrounded exact scores ("74.998229") rather than "75.00".
That is correct but ugly, and it's the reason the fallback exists.
Date: 2026-11-30
Closes: `score_display_has_two_formatters` (engineering-findings.yaml)
Scope: a figure rendered to a user (every score headline), so live-data DoD step 5 (render
it in a browser) applies. No spec, mapping or ingestion change, so steps 1-4 and 6 do not.
Design: none. The rendered digits are meant to stay identical; only their source changes.

## Why

A score is formatted twice: `frontend/app/components/ui/scoreFormat.ts` for the headline
and `backend/explanation/score_format.py` for the sentence. They're held together by a
shared vectors file, but they don't always agree:

- **(a)** TypeScript recovers digits with `toFixed(6)` on a float. Above ~1e10 that loses the
  nominal digits (10000000000.015 → .02 in Python, .01 in TS). No live score is near that.
- **(b)** The headline takes band edges from a SECOND request (`/methodology`). If that
  request fails it formats with no edges, so OTEX FY2013's Altman 2.987 would print as
  "2.99" (the Safe line) beside a Grey badge. That's a wrong figure on a degraded path.

The finding's own `next` says to fix both at the source rather than patch each: the backend
puts the formatted score on each item, and every frontend caller renders it.

## Acceptance criteria

1. `LensScoreOut` and `VerdictItem` carry `display_value: str | None`. It is
   `format_score(model, aggregate_value, band_edges(formula_version))` computed from the
   stored `Decimal`, never from a float, and `None` exactly when `aggregate_value` is `None`.
2. `aggregate_value` (the exact value) stays, for the `title` tooltips and gauge position.
3. Every frontend score headline renders `display_value`: the company page verdict headline,
   the lens rows, the Gauge's aria-label/title, the compare page cells and VerdictGlyph's label.
   No frontend code formats a score any more.
4. `scoreFormat.ts` keeps only `exactScore`. `formatScore` and its helpers are deleted, along
   with `scoreFormat.test.ts`'s parity cases.
5. The vectors file moves to the backend (`backend/tests/score_format_vectors.json`), and
   `test_score_format.py` reads it there. Every existing case still passes.
6. A backend test proves (a) is gone: a value past 1e10 formats from its exact digits.
7. A test proves (b) is gone: the boundary value the finding names (2.987 on Altman's
   2.99 line) gets a `display_value` that clears the line, with no `/methodology` call involved.
8. The rendered digits for every filer's verdict and lens scores are unchanged, checked in a
   browser on filers that exercise each path: Piotroski (whole number), Altman (OTEX, the
   boundary case), Beneish (a negative score), and an insufficient-data dash.

## Tasks

- [x] `api/schemas.py`: add `display_value` to `LensScoreOut` and `VerdictItem` (AC 1, 2).
      *Both now extend `_ScoreDisplay`, whose validator refuses a value without its string
      (and the reverse) rather than formatting the float itself.*
- [x] `api/repository.py`: compute it from `run.aggregate_value` (Decimal) where
      `LensScoreOut` is built, and copy it onto `VerdictItem` (AC 1).
      *The explanation sentence (`explanation/template.py`) prints `display_value` too, so
      the backend also has one call to the formatter instead of two.*
- [x] Backend tests: the overview carries `display_value` and agrees with `format_score`;
      the 1e10 case (AC 6); the boundary case without a methodology request (AC 7).
      *`test_every_score_carries_the_one_display_string` also checks that each explanation
      sentence prints its score's string.*
- [x] Move the vectors to `backend/tests/score_format_vectors.json` and repoint
      `test_score_format.py` (AC 5).
- [x] Frontend: render `display_value` at the five call sites; delete `formatScore`, its
      helpers and the parity test; update the types and any test fixtures (AC 3, 4).
      *`scoreText()` is the one accessor. When an older API sends no `display_value`
      (Vercel deploys on merge, Render by hand), it shows the EXACT value, never a
      re-rounded one. Tested.*
- [x] Run `make test`, `make web-test`, `make web-types`, `make web-lint` and `make lint`.
      *748 backend, 223 frontend; tsc, eslint and ruff clean.*
- [x] Render the company pages for a Piotroski, OTEX Altman, Beneish and insufficient-data
      case, plus /compare, and confirm the digits are unchanged (AC 8).
      *`scripts/check_score_display_values.py` swept all 901 dev-store scores with no
      mismatch, and picked the subjects by code path. Rendered: OTEX FY2013 Altman "2.987
      GREY" (the finding's case), CCJ FY2018 Beneish "-1.781", NVDA FY2025 Sloan "0.099",
      Piotroski whole numbers, SU's Altman and Beneish "—" cards, and /compare.*
- [x] engineering-findings.yaml: resolve `score_display_has_two_formatters`; curate any new
      finding in `test_sprint_status.py` and run the FULL suite after the edit.
      *No new finding. The full suite was re-run after the edit: 748 passed.*
- [x] Commit, push, open the PR, and hand over a Codex review prompt. Do not merge.
      *PR #172.*

## Codex review, round 1 (2026-11-30, commit a4abef1): MERGE AFTER FIXES

Both findings were real, and both fell inside this story's own ACs. Fixed on this branch.

1. **Blocking (AC 3).** The changes panel (`WhatChanged.tsx`) still formatted aggregate
   scores with `toLocaleString`, so a score read "2.51" in the headline and "2.512345"
   there. My survey searched for `formatScore` callers and missed the panel's generic
   `num()`. `RunDiff` now records each side's `formula_version`, and `RunChangeOut`
   carries `prior_display`/`current_display`, each built from its own stored Decimal and
   its own spec's bands. The panel prints them through `scoreText`, with the exact pair on
   hover. `num()` stays for signal and fact values, which are not scores. Covered by
   `WhatChanged.render.test.tsx`.
2. **Should-fix.** The tests built their expectations from the API's float, so formatting
   `float(run.aggregate_value)` in the repository, or dropping the band edges, left all
   748 green. `score_display()` in `api/repository.py` is now the one stored-score →
   string function, and `test_display_strings_come_from_the_stored_decimal_and_its_bands`
   seeds `Decimal("10000000000.014999")` and OTEX's `2.98734` and asserts literal strings
   through BOTH endpoints. Re-ran both of Codex's mutations: each now fails that test. The
   sweep script's docstring states that it is a consistency check, not a fidelity proof.

Rendered: OTEX's changes panel shows "0.93 → 3.22", "-2.48 → -2.49" and "2.53 → —", with
the exact pairs on hover. The first render showed exact values, because Next's data cache
held a `/changes` response from before the field existed. That's the older-API fallback
working as designed, and production will show the same for up to an hour after the
backend deploys.

After the fixes: 749 backend, 226 frontend; tsc, eslint and ruff clean.

## Codex review, round 2 (2026-11-30, commit bf5d6ea): MERGE AFTER FIXES

No blocking finding. Three should-fix findings, all fixed here. By the rule agreed after
this round, should-fix findings are fixed and recorded without a third review round.

1. **Exact moves were hover-only.** When both sides round alike, "2.40 → 2.40" said
   nothing moved, and the exact values lived only in a `title`. `ScoreTransition` now
   shows the exact values VISIBLY in that case, and gives screen readers one sentence
   ("Score changed from X to Y.") with the arrow version hidden from them. OTEX's real
   changes contain two such moves (-2.662808 → -2.661334, -2.884422 → -2.880276), which
   now render exact.
2. **Mutation (d) missed:** formatting both sides with the current version's bands.
   `test_each_side_of_a_change_uses_its_own_spec_versions_bands` patches a synthetic
   altman_v2 with a 3.00 line. Re-ran (d): caught, with ('2.99', '3.10') != ('2.987', '3.10').
3. **Prior-only revert to num() missed.** `toContain("2.40")` matched "2.401234". Each
   side's exact text is now asserted. Re-ran the prior-only revert: caught by 3 tests.

Codex's mutation table, after these fixes: a, b, c, d, e and the prior-only revert are all caught.

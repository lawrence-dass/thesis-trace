# Ops 11: One formatter for every score

Status: in-progress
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

- [ ] `api/schemas.py`: add `display_value` to `LensScoreOut` and `VerdictItem` (AC 1, 2).
- [ ] `api/repository.py`: compute it from `run.aggregate_value` (Decimal) where
      `LensScoreOut` is built, and copy it onto `VerdictItem` (AC 1).
- [ ] Backend tests: the overview carries `display_value` and agrees with `format_score`;
      the 1e10 case (AC 6); the boundary case without a methodology request (AC 7).
- [ ] Move the vectors to `backend/tests/score_format_vectors.json` and repoint
      `test_score_format.py` (AC 5).
- [ ] Frontend: render `display_value` at the five call sites; delete `formatScore`, its
      helpers and the parity test; update the types and any test fixtures (AC 3, 4).
- [ ] Run `make test`, `make web-test`, `make web-types`, `make web-lint` and `make lint`.
- [ ] Render the company pages for a Piotroski, OTEX Altman, Beneish and insufficient-data
      case, plus /compare, and confirm the digits are unchanged (AC 8).
- [ ] engineering-findings.yaml: resolve `score_display_has_two_formatters`; curate any new
      finding in `test_sprint_status.py` and run the FULL suite after the edit.
- [ ] Commit, push, open the PR, and hand over a Codex review prompt. Do not merge.

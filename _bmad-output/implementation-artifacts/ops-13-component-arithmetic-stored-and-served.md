# Ops 13: Each component's arithmetic, stored and served

Status: ready-for-dev
Date: 2026-12-01
Part of: `breakdown_rows_show_internal_keys` (engineering-findings.yaml), variant C. This story
is the backend half; Ops 14 renders it.
Scope: a migration, the Altman and Beneish scorers, an offline rescore, and the company API
contract. No formula changes: every score and band must come out identical. It touches figures
a user will see, so live-data DoD steps 7 and 8 apply here. Step 5 (browser render) applies in
Ops 14, which is the first story to show anything. Steps 1-4 and 6 do not apply: no ingestion,
mapping or golden change.
Design: `.mockups/breakdown-rows/c-contribution-table.html` (git-ignored), chosen 2026-12-01.

## Why

Variant C shows each component as input × weight = contribution, with the score as the total.
Today the data cannot support that:

- **Altman** computes each ratio (working capital / total assets) and stores only
  `round(ratio × weight)`. The ratio is thrown away. Rebuilding it as `stored ÷ weight` divides
  an already-rounded number, which would make up a figure when the page is read.
- **Beneish** stores the raw index (DSRI 0.957) and never stores `coefficient × index`, which
  is the term M is summed from.
- The API sends `value` as a float, has no `signal_kind`, and has no weights or constant.

Decided 2026-12-01: store the input at write time (not derive it on read), and split C into
this backend story and a UI story.

## Acceptance criteria

1. `score_results` gains two nullable `numeric(28,6)` columns, `input_value` and
   `contribution`, through one Alembic migration. `value` keeps its current meaning for every
   model, so existing readers (the explanation template, the changes engine, `SignalOut.value`)
   are untouched.
2. The Altman scorer writes, per computed component, `input_value = round_ratio(ratio)` and
   `contribution = value` (the weighted term it already stores). Z is still summed from the
   unrounded-ratio terms exactly as today.
3. The Beneish scorer writes, per computed index, `input_value = index` and
   `contribution = round_ratio(coefficient × index)`. M is still computed from the unrounded
   products exactly as today, so a rounded contribution can differ from its share of M by at
   most 0.5e-6. The total row in Ops 14 is the stored score, never a re-sum.
4. Condition models (Piotroski, Sloan) and every insufficient-data component write `NULL` to
   both new columns.
5. **No score moves.** After a rescore, every non-superseded run's `aggregate_value`,
   `band_label` and `applicability` equals its pre-rescore value, for every filer and model.
   Checked by a script, not by eye.
6. `make rescore` rescores every issuer's scoreable years for the four models **from stored
   facts only** (no network), like `make reverse-dcf`. It prints how many runs it rescored and
   exits nonzero if that is 0 (project-context 2026-12-01).
7. A rescore does not show up as a change. The company changes endpoint (`WhatChanged`)
   returns the same body before and after a rescore that moved no score. If it doesn't, stop
   and ask: that's a blocking decision, not a quiet workaround.
8. The API contract (`api/schemas.py`, `api/repository.py`):
   - `LensScoreOut.signal_kind`: `"condition" | "component"`, read from the run's
     `formula_version` spec, never from the model name. Unknown spec → `"component"`
     (the neutral reading, per Ops 12 AC 5).
   - `LensScoreOut.constant_display`: the spec's `constant` as a string (Beneish `"-4.84"`),
     else `null`.
   - `SignalOut.input_display`, `weight_display`, `contribution_display`: strings formatted
     server-side from the stored Decimal and the spec's coefficient, or `null` for conditions and
     insufficient data. A schema validator refuses a component signal that has a contribution
     but no display string (the Ops 11 pattern).
   - One formatter for component figures, 4 decimal places, `ROUND_HALF_EVEN`, in the same
     module as `format_score`. No float is formatted.
9. Tests use literal expected values: the migration round-trip, both scorers' new columns
   (one AAPL-like fixture each, with hand-computed literals), the formatter vectors, and the API
   fields through the real repository. Each key line is mutated to confirm a test catches it.
10. Verified on the dev store: `scripts/check_component_arithmetic.py` reads every computed
    Altman and Beneish run through the API and checks `|input × weight − contribution| ≤ 1e-6`
    and `|Σ contributions (+ constant) − score| ≤ 1e-5`. It exits nonzero when it reads 0 runs.
    The result is recorded in `engineering-findings.yaml`.

## Tasks

- [ ] Migration: `input_value`, `contribution` on `score_results` (AC 1). Chain onto the
      current head, and note that #159 (13.5b) also adds a revision: whichever merges second
      re-points its `down_revision`.
- [ ] `scoring/altman.py`, `scoring/beneish.py`, `scoring/runner.py`: carry and persist the two
      values (AC 2-4). `SignalOutcome` gains the two optional fields.
- [ ] Before rescoring: snapshot every non-superseded run (cik, model, year, aggregate, band,
      applicability) and the changes-endpoint body for 3 filers (AC 5, 7).
- [ ] `make rescore` + its module (AC 6).
- [ ] Rescore the dev store; diff against the snapshot (AC 5, 7).
- [ ] API: `signal_kind`, `constant_display`, the three display strings, the formatter and the
      validator (AC 8).
- [ ] Tests (AC 9).
- [ ] `scripts/check_component_arithmetic.py` and its run (AC 10).
- [ ] Findings: record the verification; update `breakdown_rows_show_internal_keys` to point
      at Ops 14.
- [ ] Production runbook in the PR body: deploy, `alembic upgrade head`, `make rescore`,
      `make reverse-dcf` is NOT needed.
- [ ] Pre-review checks (CLAUDE.md Story workflow rule 5).

## Out of scope

- Anything on the page. That's Ops 14.
- Changing what `value` means for Beneish. AC 1 keeps it, so no reader has to change.

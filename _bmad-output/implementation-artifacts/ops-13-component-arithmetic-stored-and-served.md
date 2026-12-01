# Ops 13: Each component's arithmetic, stored and served

Status: review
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
   `contribution = value` (the weighted term it already stores). Z is computed exactly as
   today: the ratio is rounded (`divide()`), each weighted term is rounded, and Z is the sum
   of those rounded terms. *(Wording corrected in Codex round 1: it said "unrounded-ratio
   terms", which was never how Z was computed.)*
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

- [x] Migration `e7b2c4a91f05` (AC 1), after `9c993b00d588`. #159 (13.5b) also follows
      `9c993b00d588`: whichever merges second re-points its `down_revision`. The shared dev DB
      is stamped at 13.5b's `c4e8b1d93f27`, which main does not know, so the two columns were
      added there with `ALTER TABLE … ADD COLUMN IF NOT EXISTS`. Once both PRs merge, the dev
      DB needs `alembic stamp head`.
- [x] Scorers and runner (AC 2-4). *Altman's `divide()` already rounds the ratio to six places
      before it is weighted, so the stored input is exactly the number the scorer multiplied.*
- [x] Snapshots: 901 live runs; changes bodies for AAPL, CPB, BCE, default pivot and pinned to
      T0 = 2026-12-01T18:33:01Z (AC 5, 7).
- [x] `make rescore` (AC 6). The scoring loop moved into `pipeline.run.score_issuer`, which the
      nightly pipeline now calls too, so the two cannot pick different years or models.
- [x] Rescore and compare: 862 runs rescored, 901/901 unchanged, changes bodies byte-identical
      (AC 5, 7).
- [x] API (AC 8).
- [x] Tests (AC 9): `tests/test_component_arithmetic.py`, 24 tests.
- [x] `scripts/check_component_arithmetic.py` (AC 10): 2310 components, 0 failures.
- [x] Findings: `breakdown_rows_show_internal_keys.ops_13_verification`; the new deferred
      `live_score_runs_the_pipeline_no_longer_produces`, now also Ops 14 AC 4.
- [x] Production runbook in the PR body.
- [x] Pre-review checks: see the PR body.

## Codex round 1 (2026-12-01): request changes, two blocking

- [x] **Blocking, sweep coverage:** it checked only what the API returned. It now compares
      the stored run set with the served one, and each run's signal keys.
- [x] **Blocking, unchecked fields:** weight, constant and total are now compared with the
      spec and the stored score, derived independently in the script.
- [x] **Should-fix, persistence literals:** `test_the_runner_stores_each_pair_in_its_own_column`
      feeds the runner the hand-worked scorer results and asserts every stored pair.
- [x] **Should-fix, default rescore:** `rescore([])` now runs over two populated issuers (SHOP,
      CPB) and must equal the sum of the per-CIK runs.
- [x] **Should-fix, legacy:** only the 8 named runs (`KNOWN_LEGACY`) may lack arithmetic, and
      only with both columns empty on every row.
- [x] **Nit:** AC 2 wording.
- [x] Codex's probes, re-run against the fixed sweep: 8/8 fail it with a specific message
      (P7 first "failed" by crashing on `Decimal(None)`; fixed, since a crash is not a verdict).
      Mutations: 18/18 caught, including Codex's three.

## Codex round 2 (2026-12-01): 0 blocking, 2 should-fix (fixed, no round 3)

R1-R5 verified FIXED by re-running the round-1 probes and mutations. R6 PARTIAL, and two
should-fix findings, both from one cause: the total was checked with a tolerance, which
meant parsing the API's own string.
- [x] **F1, wrong rounding or precision passed:** the sweep now derives the exact display
      string (`expected_display`, the Ops 11 rule written out independently) and compares
      strings. It reproduces every non-Piotroski Ops 11 vector, and matches the live API on
      all 443 runs.
- [x] **F2, a malformed total crashed the sweep:** the API's string is never parsed; a JSON
      number is parsed only through `parse_decimal`, which cannot raise.
- [x] `tests/test_component_arithmetic_sweep.py`, 16 tests: half-up "1.01", "1", "1.005",
      "WRONG", "NaN", "Infinity", "" and malformed aggregates each produce one named FAIL line.
- [x] Mutations of the fix: 6/6 caught. S6 (edges read only from `min`/`max`) was first
      MISSED: Altman writes its lines both ways, and the vectors write Beneish's as `min`, but
      `beneish_v1` itself uses only `above`/`below`. Now pinned by
      `test_beneish_reads_its_line_from_the_real_spec`.

## Deferred

- `live_score_runs_the_pipeline_no_longer_produces`: 39 live runs (each filer's earliest year,
  and Altman years with no primary filing) that no scoring loop rewrites, 8 of them computed
  Altman runs without arithmetic. Found by the rescore; it blocks no AC here.

## Out of scope

- Anything on the page. That's Ops 14.
- Changing what `value` means for Beneish. AC 1 keeps it, so no reader has to change.

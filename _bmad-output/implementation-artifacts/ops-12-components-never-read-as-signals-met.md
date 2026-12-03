# Ops 12: Components never read as "signals met"

Status: review
Date: 2026-11-30
Closes: `explanation_components_read_as_signals_met` (engineering-findings.yaml)
Scope: user-visible explanation text and a formula-spec field, so live-data DoD step 5
(render it in a browser) applies. No figure, mapping or ingestion changes, so steps 1-4 and 6
do not apply.
Design: none. The wording changes, and the layout stays the same.

## Why

Altman's X1-X5 and Beneish's eight indices are components of a formula, not tests. The
scorers mark a computed component `pass`, so every Altman and Beneish explanation says
"Signals met: Working Capital, EBIT, …". Ops 6b's plain names make it read as a claim the
company passed. Only Piotroski's nine conditions and Sloan's threshold are actually met or
not met.

## Acceptance criteria

1. Each scored model's formula spec declares `signal_kind`:
   - `condition` for `piotroski_v1` and `sloan_v1`;
   - `component` for `altman_v1` and `beneish_v1`.

   The loader exposes it as `FormulaSpec.signal_kind`.
2. The template chooses its wording from the run's `formula_version` spec, never from the
   model name.
3. Condition models keep "Signals met: …" / "Signals not met: …", word for word.
4. Component models never print "Signals met" or "Signals not met". Computed components read
   "Components computed: …". Missing ones keep "Insufficient data for: …".
5. If a spec has no `signal_kind`, or the spec cannot be found, the sentence uses the neutral
   component wording. It never claims a signal was met. A test fails if any scored model's
   spec omits the field.
6. Tests use literal expected sentences. Each wording line is mutated to confirm a test
   catches it.
7. Rendered in a browser, on:
   - an Altman card (computed, and one with a missing component if the dev store has one);
   - a Beneish card;
   - a Piotroski card, unchanged;
   - a Sloan card, unchanged.

## Tasks

- [x] Add `signal_kind` to the four specs, and add `FormulaSpec.signal_kind` (AC 1).
      *The field only changes wording; the arithmetic is untouched, so the specs stay at v1.*
- [x] `explanation/template.py`: wording by `signal_kind` (AC 2-5).
- [x] Tests (AC 3-6): `tests/test_explanation_signal_kind.py`, 7 tests, every sentence a literal.
- [x] Findings: resolved `explanation_components_read_as_signals_met`, and added the ✓ badge
      to `breakdown_rows_show_internal_keys`.
- [x] Pre-review checks (CLAUDE.md Story workflow rule 5):
  - **Behaviour search:** "Signals met" also appeared as the example in `signal_labels.py`'s
    docstring; it was corrected.
  - **Mutations, each caught:**
    - M1: the component wording reverted to "Signals met" → 4 tests fail.
    - M2: an unknown spec falls back to `condition` → the unknown-spec test fails.
    - M3: `== "condition"` changed to `!= "component"` → the unknown-spec test fails.
    - M4: `altman_v1` declared `condition` → 3 tests fail.
- [x] Browser render (AC 7):
  - **AAPL FY2026:** Altman 12.70 and Beneish -2.52 read "Components computed: …". Piotroski 9
    and Sloan -0.03 keep "Signals met".
  - **BCE FY2019:** Altman partial reads "Components computed: Working Capital, Retained
    Earnings, EBIT, Sales Turnover. Insufficient data for: Market Value of Equity."
  - Neither page has a component sentence that says "met".
  - **Sweep:** `scripts/check_explanation_wording.py` covered all 901 explanations on the 14
    companies. Of 443 Altman and Beneish sentences, 0 say "met". Piotroski and Sloan's wording
    is unchanged. The script fails on 0 explanations read; its first run read the wrong field
    and would otherwise have passed.

## Deferred

- The ✓ "pass" badge on each Altman and Beneish breakdown row makes the same claim visually.
  It is a UI change in the same rows as `breakdown_rows_show_internal_keys`, so it moves to
  that story, which needs mockups.

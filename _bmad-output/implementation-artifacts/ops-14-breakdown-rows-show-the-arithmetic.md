# Ops 14: Breakdown rows show the arithmetic

Status: review
Date: 2026-12-01
Closes: `breakdown_rows_show_internal_keys` (engineering-findings.yaml)
Scope: the expanded model card on `/company/[ticker]`
(`frontend/app/company/[ticker]/page.tsx`, the `lens.signals.map` block, ~lines 378-410). It
renders figures to a user, so live-data DoD step 5 (browser render) applies. The figures come
from Ops 13 and none is computed here.
Design: `.mockups/breakdown-rows/c-contribution-table.html` (git-ignored), chosen 2026-12-01.

## Why

Each breakdown row shows a raw key (`x1_working_capital`) and a green ✓ "pass" badge. On
Altman and Beneish that ✓ claims a component "passed", the claim Ops 12 removed from the
sentence. Variant C replaces the rows with tables: condition models show what was met, and
component models show input × weight = contribution, adding up to the score.

## Acceptance criteria

1. The layout is chosen by the API's `signal_kind` (Ops 13), never by the model name.
2. **Condition table** (Piotroski, Sloan): columns Result, Condition, Sources.
   - Result is ✓ Met, ✗ Not met, or – No data. The tri-state colour and icon still carry the
     status (AD-16 Accessibility Floor).
   - Piotroski's footer reads "N of M met". N and M come from the signals' statuses, since the
     score itself is that count.
   - Sloan's single row also shows its value.
3. **Arithmetic table** (Altman, Beneish): columns Component, Input (Altman: "Input ratio",
   Beneish: "Index"), × Weight, = Adds. *No Sources column (decided 2026-12-01): neither
   scorer records which facts it read, so the dev store holds 0 fact links for either model
   and the column would always be empty. Deferred to
   `component_scores_record_no_input_facts`, which adds the column back.*
   - Every number is the API's display string. The page does no arithmetic and formats no float.
   - Beneish has a Constant row from `constant_display`.
   - The footer's total is the lens's `display_value`.
   - **No status badge** on component rows.
4. An insufficient-data component shows "—" in all three number cells. If the score itself is
   null, the footer shows "Insufficient data", not a number. A computed component with no
   arithmetic strings (the 8 Altman runs in `live_score_runs_the_pipeline_no_longer_produces`,
   e.g. SHOP FY2023) shows its stored `value` as "Adds" only, with no badge and no made-up
   input or weight.
5. Labels come from `SIGNAL_LABEL` and stay `Term`-linked where a Term exists. No raw signal
   key is visible anywhere in the card.
6. Source chips read as words ("Net income · FY2026"), from one canonical-concept label map.
   No map existed (searched 2026-12-01), so `frontend/app/lib/conceptLabels.json` is added. A
   chip can only cite a scored formula's input, so a test fails unless its keys equal the
   union of the four specs' `inputs` (17 concepts), with nothing missing and nothing extra.
   An unknown concept falls back to its raw name rather than disappearing.
7. Under 640px the tables stack to one block per row, keeping every value and label.
8. Tests (vitest) with literal expected text: one condition card, one Altman card, one
   Beneish card with its constant, one partial Altman card. Each key line is mutated to confirm
   a test catches it.
9. Rendered in a browser (DoD step 5), choosing subjects by code path:
   - **AAPL FY2026:** Altman, Beneish and Sloan;
   - **CPB FY2024:** Piotroski with met, not-met and no-data rows;
   - **BCE FY2019:** Altman with a missing component;
   - one financial-sector filer, where Altman and Beneish are excluded;
   - a 375px-wide viewport.

## Tasks

- [x] Frontend types for the Ops 13 fields (`page.tsx` Signal / LensScore).
- [x] `components/SignalBreakdown.tsx`: condition and arithmetic tables (AC 1-5, 7). The page's
      old row list, `isTermId` and the now-unused imports are removed.
- [x] `app/lib/conceptLabels.json` (17 concepts) and `CitationChip`'s optional `label` (AC 6).
      Other chip users (e.g. the reverse DCF inputs) are unchanged.
- [x] Tests (AC 8): `SignalBreakdown.render.test.tsx` (15 tests), `tests/test_concept_labels.py`.
- [x] Browser render (AC 9): see `breakdown_rows_show_internal_keys.resolved_by`. No dev
      filer is financial-sector; the excluded shape (every component missing, no score) is
      covered by render tests.
- [x] Findings: resolved `breakdown_rows_show_internal_keys`; new
      `component_scores_record_no_input_facts` (decided: defer the Sources column) and
      `what_changed_shows_raw_signal_keys` (from the behaviour search).
- [x] Pre-review checks: 18/18 mutations caught; see the PR body.

## Notes

- A pre-Ops-13 component (8 legacy Altman runs) prints its stored `value` under Adds at the
  stored precision (e.g. `0.57106`), not four places: formatting that float here would be the
  Ops 11 defect. It goes away with `live_score_runs_the_pipeline_no_longer_produces`.
- Not changed here: `make web-build` passes no API URL, so locally it fetches
  `http://localhost:8000` (the riskpulse port) at build time and fails. CI sets
  `ALLOW_OFFLINE_BUILD`. Built here with `make web-build NEXT_PUBLIC_API_BASE_URL=http://localhost:8001`.
  A one-line Makefile fix for a later chore.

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
   arithmetic strings (the 8 legacy Altman runs, e.g. SHOP FY2023, and EVERY Altman and
   Beneish run in production until `make rescore` runs there) shows "—" in all three cells,
   with a caption saying the breakdown was not stored. *(Amended in Codex round 1: this AC
   first said to show the stored `value` under Adds. That is Altman's weighted term but
   Beneish's raw index, so Beneish would have printed a wrong figure.)*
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

## Codex round 1 (2026-12-01): request changes, two blocking

- [x] **Blocking F1, a legacy Beneish index shown as its contribution:** the stored-`value`
      fallback is gone. A row without arithmetic shows dashes and a caption. Fixed without
      model-name logic: the frontend no longer needs to know what `value` means per model.
- [x] **Blocking F2, phone condition rows lost their labels:** Result / Condition / Sources
      on each stacked cell; a row without sources shows "—".
- [x] **Should-fix F3-F5:** tests for definition links, tri-state icons and colours, and
      the page's CIK. For F5 the model card moved out of the async page into an exported
      `LensCard` (like `CompactVerdictCard`), so its real wiring renders in a test.
- [x] Re-verified in the browser: SHOP FY2023 shows dashes and the caption, SHOP FY2025
      shows its arithmetic and no caption; CPB FY2024 at 375px keeps all three labels.
- [x] Mutations: 25/25 caught, including Codex's five (C1-C5).
- Not covered: `CompanyPage` passing `data.cik` into `LensCard`.

## Codex round 2 (2026-12-01): request changes, no blocking

All five round-1 fixes verified (mutations fail the suite; CPB FY2024 at 373px keeps every
label; SHOP FY2023 shows dashes and the caption). Per story rule 5, no round 3.

- [x] **Should-fix F1, caption `some` vs `every` untested:** every legacy run in dev (SHOP
      FY2023 and FY2015, BCE FY2016) mixes computed components without arithmetic and a
      missing one, with no score. The single-row cases couldn't tell `some` from `every`, and
      `every` dropped SHOP FY2023's caption live with the suite green. New `it.each` case of
      that shape, Altman and Beneish. Mutation `some`→`every` now fails both (2 failed);
      restored, 253/253 pass, lint and types clean.
- Not done, nit F2: the caption says "this score" on cards whose total is "Insufficient
  data". Wording only; left for whoever next touches the caption. It is an async server
  component that fetches, so it can't render in vitest; the browser check covers it.

## Notes
- Not changed here: `make web-build` passes no API URL, so locally it fetches
  `http://localhost:8000` (the riskpulse port) at build time and fails. CI sets
  `ALLOW_OFFLINE_BUILD`. Built here with `make web-build NEXT_PUBLIC_API_BASE_URL=http://localhost:8001`.
  A one-line Makefile fix for a later chore.

# Ops 14: Breakdown rows show the arithmetic

Status: blocked on Ops 13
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
   Beneish: "Index"), × Weight, = Adds, Sources.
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
   Look for an existing map (backend or frontend) before adding one. If one is added, a test
   fails when a concept in the mapping specs has no label.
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

- [ ] Frontend types for the Ops 13 fields.
- [ ] Condition table and arithmetic table components (AC 1-5, 7).
- [ ] Concept label map, found or added (AC 6).
- [ ] Tests (AC 8).
- [ ] Browser render, with screenshots in the PR (AC 9).
- [ ] Findings: resolve `breakdown_rows_show_internal_keys`.
- [ ] Pre-review checks (CLAUDE.md Story workflow rule 5).

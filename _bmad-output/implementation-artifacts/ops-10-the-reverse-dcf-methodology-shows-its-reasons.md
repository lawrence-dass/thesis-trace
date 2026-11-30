# Ops 10: The reverse DCF methodology page shows its reasons

Status: review
Date: 2026-11-29
Closes: `reverse_dcf_methodology_page_does_not_render_rationales` (engineering-findings.yaml)
Scope: user-visible text and a wording edit to a formula spec (`reverse_dcf_v2`). No stored
figure changes. The live-data definition of done applies only in part: step 5 (render it in
a browser) applies; steps 1, 2, 4 and 6 do not, because no figure or concept coverage changes.
Design: mockup B, `.mockups/methodology-rationales/b-reader-questions.html` (git-ignored,
local only). Lawrence chose it on 2026-11-29 over A (spec order) and C (compact disclosures).

## Why

`reverse_dcf_v2.yaml` says each `rationale` "is rendered verbatim on /methodology". The API
publishes them: `explanation/methodology.py` returns `authorship`, `assumptions`, `solver`,
`enterprise_value`, `free_cash_flow`, `caveats`, `comparison` and `attribution` with the
maintainer notes removed. But `/methodology/reverse_dcf` renders only `description` and
`inputs`. That leaves eight published blocks unread, including the guard that matters most:
"This is not a valuation and not a price target". The spec makes a claim about the page that
nothing performs or tests.

## Decisions (Lawrence, 2026-11-29)

1. **Layout B.** Reader-question headings. "Not a valuation" sits beside the description at
   the top, and the five assumptions form one table (assumption | our choice | why).
2. **Fix two wording errors in v2 in place.** A-3 says "a future pound" in a US-primary
   universe, so it becomes "a future dollar". `sensitivity_grid.unresolved_cells` says
   "silently quietly", which becomes "silently". The edit is wording only: no stored figure
   changes and no spec hash exists, so no v3 is needed. Neither string is copied onto stored
   rows (only `attribution` and the caveat texts are). v1 gets the same edit:
   `test_v2_carries_every_v1_assumption_unchanged` requires the two versions to match block
   for block, prose included, with one exception (`solve_target`'s "today's price" wording).
   v1 is not a frozen record.
3. **Render only what the API already publishes.** `sensitivity_grid` (unresolved-cell and
   no-midpoint reasons) and `insufficient_data_when` are not in the payload. They stay out
   and are logged as a deferred finding. Consequence: the "range shown" row names its two
   axes but not their numeric bounds, because those bounds are not published.

## Acceptance criteria

1. `/methodology/reverse_dcf` renders, in this order: header; the description card with the
   `attribution` text beneath it under a "Not a valuation." lead; "Who chose these
   assumptions" (`authorship.statement` with an "Our judgment" badge); "What we assumed,
   and why" (table); "What the price is compared against" (`comparison.rationale`); "Read it
   with care when…" (one caveat callout per `caveats[]`); "Inputs and arithmetic" (input
   chips, the `enterprise_value` and `free_cash_flow` expressions, and the solver's search range).
2. Every `rationale` under `assumptions`, every `caveats[].rationale`,
   `comparison.rationale`, `authorship.statement` and `attribution` appears verbatim on the
   page, whitespace-collapsed.
3. The assumptions table has one row per published assumption, in payload order. Known keys
   get a plain label and a "choice" cell built only from published fields:
   - `forecast_horizon` "Forecast horizon": `years` years
   - `terminal_value_method` "After year five": grows forever at `default_terminal_growth`
   - `discount_rate` "Discount rate": `default`, your setting, with a "Convention" badge when
     `default_origin` is `convention_not_computed`
   - `solve_target` "What it solves for": revenue growth, cash margin held
   - `sensitivity_axes` "The range shown": the two `axes`, joined with ×
4. An assumption key the frontend does not know still renders a row: the key as its label,
   an empty choice cell, and its rationale. A new spec assumption can never be dropped silently.
5. A caveat's heading is "…" + its `applies_when`, verbatim, continuing the section heading
   "Read it with care when…". The frontend writes no caveat prose of its own. *(Amended
   after rendering: the story's first draft had "…when ", which made the page say "when"
   twice.)*
6. Rates render as percentages with trailing zeros stripped: "0.025" becomes 2.5%, "0.10"
   becomes 10%, and the solver bounds "-0.50" and "1.00" become −50% and +100%. These are spec
   constants, not computed figures, so formatting them on read is presentation (AD-1 is not
   engaged).
7. The four academic models' pages are unchanged: none of the new sections renders for them.
8. The two wording edits are made in `reverse_dcf_v2.yaml` and `reverse_dcf_v1.yaml`, and
   `test_v2_carries_every_v1_assumption_unchanged` still passes. No other spec text changes.
9. A shared fixture, `frontend/app/methodology/[model]/reverseDcfMethodology.fixture.json`,
   holds the exact `get_methodology("reverse_dcf")` payload. A backend test fails when the
   payload and the fixture differ. A frontend test renders the section from the fixture and
   fails when any string from AC 2 is missing from the output.
10. The page works at 360px: the table stacks each row, and nothing scrolls horizontally.
    It also works in dark theme (tokens only, no literal colours).

## Tasks

- [x] Spec wording: "pound" → "dollar" (A-3) and "silently quietly" → "silently", in v2
      and v1 (AC 8). Grep the backend for any test pinning the old strings. *None pinned
      the strings. The v1/v2 parity test caught the v2-only edit.*
- [x] Generate the fixture from `get_methodology("reverse_dcf")` with a script in
      `scripts/`, run with `make py F=`. Commit the script so the fixture can be regenerated.
      *`scripts/write_reverse_dcf_methodology_fixture.py`.*
- [x] Backend test: payload == fixture (AC 9).
      *`test_reverse_dcf_methodology_fixture_matches_the_payload`.*
- [x] `frontend/app/methodology/[model]/ReverseDcfMethodology.tsx`: a synchronous component
      taking the payload. Includes the label map and percent formatter (AC 1, 3-6, 10).
      *The solver line states only the published range. It does not paraphrase the stripped
      maintainer note.*
- [x] `page.tsx`: extend the `Methodology` type, and render `ReverseDcfMethodology` when the
      payload carries `assumptions` (AC 1, 7).
- [x] `ReverseDcfMethodology.test.tsx`: every AC 2 string present; table row count equals
      the assumption count; an unknown key still renders (AC 4); caveat headings verbatim (AC 5);
      percent formatting (AC 6); the academic payload renders none of the new headings (AC 7).
      *The page-level tests render the real async page with `apiGet` mocked. One more test
      proves the rationale check can fail.*
- [x] Run `make test`, frontend `npm test`, `tsc` and `eslint`. All must be clean.
      *743 backend, 224 frontend, tsc, eslint and ruff all clean.*
- [x] Render `/methodology/reverse_dcf` in a browser, light and dark, at desktop and 360px.
      Also render `/methodology/piotroski` to confirm AC 7.
      *Found and fixed one defect: the caveat headings said "when" twice (AC 5 amended, and
      a test added). 360px was measured in a 360px same-origin iframe because Chrome's
      minimum window is 606px: scrollWidth equals clientWidth, nothing overflows, and the
      table stacks. Piotroski shows its usual five sections and none of the new ones.*
- [x] engineering-findings.yaml: close `reverse_dcf_methodology_page_does_not_render_rationales`,
      and add a deferred finding for the unpublished `sensitivity_grid` and
      `insufficient_data_when` text (decision 3).
      *Added as `reverse_dcf_methodology_omits_grid_and_no_answer_reasons`.*
- [x] Commit, push, open the PR, and hand over a Codex review prompt. Do not merge.
      *PR #171.*

## Codex review, round 1 (2026-11-30, commit 9a0ef10): MERGE AFTER FIXES

All four findings were real, and all four are fixed on this branch.

1. **Blocking.** The new finding was missing from `CURATED_SECTIONS`, so
   `test_every_finding_is_curated` failed. The "743 pass" claim above was measured
   BEFORE the finding was added; after that only the three YAML-parsing test files were
   re-run. Fixed in `backend/tests/test_sprint_status.py`. The full suite was re-run:
   743 passed.
2. **Should-fix.** The fidelity test normalised both sides with the production
   `collapse()`, so a `collapse()` that dropped "not" passed 16/16. The expectations now
   use an independent whitespace-only `squash()`, and a new test pins the three guard
   sentences literally. Codex's mutation was re-run and now fails 3 tests.
3. **Should-fix.** `hidden` on `<thead>` removed the column headers from the
   accessibility tree below 640px. It is now `sr-only sm:not-sr-only`, with explicit
   table/row/columnheader/cell roles. Verified in the browser: visible at 1280px, 1px and
   absolutely positioned at 360px, no horizontal overflow.
4. **Should-fix.** `percent()` lost digits past 6 places and read "" or " " as 0%. It now
   validates `^-?\d+(\.\d+)?$` and shifts the decimal point as a string. Invalid input
   returns null, and the caller shows no setting (tested).

After the fixes: 743 backend, 240 frontend, tsc, eslint and ruff all clean.

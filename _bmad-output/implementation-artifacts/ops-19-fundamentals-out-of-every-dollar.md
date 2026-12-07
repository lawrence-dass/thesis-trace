# Ops 19: The Fundamentals block reads as "out of every $1 of revenue"

Status: done (merged #210 as 5c5b8f1; deployed to Render and verified in prod 2026-12-06)
Date: 2026-12-06
Issue: closes #204 (M2: Page ready, due 2027-01-08). #205 (the "See the full breakdown" table)
follows it and is NOT part of this story.
Scope: one new API field computed in Python, and a rewrite of the Fundamentals card's body.
**No migration, no ingestion, no EDGAR fetch, no mapping change, no score change.** The one new
figure is the cents, which ThesisTrace computes from filed figures and says so on the page.

## Why

Story 10.4's waterfall draws five floating bars. The grey bars don't visibly subtract, it shows
no margins, "Other" is defined only in a footnote, and there is no one-line takeaway. Lawrence
chose option A on 2026-12-05 from three mockups (Sankey, annotated waterfall, per-dollar):
`.mockups/fundamentals/final-a-with-breakdown.html`, top half (git-ignored).

## Decisions

Already made (Lawrence, 2026-12-05, recorded on #204):
- One sentence, one 100% bar, one legend row per part, a revenue total row, market value as
  today, and a caption saying ThesisTrace computes the cents.
- Cents are computed in Python and served by the API, never in the browser.
- One decimal place, and the parts sum to exactly $1.00. KO FY2025: 38.4 / 34.3 / 27.3.
- A filer with no cost-of-revenue line (CP, QSR) shows a two-part bar plus the existing
  "not disclosed" reason. A part is never drawn at zero width.

Made while writing this story (2026-12-06):
- **D-19-1: the parts sum to $1.00 by the largest-remainder method.** Measured on the 13 live
  filers (prod API, 2026-12-06): plain half-up rounding gives CCJ 99.9¢ (72.1/10.9/16.9) and
  OTEX 100.1¢ (26.3/61.5/12.3), so the rule is needed today, not in theory. Method: floor each
  part to a tenth (toward negative infinity), then give one extra tenth to each of the parts
  with the largest remainders until the total is 100.0. Ties go to the earlier part in bar
  order. Expected: **CCJ 72.1 / 11.0 / 16.9, OTEX 26.3 / 61.5 / 12.2.**
- **D-19-2 (Lawrence, 2026-12-06): a loss year draws no bar but keeps the rows.** If any part
  is negative (earnings below zero, or "other" below zero because earnings exceed gross
  profit), the API sends `bar: false` and a reason. The sentence says "it lost N¢". The legend
  rows keep their amounts and signed cents, and the cents still sum to 100.0. All 13 live
  filers are profitable today, so this path is pinned by a synthetic test.
- **D-19-3 (Lawrence, 2026-12-06): the middle part keeps a citation chip.** Every figure on the
  block stays cited. The chip uses the existing derived provenance
  (`fundamentals_v1.other_from_*`), and Ops 18b's card already explains it as derived, not
  filed. The mockup's hover definition stays too, as a `Term`.
- **D-19-5 (found while implementing): parts that don't add up to revenue get no split.** If a
  filer's FILED gross profit differs from revenue minus its filed cost of revenue, cost + other
  + earnings ≠ revenue, and forcing the cents to $1.00 would hide that. `per_dollar` is then
  null and the card shows the filed tiles. Revenue at or below zero is treated the same way.
  No live filer has either case (all 13 add up exactly).
- **D-19-4: the API's `waterfall` field stays.** The page stops rendering it, but the citation
  map's derived keys and a stale cached `/overview` both still refer to it. #205 decides
  whether it goes.

## Acceptance criteria

1. **API: `fundamentals.per_dollar`.** `FundamentalsOut` gains `per_dollar`, built in
   `fundamentals/engine.py` and serialized in `api/repository.py`:
   - `parts`: the PRESENT decrease parts in bar order (`cost_of_revenue` if present, then
     `other`, then `earnings`). Each has `stage`, `cents` (a decimal string with exactly one
     decimal place, such as `"38.4"` or `"-4.2"`), and the same `figure` (value plus
     provenance) the waterfall carries for that stage.
   - `bar`: true when every part's value is above zero, otherwise false.
   - `bar_reason`: null when `bar` is true, otherwise a plain sentence saying a part is
     negative this year, so the 100% bar can't show it.
   - An absent stage (CP, QSR cost of revenue) is left out of `parts` and never gets a `"0.0"`.
2. **Cents rule (D-19-1).** Each part's cents are its value ÷ revenue × 100, computed with
   `Decimal` and summed to exactly `100.0` by the largest-remainder method above. No float
   enters the calculation. Literal expectations: KO FY2025 `38.4/34.3/27.3`, CCJ FY2025
   `72.1/11.0/16.9`, OTEX FY2026 `26.3/61.5/12.2`, CP FY2025 `72.5/27.5`.
3. **Sentence.** The card opens with "Out of every **$1.00** {name} brought in, it kept
   **{earnings cents}¢** as earnings.", where name is `display_name ?? name`, the same rule
   `ReverseDcfCard` uses. In a loss year it reads "…, it lost **{|cents|}¢**." The browser
   prints the API's string and does no arithmetic, except dropping the minus sign in the
   "lost" sentence.
4. **Bar.** When `bar` is true, one horizontal 100% bar is drawn with one segment per part.
   Each segment's width is its cents as a percentage (`"38.4"` → `38.4%`), and each is labelled
   with its cents. A segment whose cents are `"0.0"` is not drawn (its row still shows).
   Accessibility: the bar has `role="img"` and an `aria-label` listing every part. It can be
   `role="img"` because, unlike the old SVG, it contains no links; the chips are in the
   legend. When `bar` is false, the bar is replaced by `bar_reason` as text.
5. **Legend rows**, one per part, in bar order: colour swatch · plain-language name ·
   citation chip · compact amount · cents. Names: "Cost of making what it sold",
   "Running the business, interest & tax" (a `Term` whose definition is the mockup's hover
   text), "Kept as earnings" (or "Lost" in a loss year). Then a total row: "Revenue" · its
   chip · compact amount · "$1.00". Every chip is the existing `CitationChip`, so it opens
   Ops 18b's card.
6. **No cost of revenue (CP).** The bar has two segments and the legend two part rows, and the
   existing `NO_COST_DETAIL_REASON` text shows under the bar. The middle row's definition
   reads "revenue minus earnings" rather than "gross profit minus earnings", following which
   derivation the API served.
7. **Unchanged:** the card header (FUNDAMENTALS · FY), the market value tile with its
   as-of/source line or its reason, `FundamentalsCard` returning nothing when `data` is null,
   and the API's `revenue`, `earnings`, `market_value` and `waterfall` fields.
8. **Caption:** "Cents are each figure ÷ revenue, computed by ThesisTrace from the filed figures
   (one decimal, so they sum to $1.00)." It replaces the old "Other" footnote.
9. **The waterfall rendering is removed**: `WaterfallChart`, `waterfallSegments`, its test,
   and the folder-URL `<a>` links in the SVG (`Fundamentals.tsx:229-238`), which Ops 18b listed
   as not-a-chip leftovers.

## Tasks

- [x] T1 Engine (AC 1, 2): `PerDollarPart` / `PerDollar` dataclasses and a
  `per_dollar(fund)` function in `fundamentals/engine.py`, plus the largest-remainder helper.
  - [x] Tests in `test_fundamentals.py` with LITERAL expectations: KO, CCJ, OTEX, CP (values
        from the table in Dev Notes), a synthetic loss year (revenue 100, cost 70, other 40,
        earnings −10 → `70.0/40.0/-10.0`, `bar` false), a tie case, and "always sums to 100.0"
        over every case.
- [x] T2 API (AC 1, 7): `PerDollarPartOut` / `PerDollarOut` in `api/schemas.py`; serialize in
  `repository.py` with `_fundamentals_figure_out` so each part's provenance is identical to its
  waterfall bar's. API test asserting KO's `per_dollar` over the dev DB or fixture.
- [x] T3 Frontend types and card (AC 3-6, 8): rewrite `FundamentalsCard`'s body. Add
  `per_dollar` to the `Fundamentals` type as OPTIONAL. If it is missing (a stale cached
  `/overview` from before the deploy), the card shows the header, market value and chips for
  revenue and earnings, and no bar. It never computes cents itself.
- [x] T4 Remove the waterfall rendering (AC 9), then grep by behaviour: `toFixed`, `/ revenue`,
  `* 100`, `Math.round` in `Fundamentals.tsx` must find nothing that computes a figure.
- [x] T5 Frontend tests: a `Fundamentals.render.test.tsx` (vitest + @testing-library/react +
  jsdom; copy `WhatChanged.render.test.tsx`'s setup, including however it supplies the
  citation provider that `CitationChip` needs) that renders KO (3 segments, widths
  `38.4%/34.3%/27.3%`), CP (2 segments plus the reason), the loss case (no bar, "lost 10.0¢"),
  and a missing `per_dollar` (no bar, no crash).
- [x] T6 Pre-review checks (CLAUDE.md story rule 5): full suite after the last edit
  (`make test` and the frontend tests); mutations, each confirmed caught: (a) swap floor for
  half-up in the remainder step, (b) give the leftover tenth to the smallest remainder,
  (c) drop the `value > 0` check behind `bar`, (d) take the frontend segment width from the
  amount instead of `cents`, (e) remove the absent-stage filter. Record results in the PR body.
- [x] T7 Live-data DoD:
  - [x] (1) engineering-findings.yaml: no existing answer for the cents. Checked 2026-12-06,
        no entry covers per-dollar presentation (grep `per_dollar|cents`).
  - [x] (2) Per-year coverage against data.sec.gov: **not applicable**, since no concept,
        mapping or ingestion changes. The inputs are the four canonical facts Story 10.4
        already verified live.
  - [x] (3) Mapping-spec notes: not applicable, for the same reason. CP and QSR having no cost
        of revenue is the recorded decision in `engine.py`'s docstring.
  - [x] (4) Golden fixture: no golden entry is added. Cents are presentation arithmetic, pinned
        by T1's literals taken from prod values.
  - [x] (5) Browser, local (`make api` + `make web`, :8001/:3001), subjects by code path:
        **KO** (three parts, plain rounding), **OTEX** (largest remainder takes away a tenth),
        **CCJ** (largest remainder adds one), **CP** (no cost of revenue). Light and dark
        theme, one phone width. Click one chip per part type (filed, derived) to confirm Ops
        18b's card opens.
  - [x] (6) Record `ops_19_per_dollar_render` in engineering-findings.yaml: subjects, the
        cents shown, and that they summed to $1.00.
  - [x] (7) Triage anything found: blocking only if it contradicts these ACs or shows a wrong
        figure.
- [x] T8 Story file: Review focus filled, Status → review; PR body `Closes #204`.

## Dev Notes

**Live inputs (prod API `/overview`, 2026-12-06), in millions, unless shown otherwise.** Use them
as the literals for T1 and the expected values for T7(5):

| Filer | FY | Revenue | Cost of revenue | Other | Earnings | Cents (D-19-1) |
|---|---|---|---|---|---|---|
| KO | 2025 | 47,941 | 18,397 | 16,437 | 13,107 | 38.4 / 34.3 / 27.3 |
| CCJ | 2025 | 3,481.933 | 2,511.660 | 380.731 | 589.542 | 72.1 / 11.0 / 16.9 |
| OTEX | 2026 | 5,246.401 | 1,377.940 | 3,225.439 | 643.022 | 26.3 / 61.5 / 12.2 |
| CP | 2025 | 15,078 | (absent) | 10,937 | 4,141 | 72.5 / 27.5 |

CCJ check: raw 72.133 / 10.934 / 16.931; floors 72.1 / 10.9 / 16.9 = 99.9; the largest remainder
(.034) goes to the middle part. OTEX check: raw 26.264 / 61.478 / 12.256; floors 26.2 / 61.4 /
12.2 = 99.8; two tenths go to .078 (61.4→61.5) and .064 (26.2→26.3). In every live case,
cost + other + earnings = revenue exactly, because the engine derives "other" as the
difference.

**Files and what to preserve:**
- `backend/fundamentals/engine.py`: `fundamentals_for_facts` stays as is. Add `per_dollar` as a
  pure function over its `Fundamentals` result (no new query, AD-1). The stage names and
  derivation constants are reused, not retyped. `FUNDAMENTALS_RULE_OPERANDS` is untouched, so
  Ops 18b's citation rules keep working.
- `backend/api/schemas.py:421-464`: add the two new models next to `WaterfallBarOut`; keep
  `waterfall`.
- `backend/api/repository.py:473-525`: build `per_dollar` from the same `fund` and `anchor`.
  A part's `figure` must be produced by the same `_fundamentals_figure_out` call as its
  waterfall bar, or a chip on the legend could cite something different from the old bar.
- `frontend/app/components/Fundamentals.tsx`: `StatTile` stays for market value. Revenue and
  earnings move from tiles into the legend (the mockup has no revenue/earnings tiles).
  `compactAmount` stays the only amount formatter. Colours: cost uses the old "decrease" grey
  (`--color-ink-faint`), other uses a neutral token, and earnings uses `--color-brand-500`.
  Check text contrast on each segment in both themes (WCAG AA), as Codex did on #95.
- `frontend/app/company/[ticker]/CompanyReport.tsx:471`: passes `data.fundamentals` and `cik`.
  Also pass `companyName={data.display_name ?? data.name}`, as line 521 does.
- `Term` (Story 11.5) supplies the hover-and-tap definition. Don't use a bare `title`
  attribute, which doesn't work on touch.

**Project rules that bite here:** the deterministic boundary (cents in Python only); the
`ROUND_HALF_UP` vs half-even trap (project-context, 2026-08-13), which is why D-19-1 is
explicit about floor; a predicate and its display must read the same quantity (2026-08-14),
so `bar` and the segment widths both come from the served cents and value, never a
re-derivation; never a zero-width part (AD-16).

## Out of scope / deferred

- The "See the full breakdown" table (operating profit, profit before tax, tax and other
  items, FY-over-FY change): **#205**, next.
- Removing the API's `waterfall` field: #205 decides (D-19-4).
- Mapping an income-tax concept so "tax and other items" can be split: backlog (it belongs
  to #205's table anyway).
- Registry names in the sentence ("COCA COLA CO") when `display_name` is missing: same
  fallback as ReverseDcfCard, so not new. Backlog if it reads badly.
- Phone-width overflow elsewhere on the page: already in the backlog from 13.8a.
- `Term`'s trigger centres its text when it wraps ("Running the business, interest & tax" at
  phone width). That's styling in the shared `Term` component, used on every model page.
  Backlog.

## Implementation notes — 2026-12-06

- Verification lives in `engineering-findings.yaml#ops_19_per_dollar_render`.
- Narrowing the card to 358px found two defects in this story's own layout, fixed before
  review: the legend overflowed (name column now `minmax(0,1fr)`), and a narrow segment
  clipped its label (now hidden by a CSS container query under 3rem). Real phone breakpoints
  were not exercised because the browser window couldn't be resized.
- Mutation `value > 0` → `>= 0` survived until `test_per_dollar_break_even_draws_no_bar`
  was added. The other 12 were caught on first try.

## Codex review — 2026-12-06

Reviewed aa039db against main 84a990f using docs/CODE_REVIEW.md, with independent
blind, edge-case, acceptance and verification-gap passes. The original branch had
two blocking findings and two should-fix verification gaps. All are fixed; status
stays **review**, and no merge was performed.

### Review Findings

- [x] **F1 — Blocking: division precision changes remainder ties and can fail the overview.**
  `backend/fundamentals/engine.py:270`. Before the fix, shares of 4 / 1 / 25 from a
  revenue of 30 returned `13.3/3.4/83.3`; all exact fractional remainders tie, so
  D-19-1 requires `13.4/3.3/83.3`. Valid NUMERIC(28,6) facts (revenue 0.000001,
  cost 10000000000000000000, earnings -10000000000000000000) also raised
  InvalidOperation. `make test-one T='tests/test_fundamentals.py
  tests/test_per_dollar_precision.py'` reproduced three failures before the fix,
  then passed 22 tests. Fixed in **9d37813**: exact Decimal quotient/remainder
  arithmetic, negative-remainder floor correction, and scoped precision for both
  allocation and the add-up guard. The tie rule was correct; the implementation's
  recurring division was wrong. Existing fundamentals/waterfall figures stay unchanged.
- [x] **F2 — Blocking: a small loss says “kept as earnings”.**
  `frontend/app/components/Fundamentals.tsx:214`. Revenue 100, cost 60 and earnings
  -0.01 legitimately allocate `60.0/40.0/0.0`, with no bar. `make web-test` exited 2:
  `a loss allocated zero cents still says lost and names its signed amount Lost`
  received “it kept 0.0¢ as earnings” instead of “it lost 0.0¢”. Fixed in
  **6bd1b83**: choose the words from the served amount's sign, while still printing
  the served cents unchanged. This is a comparison, not a cents calculation; the
  browser neither re-rounds nor apportions a figure. Profit at 0.0¢ is tested too.
- [x] **F3 — Should-fix: the company-page name/citation wiring was untested.**
  `frontend/app/company/[ticker]/CompanyReport.tsx:474`. Removing only the
  companyName prop left all original 353 frontend tests passing. The new real-page
  tests fail both display-name and registry-name expectations under that mutation.
  Fixed in **e3b735d**: literal full-page fixtures also open the derived middle
  card, check its two inputs, and verify a cost part with a distinct accession and
  document. The audit additionally removes the Fundamentals CIK prop.
- [x] **F4 — Should-fix: the API oracle could agree with the same wrong output;
  the figure-identity loop could be empty.** `backend/tests/test_citations_api.py:289`
  and `backend/tests/test_fundamentals.py:269`. Replacing the serializer's value
  with 0.0 passed all eight API tests because each part was compared only with its
  own response's waterfall. Returning an empty parts list passed the isolated
  identity test. Fixed in **101231b**: literal serialized values and provenance
  for every part, revenue and earnings, plus an explicit stage-list assertion
  before the identity loop. Each mutation now fails its named assertion; production
  sources were restored. Focused checks: 27 passed.

All nine ACs are met after the fixes. No decision attributed to Lawrence was changed.
The full-breakdown table (#205), shared Term alignment, registry-name fallback and
whole-page phone overflow remain outside this story.

**Rendered locally:** make api on 8019 and make web on 3019. KO
`38.4/34.3/27.3`, CCJ `72.1/11.0/16.9`, OTEX `26.3/61.5/12.2`, CP `72.5/27.5`.
CP has two parts, the existing no-cost reason and the revenue-based definition.
Filed (OTEX cost) and derived (CCJ other) legend chips open the expected card;
the derived card lists gross profit 970273000 CAD minus earnings 589542000 CAD.
SEC URLs were inspected but not opened, as required by the review guide.

A same-origin iframe exercised a real **375×812** viewport and its breakpoints.
CCJ's card spans x24–351 (327px); scrollWidth=clientWidth=325. All row names,
amounts, cents and chips remain present. The 31.125px other segment and 47.8125px
earnings segment hide their labels under the 3rem query; the legend and image
accessible name retain 11.0¢ and 16.9¢. Both themes were visually inspected.
Measured actual segment colour contrast: dark 4.71/8.16/7.23, light
4.95/14.17/4.67, all above 4.5. The local read-only API sweep checked **14**
currently served filers, all with positive parts and totals of exactly 100.0¢;
the four named subjects matched the literal expectations above.

**Final checks after the last review edit:** `make test` **1143 passed** (one
existing golden-coverage warning); `make lint` clean; `make web-test` **358
passed in 32 files**; `make web-types` and `make web-lint` clean;
`make py F=scripts/verify_per_dollar_guards.py` **20/20 assertion-only mutations
killed**, including all 13 original claims. Every mutant is restored in finally;
a crash is not counted as a kill. Review servers and browser session were stopped;
temporary probe files and webpack-only dev configuration were removed/restored.
No dev/production rows were changed, and no SEC, Tiingo or Bank of Canada requests
were made. Production deployment/rendering was not verified. No migration or rescore
is needed; the existing missing-per_dollar fallback supports backend/frontend deploy order.

## Review focus

- The largest-remainder helper with negative parts (floor toward negative infinity) and ties.
- Can a legend chip ever cite something different from the amount beside it? Each part's
  `figure` must come from the same `_fundamentals_figure_out` call as its waterfall bar.
- The stale-cache path (`per_dollar` missing) right after deploy.
- The container-query label hiding (`@container` / `@max-[3rem]:invisible`): jsdom can't
  evaluate it, so no test covers it.
- Not verified: real phone breakpoints, and production rendering on Vercel and Render after
  merge.

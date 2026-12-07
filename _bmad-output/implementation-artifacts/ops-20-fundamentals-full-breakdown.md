# Ops 20: "See the full breakdown": revenue to earnings, step by step, against last year

Status: done (merged #211; deployed dep-dcb3klflk1mc73c73vo0 and verified in production 2026-12-06)
Date: 2026-12-06
Issue: closes #205 (M2: Page ready, due 2027-01-08). Builds on Ops 19 (#204, PR #210): this
branch is stacked on that one and must be rebased onto `main` once #210 merges.
Scope: one new API field computed in Python, and one closed-by-default table under the
Fundamentals block. **No migration, no ingestion, no EDGAR fetch, no mapping change, no score
change.** Every figure in the table is either a stored canonical fact (cited) or a difference,
share or change computed by ThesisTrace (labelled as such).

## Why

Ops 19's bar shows where a dollar of revenue goes, but it can't show steps that go UP (SHOP
FY2024's non-operating gain), margins, or last year. Lawrence chose the table on 2026-12-05,
from `.mockups/fundamentals/final-a-with-breakdown.html`, bottom half (git-ignored).

## Decisions

Already made (Lawrence, 2026-12-05, recorded on #205):
- A native `<details>` disclosure, closed by default, titled "See the full breakdown". Columns:
  latest year, % of revenue, prior year, % of revenue, change.
- Total rows are filed and cited: revenue, gross profit, operating profit (`ebit`), profit
  before tax, earnings. Between them are grey step rows, computed and labelled as not filed.
- No income-tax concept is mapped, so the last step is "tax and other items", and the page says
  what it can include. A real tax line needs a new mapping version and is a separate story.
- Every %, difference and change is computed in Python and served.

Made while writing this story (2026-12-06). Each one comes from the coverage measured below:
- **D-20-1: steps join consecutive PRESENT totals.** For the latest year, the rows are
  the five totals in order. An absent total gets a row saying "not disclosed" with its reason,
  and the step spans from the previous present total to the next. Every one of the 10 possible
  spans has a fixed label (AC 3), so CP's revenue → operating profit becomes one "all operating
  costs" row.
- **D-20-2 (confirmed by Lawrence 2026-12-06): steps carry a SIGN, not a minus in the label.** The mockup wrote "− cost…" with a
  positive amount, but "+ interest…" with a positive one too. Steps go both ways (SHOP FY2024:
  pre-tax 2,228M above operating profit 1,075M), so each step is served as
  `next total − previous total`. It's printed with an explicit sign (−18.40B, +2.24B), and its
  % of revenue is signed the same way.
- **D-20-3: the operating-profit row is labelled by how `ebit` was obtained.** When filed
  (`OperatingIncomeLoss` / `ProfitLossFromOperatingActivities`), it reads "Operating profit".
  When derived by `ebit_pbt_plus_interest` (BCE, SU, ZTS), it IS pre-tax profit plus interest
  expense: "Earnings before interest and tax", with a `Term` saying it's rebuilt. The next step
  is then exactly minus interest expense by construction, and is labelled "Interest expense".
  Calling it "non-operating items" would claim more than the arithmetic holds.
- **D-20-4: change is shown only for a total present in both years with a prior value above
  zero.** Otherwise there's no figure and a short reason ("not reported last year", "last year
  was zero or negative"). A % change from a negative base reads backwards. Step rows have no
  change column, matching the mockup.
- **D-20-5 (confirmed by Lawrence 2026-12-06): each total row cites both years.** The label cell carries the latest-year chip and
  the prior-year chip (each opens Ops 18b's card for that year's fact). Steps carry no chip and
  say "computed" in their definition.
- **D-20-6: the latest year and its numbers equal Ops 19's.** The breakdown is built from the
  same `fundamentals_for_facts` result: the same fiscal year, and the same revenue, cost,
  gross profit (filed or `fundamentals_v1`-derived) and earnings figures as the per-dollar
  block. A test holds the two equal.

## Coverage, measured 2026-12-06 (dev DB, `concepts_v21`, latest fundamentals year and the one before)

| Filers | Gross profit | `ebit` | Profit before tax | Prior year |
|---|---|---|---|---|
| AAPL, CCJ, KO, MSFT, NVDA, OTEX, SHOP | filed | filed | filed | all present |
| BCE | derived (`revenue_minus_cost_of_sales`) | derived (`ebit_pbt_plus_interest`) | filed | all present |
| SU, ZTS | engine-derived (`fundamentals_v1`) | derived (`ebit_pbt_plus_interest`) | filed | all present |
| CPB | engine-derived (`fundamentals_v1`) | filed | filed | all present |
| CP, QSR | absent (no cost detail) | filed | filed | all present |

Profit before tax resolves for every live filer in both years. No live filer lacks `ebit`. NKE
(dev only, never added to the universe, see `nke_deferred`) is the one shape without it, so the
absent-`ebit` path is pinned by a synthetic test. Prod's CPB is a year ahead of dev (FY2026).

## Acceptance criteria

1. **API: `fundamentals.breakdown`**, built in `fundamentals/engine.py` from the facts the
   overview already fetches (widen the concept list with `ebit` and `profit_before_tax`; no
   second query, AD-1):
   - `years`: `[latest, prior]`, where latest is Ops 19's fiscal year and prior is
     `latest − 1`. `prior` is null when that year has no revenue; the table then shows one
     year and no change column.
   - `rows`: ordered. Each row has `kind` (`total` | `step` | `absent`), `key`, `label` and a
     `cells` list, one per year:
     - `total` (revenue, gross_profit, ebit, profit_before_tax, earnings): `value`,
       `figure` (provenance, as Ops 19 serializes it), `pct_of_revenue`.
     - `step`: `from`, `to`, signed `value` (next − previous), signed `pct_of_revenue`.
     - `absent`: `reason`.
   - Each `total` row also has `change` (string or null) and `change_reason` (D-20-4).
   - Every %, step value and change is computed with `Decimal`. Percentages and changes are
     strings with one decimal place, rounded with an explicit `ROUND_HALF_UP`. Revenue's own
     share is `"100.0"`.
2. **Row structure from the latest year (D-20-1).** A prior-year step value is served only when
   the prior year has both of that step's endpoint totals; otherwise the cell has no value and
   says "—". A total present only in the prior year still shows that year's value.
3. **Step labels, one per span** (plain language; `ebit_derived` means `ebit` came from
   `ebit_pbt_plus_interest`):
   - revenue → gross profit: "Cost of making what it sold"
   - gross profit → ebit: "Running the business (SG&A and other operating costs)"; if
     `ebit_derived`: "Running the business and other items before interest"
   - revenue → ebit: "All operating costs"
   - ebit → profit before tax: "Interest, investments and other non-operating items (net)";
     if `ebit_derived`: "Interest expense"
   - profit before tax → earnings: "Tax and other items"
   - Spans that skip `ebit` (gross profit → profit before tax, revenue → profit before tax):
     "Operating costs and non-operating items"
   - Spans that skip profit before tax (ebit → earnings, gross profit → earnings,
     revenue → earnings): "Costs, interest, tax and other items"
   The table is total, so every span the engine can produce has a label. A test enumerates all
   10 pairs.
4. **Total labels.** Revenue, Gross profit (a `Term`: revenue minus the cost of making what
   was sold), Operating profit or Earnings before interest and tax (D-20-3, with a `Term`),
   Profit before tax, Earnings.
5. **Disclosure UI.** Under the Ops 19 block and above the market value tile: a native
   `<details>`/`<summary>` "See the full breakdown", closed by default, keyboard-operable and
   with a visible focus ring. Inside: one intro sentence ("How revenue becomes earnings, one
   step at a time, against the year before. Each total row cites its filed fact; the grey rows
   are differences ThesisTrace computes, not filed lines."), the table, and the caption ("Tax
   and other items is earnings minus profit before tax. ThesisTrace does not yet map a filed
   income-tax line, so this can also include minority interests and discontinued operations.
   Changes are this year ÷ last year − 1. Every figure is computed in Python and served."). The
   table scrolls horizontally inside the card at narrow widths and never widens the card.
6. **Cells.** Totals print `compactAmount(value)` and `{pct}%`. Steps print a signed amount
   (sign + `compactAmount` of the magnitude: the only formatting, no arithmetic beyond the sign)
   and a signed `{pct}%`, in a fainter style and indented. Change prints `+1.9%` / `−32.3%`, or
   "—" with `change_reason` as its accessible description. An absent total prints its reason
   across the value columns.
7. **Citations (D-20-5).** Each total row's label cell carries a `CitationChip` for each year
   that has the figure, so a derived figure (BCE's gross profit and EBIT, ZTS's EBIT, CPB's
   gross profit) is marked derived, as Ops 18b's card already does.
8. **Consistency with Ops 19 (D-20-6).** For the latest year, the breakdown's revenue, cost of
   revenue step, gross profit and earnings equal the per-dollar block's figures exactly, and
   its `figure` objects for revenue and earnings are the ones Ops 19 serves.
9. **Unchanged:** Ops 19's sentence, bar, legend and caption; the `per_dollar` and `waterfall`
   API fields; the card returning nothing when `fundamentals` is null. When `breakdown` is
   missing (a stale cache), no disclosure is rendered.

## Tasks

- [x] T1 Engine (AC 1-4, 8): `breakdown_for_facts(facts, fund)` in `fundamentals/engine.py`;
  the span-label table as data next to the stage constants; widen the concepts list.
  - [x] Literal tests: KO, CP, ZTS and SHOP (Dev Notes table): every value, %, step and change.
  - [x] Synthetic tests: absent `ebit` (NKE shape, gross profit → profit before tax as one
        step); a prior year missing one total (that step shows "—"); prior value ≤ 0 (no change,
        reason); no prior year at all; a positive step (SHOP FY2024 +1,153M, `+13.0%`).
  - [x] All 10 spans have a label; `ebit_derived` flips exactly the two labels in AC 3.
  - [x] Ops 19 consistency (AC 8).
- [x] T2 API (AC 1, 9): schema models; serialize in `repository.py`, reusing Ops 19's figure
  objects; extend `test_citations_api.py`'s overview test with the seeded KO breakdown.
- [x] T3 Frontend (AC 5-7, 9): a `FundamentalsBreakdown` component in its own file, rendered
  by `FundamentalsCard` when `data.breakdown` is present. Types optional for the stale cache.
- [x] T4 Behaviour grep: `Fundamentals*.tsx` contains no figure arithmetic (`toFixed`, `Math.`,
  `/`, `* 100`, `parseFloat`, `Number(`), other than the sign handling in AC 6.
- [x] T5 Render tests (`FundamentalsBreakdown.render.test.tsx`): closed by default; opening it
  shows KO's 9 rows with literal text; CP's absent gross-profit row and "All operating costs";
  ZTS's "Earnings before interest and tax" and "Interest expense"; a change with a reason;
  chips per year on total rows only.
- [x] T6 Pre-review checks: full suites after the last edit; mutations, each confirmed caught:
  (a) step = previous − next (sign flip); (b) half-even rounding for %; (c) change computed
  when prior ≤ 0; (d) `ebit_derived` ignored in labels; (e) the step skips an absent total
  wrongly (spans the absent one as present); (f) prior-year step served when an endpoint is
  missing; (g) chips on step rows; (h) the disclosure renders open. Record them in the PR body.
- [x] T7 Live-data DoD:
  - [x] (1) engineering-findings.yaml: checked 2026-12-06. `nke_deferred` and the us-gaap
        pre-tax-tag trap are the relevant prior answers; nothing covers this table.
  - [x] (2) Per-year coverage: measured on the dev store (table above). A live `data.sec.gov`
        check is **not needed**: no mapping changes, and the stored facts are the
        already-verified mappings' output. If review disagrees, the tickers would be KO, CP,
        SHOP and ZTS.
  - [x] (3) Mapping-spec notes read: us-gaap `profit_before_tax` is continuing-operations
        scoped and single-sourced (ZTS-verified); `ebit_pbt_plus_interest`'s rationale is
        quoted in D-20-3. Both shape labels, and neither is a defect to fix.
  - [x] (4) No golden entry: presentation arithmetic, pinned by T1's literals.
  - [x] (5) Browser (`make api` + `make web`), subjects by code path: **KO** (all filed),
        **CP** (no cost detail), **SHOP** (a positive step), **ZTS** (derived EBIT plus
        engine-derived gross profit), **BCE** (canonical-derived gross profit and EBIT, and a
        `+1637.1%` earnings change from a weak FY2024: check the column stays readable). Closed and open, dark and light,
        keyboard open/close, the card at 358px.
  - [x] (6) Record `ops_20_breakdown_render` in engineering-findings.yaml and add it to
        `CURATED_SECTIONS` (Ops 19 forgot this until the suite caught it).
  - [x] (7) Triage findings: blocking only if they contradict these ACs or show a wrong figure.
- [x] T8 Rebase onto `main` after #210 merges; story Review focus, Status → review; PR body
  `Closes #205`.

## Dev Notes

**Literal expectations (dev store, millions, FY2025 / FY2024).** Shares are of that year's own
revenue, `ROUND_HALF_UP` to one decimal; KO matches the mockup.

| KO | FY2025 | % | FY2024 | % | Change |
|---|---|---|---|---|---|
| Revenue | 47,941 | 100.0 | 47,061 | 100.0 | +1.9 |
| Cost of making what it sold | −18,397 | −38.4 | −18,324 | −38.9 | |
| Gross profit | 29,544 | 61.6 | 28,737 | 61.1 | +2.8 |
| Running the business… | −15,782 | −32.9 | −18,745 | −39.8 | |
| Operating profit | 13,762 | 28.7 | 9,992 | 21.2 | +37.7 |
| Interest, investments… (net) | +2,236 | +4.7 | +3,094 | +6.6 | |
| Profit before tax | 15,998 | 33.4 | 13,086 | 27.8 | +22.3 |
| Tax and other items | −2,891 | −6.0 | −2,455 | −5.2 | |
| Earnings | 13,107 | 27.3 | 10,631 | 22.6 | +23.3 |

Other subjects' inputs (FY2025 / FY2024):
- **CP**: revenue 15,078 / 14,546; ebit 5,609 / 5,179 (filed); profit before tax 5,482 /
  4,772; earnings 4,141 / 3,718. No cost of revenue or gross profit, so: "All operating
  costs" −9,469 / −9,367; non-operating −127 / −407; tax and other −1,341 / −1,054.
- **ZTS**: revenue 9,467 / 9,256; cost 2,666 / 2,719, so gross profit (`fundamentals_v1`)
  6,801 / 6,537; EBIT (derived) 3,582 / 3,358; interest 222 / 225; profit before tax 3,360 /
  3,133; earnings 2,673 / 2,486. Interest-expense step −222 / −225, by construction.
- **SHOP**: revenue 11,556 / 8,880; gross profit 5,555 / 4,472; ebit 1,468 / 1,075; profit
  before tax 1,509 / 2,228; earnings 1,231 / 2,019. Non-operating step +41 / +1,153
  (FY2024 `+13.0%`). Profit before tax change −32.3%.
- **BCE**: revenue 24,468 / 24,409; gross profit (derived) 16,748 / 16,704; EBIT (derived)
  9,482 / 2,665; profit before tax 7,707 / 952; earnings 6,514 / 375. Changes `+255.8%`
  (EBIT), `+709.6%` (profit before tax) and `+1637.1%` (earnings) are real, from a weak FY2024,
  not a defect.

**Files:**
- `backend/fundamentals/engine.py`: add after `per_dollar`. Reuse `fundamentals_for_facts`'s
  result for the latest year's revenue/cost/gross profit/earnings (D-20-6); read `ebit` and
  `profit_before_tax` facts for both years and the prior year's four Ops 19 concepts directly.
  Gross profit for the prior year follows the same filed-else-`fundamentals_v1` rule, so factor
  that rule out of `fundamentals_for_facts` rather than duplicating it.
- `backend/api/schemas.py`, `backend/api/repository.py`: as Ops 19 did. A derived
  `ebit` fact's provenance already carries its derivation (it's a canonical fact), so
  `_fundamentals_figure_out` handles it unchanged.
- `frontend/app/components/FundamentalsBreakdown.tsx` (new), `Fundamentals.tsx` (render it),
  `ui/termDefinitions.ts` (gross profit, operating profit, rebuilt EBIT).
- Ops 18b's citation map already lists `ebit_pbt_plus_interest` and `revenue_minus_cost_of_sales`
  as rules, so the chips need nothing new. Check one derived chip in the browser anyway.

**Project rules that bite here:** the deterministic boundary; explicit half-up rounding
(project-context 2026-08-13); a predicate and its display read the same quantity (the change
cell and its null reason both come from the server); a caveat annotates but never alters
(BCE's large change is shown as computed); never a zero or invented value for an absent total
(AD-16).

## Out of scope / deferred

- An income-tax concept, so "tax and other items" can be split: needs a new mapping version.
  Backlog (also sketched at engineering-findings line ~1060).
- NKE's missing `ebit` and its pre-tax tag switch: `nke_deferred`, not a live filer.
- Removing the API's `waterfall` field: **backlog.** T3 found a consumer: `PerDollarView`
  reads an absent cost stage's reason from it (CP's "Not disclosed" line).
- More than two years, or a choice of years: not in the chosen design.
- `Term` centring its wrapped label (from Ops 19): backlog.
- At 358px the label column (with two chips per total) takes most of the width and the
  figures sit behind the horizontal scroll. Within AC 5; a sticky label column is a
  candidate follow-up.

## Implementation notes (2026-12-06)

- **Steps carry no `Term`** (refines D-20-5's "say 'computed' in their definition"). A Term's
  link styling made the grey rows louder than the filed totals in the browser; the chosen
  mockup has plain faint step labels. The intro sentence says the grey rows are computed,
  and the rebuilt-EBIT Term says the interest row is that same figure taken back out.
- **The summary carries a ▸/▾ marker** in CSS, as the mockup does; Tailwind's reset had
  dropped the native one, so the closed disclosure did not read as openable.
- **Rounding is exact half-up via `divmod`** (`_percent_one_decimal`), not
  divide-then-`quantize(ROUND_HALF_UP)`: a recurring quotient rounded to the context
  precision first can move onto or off a tie. Same technique as D-19-1.
- Gross profit's filed-else-derived rule is factored into `_cost_and_gross_profit`, shared
  by Ops 19's year and the breakdown's prior year.

## Codex review (2026-12-06)

Reviewed the acceptance criteria and diff independently, then checked the implementation
claims, actual overview responses and rendered KO, CP, SHOP, ZTS and BCE pages. The original
branch had five blocking findings and three should-fix findings; all were reproduced and
fixed, with regression assertions. Status remains **review**, pending merge.

| Finding | Evidence and fix |
|---|---|
| F1 blocking: Decimal context rounded signed percentages and differences | Four literal precision tests failed before `026752f`; sign application and subtraction now preserve the exact Decimal result before the one permitted rounding. |
| F2 blocking: canonical derivation lost in API provenance | Seeded HTTP test returned `derivation: null` for rebuilt gross profit and EBIT in both years. `d0d2f17` preserves the stored rule; render tests also cover a missing or restated citation map. The old comment treating every canonical fact as filed was wrong. |
| F3 blocking: reported prior year dropped when revenue was nonpositive | Two engine cases and one HTTP case lost FY2024 entirely. `18b10ea` keeps the filed amounts and citations, with a reasoned dash for undefined revenue shares. The zero-revenue render test pins this. |
| F4 should-fix: normal caller not exercised | Deleting only the per-dollar branch's breakdown passed all original 366 frontend tests. `cdff0b7` adds the real combined caller regression. |
| F5 blocking: absent latest total had no change reason | A prior-only EBIT returned `change_reason: null`. `34ee720` explains that it was not reported this year, while preserving the row-wide reason when neither year reports it. |
| F6 blocking: fallback disclosure after market value | The no-per-dollar path violated AC 5's order. `c7ff845` moves the disclosure before market value; its order assertion fails without the fix. |
| F7 should-fix: rare span labels only checked as declarations | Changing the EBIT-to-earnings label passed all 17 original backend breakdown tests. `8370d34` executes each of ten spans and the two derived variants against literal labels. |
| F8 should-fix: caption reversed the signed tax step | The KO render showed a negative tax step beside a description of the opposite subtraction. `54fe474` corrects the caption and AC 5 wording to earnings minus profit before tax, consistent with Lawrence's settled D-20-2. The arithmetic was correct. |

All nine criteria are met after these fixes. No migrations, mapping, scoring, pipeline or
stored data changed. The existing ten-query overview check stays in the full suite.

Verification after the last edit: `make test` **1182 passed**; `make lint` clean;
`make web-test` **372 passed (35 files)**; `make web-types` and `make web-lint` clean;
`make py F=scripts/verify_breakdown_guards.py` **23/23 assertion-only kills**. The audit
covers all original T6 checks and the review regressions, restores each source in `finally`,
and invalidates bytecode between Python mutations so equally sized edits cannot test a
previous mutant. Exceptions/setup failures do not count as kills.

Browser evidence: KO's nine rows match the literals; CP retains the absent-gross-profit
reason and one operating-cost step; SHOP's FY2024 positive step is +1.15B / +13.0%; ZTS
shows derived gross profit and EBIT; BCE's FY2024 EBIT card shows 2,665M = 952M + 1,713M.
Closed/open disclosure and dark/light themes checked. A same-origin 375px viewport showed
the 613px table scrolling inside its 285px container (x=45..330), with all nine rows and
the +1637.1% final change reachable. No SEC link was opened. Native summary semantics and
focus styling are tested; physical keyboard activation was not independently verified.

Deliberately unchanged: latest-year topology and the latest-year EBIT basis determine
both years' step labels, as already documented below; tax mapping, a sticky label column,
and pre-existing whole-page phone overflow remain outside this story. No dev/production
rows were written and no EDGAR, Tiingo or Bank of Canada request was made. Production and
external filing destinations remain unverified. Nothing was merged.

## Review focus

- D-20-1's spans when a total is absent in only ONE of the two years
  (`test_a_total_present_only_last_year_still_shows_last_years_value`, and the
  missing-endpoint test): the row kind comes from the latest year, cells per year.
- `ebit_derived` is read from the LATEST year's `ebit` fact only. If a filer's EBIT were
  filed one year and rebuilt the other, the prior-year step keeps the latest year's label.
  No live filer does this (BCE, SU, ZTS are rebuilt in both years, checked on the dev store).
- `_breakdown_out` anchors a derived prior-year figure on THAT year's revenue fact (the API
  test pins FY2024's derived gross profit to the FY2024 accession).
- Not verified: real phone breakpoints (window resize had no effect; the card was pinned to
  358px in place), and production after deploy.

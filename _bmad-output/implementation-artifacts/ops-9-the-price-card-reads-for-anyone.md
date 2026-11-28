# Ops 9: The price card reads for anyone

Status: ready-for-dev
Date: 2026-11-27
Scope: a formula spec (`reverse_dcf_v2`), a migration, and figures shown to users, so the
live-data definition of done applies.
Design: mockup D, `.mockups/reverse-dcf/d-combined.html` (git-ignored, local only).
Lawrence approved it on 2026-11-27. Alternatives A, B and C are beside it.
**Depends on PR #168 (Ops 8).** It edits `ReverseDcf.tsx`, `Term.tsx`,
`termDefinitions.ts` and adds the finding this story closes. Start implementing only
after #168 merges, then rebase this branch onto `origin/main`.

## Why

The reverse DCF card ("What the price implies") is correct, but only an analyst can read
it. It gives a growth rate, a band and a marker on a percent axis. A non-financial
reviewer can't answer the three questions it exists for: what is being asked, what the
answer is, and how sure it is. Mockup D answers them in one sentence and three bars. The
analyst detail moves into a closed accordion at the foot of the card.

Two things the card needs aren't stored today, and AD-1 forbids computing them on read:

1. **5-year multiples.** "×3.4 over 5 years" is easier to read than "27.6% a year". The
   multiples are (1+g)^5 for the implied rate, both ends of the range and the long-run
   CAGR.
2. **The last 5 years.** The comparison window changes the answer. AAPL grew 5.5% a
   year (×1.31) over FY2021 → FY2026 but 15.2% a year (×2.0) since FY2009. The card
   shows both rows. The sentence uses the long-run figure.

A spec change is needed anyway: v1's `attribution`, `description` and
`solve_target.rationale` say "today's price", but the price is the close on the
fiscal-year-end date. Those strings are stored on every run, so v1 can't be edited in
place (finding `reverse_dcf_attribution_says_todays_price`, added in PR #168).

**One story, not split into backend and frontend.** New stored fields with no reader are
the "declared but unused" pattern (conformance rule, instance 6). The split trigger
doesn't fire: this story adds ONE new spec version. Lawrence was told this and didn't
object.

## Acceptance criteria

### Spec and write path

1. `backend/formulas/specs/reverse_dcf_v2.yaml` is created, and v1 is NOT edited. Every
   v1 assumption (horizon, terminal method, discount rate, solve target, sensitivity
   axes, solver) carries over unchanged, so v2 solves AAPL FY2026 to the same implied
   growth as v1 (27.6414%, within the 1e-7 tolerance).
2. v2's `description`, `attribution` and `solve_target.rationale` name the
   **fiscal-year-end price** and never say "today's price". `test_reverse_dcf.py` asserts
   the phrase "today's price" is absent from every user-facing string in the loaded spec.
3. v2 declares a `comparison` section as data, not as a comment:
   - `multiple_years: 5`. The multiple is (1+g)^5.
   - `recent_window_years: 5`. The recent window runs from FY-5 to FY.
   - a published `rationale` explaining both windows: the long-run figure is the
     sentence's comparison, and the recent figure is shown beside it because the window
     changes the answer.
4. `reverse_dcf_runs` gains columns through one Alembic migration:
   `implied_multiple`, `range_low_multiple`, `range_high_multiple`,
   `historical_multiple`, `recent_revenue_cagr`, `recent_multiple`,
   `recent_from_fiscal_year` and `recent_to_fiscal_year`. Rate and multiple columns use
   `NUMERIC(18,10)`, the existing rate scale. A multiple is nullable exactly when its
   rate is null.
5. `materialize_reverse_dcf` computes and stores all of these on the WRITE path (AD-1).
   `load_reverse_dcf` returns them. The API (`api/schemas.py`, `api/repository.py`) only
   reads them back and does no arithmetic. A test asserts the read path makes no
   `**`/`pow` call on these figures, so it fails if a multiple is computed on read.
6. The recent window ends at the DCF's own fiscal year, like the long-run window does
   (`overview.py` already limits history to `year <= fiscal_year`). It starts at FY-5.
   When FY-5 isn't filed, it starts at the earliest filed year, and the stored
   `recent_from_fiscal_year` says so. With fewer than three filed years it is
   `insufficient_data`, the same rule as `historical_revenue_cagr`.
7. `SPEC_PATH` points at v2. `load_reverse_dcf` filters to the current spec version, so
   v1 rows stop appearing (correct CQRS behaviour, see project-context 2026-08-13). The
   `derivation` labels in `repository.py` (`reverse_dcf_v1.free_cash_flow`, …) follow
   the spec version instead of hard-coding v1.

### The card (mockup D)

8. **The sentence.** It follows A's wording word for word, filled from stored figures:
   "For Apple's $4.96T market value to make sense, its revenue would need to grow about
   27.6% a year for the next 5 years. Since FY2009 it has grown 15.2% a year on
   average." The company name, market value, horizon and from-year all come from data.
   The market value is shown in the filer's own reporting currency, so CP shows CAD,
   labelled.
9. **Three ×-bars** on a shared ×0 → ×6 scale (or a larger scale if a value would clip),
   with a tick at ×1 labelled "no growth":
   - "Last 5 years": actual, FY-5 → FY.
   - "Long-run pace": the average since the first filed year, per 5 years.
   - "What the price needs": next 5 years, not a forecast. Drawn outlined, with a range
     whisker from the low to the high multiple.

   Each value is shown in BOTH units (`×3.4` and `27.6%/yr`). The bar group has
   `role="img"` and an `aria-label` that states every value.
10. **A range line** under the bars gives the low-high range in both units. It ends with
    "ThesisTrace shows what the price assumes; it doesn't say whether the market is
    right."
11. **The analyst accordion** sits at the foot of the card in a native `<details>`
    element:
    - It is CLOSED by default and its state isn't saved.
    - A `#sensitivity` URL hash opens it.
    - The closed summary shows a teaser computed from the stored cells: the number of
      settings, and how many of them need no more than the long-run pace.
    - On opening, it scrolls into view if its top is below 60% of the viewport. The
      scroll is instant under `prefers-reduced-motion`.
    - The axis captions read "Discount rate ↓" and "Growth forever after year 5 →".
    - The default cell is outlined. Cells at or below the long-run pace have a green
      underline, explained in the legend.
    - The inputs list moves here: price and date, market value, EV, free cash flow,
      horizon and spec.
    - The whole grid fits a 360px-wide screen without horizontal page scroll. A scroll
      box inside the grid is acceptable at 360px.

### Edge cases

12. **The price implies shrinking** (negative implied growth). The sentence says "would
    need to shrink by about X% a year", and the bar ends left of the ×1 tick. A unit
    test covers this with a synthetic negative run.
13. **Insufficient data (SU).** Only the two track-record rows appear, with the stored
    reason. There is no "what the price needs" bar, no range line and no accordion
    unless some grid cells resolved (keep today's rule for a partial grid).
14. **Fewer than 5 filed years.** The "Last 5 years" row is relabelled with the real span
    (e.g. "Last 3 years, FY2023 → FY2026"), and its multiple is not called a 5-year
    figure.
15. **CAD filers (CP).** The currency is labelled. Multiples and rates are unitless and
    unaffected.
16. **BCE's FY2023 card.** Both windows end at FY2023 (the recorded comparability
    decision, `ifrs-full_v4.yaml:217`), and the sentence names FY2023's price date, not
    a 2025 one.

### Closing

17. `engineering-findings.yaml#reverse_dcf_attribution_says_todays_price` is CLOSED, with
    evidence (the spec file and the test from AC 2). It stays in `CURATED_SECTIONS`.

## Tasks

- [ ] Rebase onto `origin/main` once #168 has merged. Confirm `ReverseDcf.tsx` has #168's
      price line and `Term` fix before editing it.
- [ ] **Spec.** Create `reverse_dcf_v2.yaml` from v1: wording fixes plus the `comparison`
      section. Point `SPEC_PATH` (`valuation/reverse_dcf.py:39`) at v2. Have the loader
      require `comparison` (AC 1-3, 7).
- [ ] `test_reverse_dcf.py`: no "today's price" in user-facing strings, and `comparison`
      is present and loaded (AC 2-3).
- [ ] **Computation.** In `valuation/overview.py`, add a `recent_revenue_cagr(history,
      fiscal_year, window)` beside `historical_revenue_cagr`, plus a multiple helper that
      uses fixed `Decimal` context and `ROUND_HALF_UP` at storage. Add unit tests for:
      a full 5-year window, a short window (3 years), fewer than 3 years, a non-positive
      revenue, and a negative implied rate (AC 6, 12, 14).
- [ ] **Migration** for the 8 columns. Update `ReverseDcfRun` in `app/models.py`, then run
      `alembic upgrade head` locally (AC 4).
- [ ] **Store.** Write the new fields in `materialize_reverse_dcf` and return them from
      `load_reverse_dcf`. This widens `ReverseDcfBundle`; update its callers.
      `test_reverse_dcf_store.py`: assert the round-trip quantization, the upsert
      refreshing every new column, and that a v1 row isn't loaded (AC 5, 7).
- [ ] **API.** Add the fields to `api/schemas.py` and `api/repository.py`, make the
      `derivation` labels version-driven, and add the no-arithmetic-on-read test
      (AC 5, 7). Update `test_reverse_dcf_api.py`'s `formula_version` assertion to v2.
- [ ] **Golden.** Confirm whether the trimmed fixtures carry 6+ consecutive revenue years
      for any filer BEFORE writing entries (DoD 6). Add `recent_revenue_cagr` entries only
      where they can be exercised, and update the `phase1_golden.yaml` and
      `test_golden_dataset.py` comments that cite v1.
- [ ] **Methodology page.** Confirm it renders v2 and the new `comparison.rationale`
      (render it).
- [ ] **Card.** Rebuild `ReverseDcf.tsx` to mockup D: sentence, three bars, range line and
      the `<details>` accordion with the teaser, hash-open, scroll-on-open, captions,
      underline and inputs list. Update the copy in `termDefinitions.ts` (AC 8-11).
- [ ] `ReverseDcf.test.ts`: sentence assembly (growing, shrinking, CAD), teaser count, bar
      geometry including the clip/scale rule, the short-window label, and the
      insufficient-data layout (AC 8-16).
- [ ] Run `make test` (backend), frontend `npm test`, `tsc` and `eslint`. All must be clean.
- [ ] **Live-data DoD**
  - [ ] (1) Check `engineering-findings.yaml` for existing revenue-coverage answers for
        AAPL, SU, CP and BCE before fetching anything.
  - [ ] (2) Verify revenue per-year coverage for the recent window against live
        `data.sec.gov` company-facts, re-bucketed on `end`: AAPL (CIK 0000320193), CP
        (0000016875), SU (0000311337), BCE (0000718940). Ask once, naming all four,
        before fetching.
  - [ ] (3) Read the mapping spec `note` for any revenue gap before treating it as a
        defect.
  - [ ] (4) Confirm the golden fixture can exercise `recent_revenue_cagr` (see the
        Golden task).
  - [ ] (5) Run the pipeline's reverse-DCF stage on the dev store, then render the
        company page in a browser at desktop and 360px, light and dark:
    - AAPL: the full path, and the accordion via `#sensitivity`.
    - SU: insufficient data.
    - CP: CAD.
    - BCE: the FY2023 card.
    - Plus any filer whose implied growth is negative, if one exists. Otherwise the unit
      test from AC 12 stands in, and that is stated.
  - [ ] (6) Record the verification in `engineering-findings.yaml`, and close
        `reverse_dcf_attribution_says_todays_price` (AC 17).
  - [ ] (7) Triage anything found as blocking or deferred.
- [ ] Update the status to `review`, open the PR, and hand over the Codex review prompt.
      Don't merge.

## Dev Notes

- **The card is blank until the pipeline runs.** After deploy, the new spec version hides
  every v1 row, so the card is empty until the reverse-DCF stage materializes v2. Render
  auto-deploy is OFF: production needs a Manual Deploy of the backend, `alembic upgrade`,
  then a pipeline run (or waiting for the 06:00 cron). Put this order in the PR body.
- The 35-cell grid itself doesn't change. Only the comparison figures and the wording are
  new, so `reverse_dcf_cells` needs no migration.
- AAPL figures to check against (dev store, FY2026): implied 27.6414%, range
  8.3877%–40.8685%, long-run 15.2466% since FY2009, last 5 years 5.5% (×1.31). On the
  mockup scale (×0 → ×6) these give the bar widths 21.8% / 33.9% / 56.5%.
- Rounding: Postgres rounds half-up, while Python's `Decimal` rounds half-even by
  default. Quantize with `ROUND_HALF_UP` before comparing stored values with in-memory
  ones (project-context 2026-08-13).

## Out of scope / deferred

- An EXPANDED `Term` still widens its label in a flex row. This is existing open-state
  behaviour, noted in Ops 8, and gets its own story if it matters.
- Cameco's free cash flow excludes interest paid (a caveat recorded in Story 6.2). It is
  unchanged here, and the caveat still renders.
- A "how stale is each filer's reverse DCF" check (the ZTS learning, 2026-09-02) is not
  part of this story.
- No change to the assumptions or grid axes. Any such change would be a v3 and its own
  story.

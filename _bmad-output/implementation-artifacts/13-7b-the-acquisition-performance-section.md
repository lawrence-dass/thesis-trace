---
baseline_commit: 6b260ac
---

# Story 13.7b: The acquisition-performance section

Status: review

GitHub: #188 (milestone M2: Page ready, due 2027-01-08). Estimate 2-3 days.

## Story

As Lawrence (investor),
I want a report section showing, per acquired brand, what the company says it is still worth and
whether it has been written down,
so that the CPB packet's blocking question (is the Rao's acquisition performing?) is answerable
from the page.

## Scope boundary (read first)

**One outcome: the company page gains an "Acquired Brands" section that shows the brand figures
Epic 13 already stores, cited, for every company, including an honest reason where there are none.**
That means one API field, one small per-filer declaration of why a filer has no brand figures, one
component, its Term definitions, and a nav entry.

**No new figure.** Nothing is computed that is not already in `brand_figures` (concepts_v21,
`brand_carrying_value_v1`, `brand_impairment_v2`, `brand_ten_percent_disclosure_v1`). No migration,
no mapping version, no formula spec, no rescore, no EDGAR fetch.

**Decisions (Lawrence, 2026-12-04, from the mockups):**

- **D-aa, layout: mockup C, "plain words first".** A sentence answers the question, then one bar per
  brand for its latest filed year with that year's write-down shown as a dashed stub, then the full
  year table in a closed "For analysts" accordion, then the filer's own 10%-or-less statement. Mockups:
  `.mockups/acquisitions/` (git-ignored; served with `python3 -m http.server 8765 --directory .mockups`).
  If the date is at risk, the accordion's table alone is the fallback (release plan rule 3), and it is
  already part of C.
- **D-ab, absence reasons: declared per filer**, as data, in a new
  `backend/brands/specs/brand_coverage_v1.yaml` (the `segment_kinds_v1.yaml` pattern, decision D-n:
  it changes no figure, so it gets its own versioned file, not a mapping version). Never inferred from
  missing rows: KO and NKE own brands and have simply not been reviewed.
- **D-ac, placement: a new nav section "Acquired Brands"** (`id="acquired-brands"`), between Past
  Performance and Financial Health.

## Acceptance Criteria

1. **Side by side, never blended (D12).** Brands of one filer are shown as separate rows. No sum,
   score, grade, rank label or blended shape is computed across brands. The filer's OWN filed total
   (`kind: aggregate` beside named brands, CPB's "All trademarks") and residual ("Other trade names")
   appear only in the analyst table, labelled as the filer's, never as a bar.
2. **Within-filer only, from stored data.** Bars share one scale within a filer and are never drawn
   against another filer. The segment-kind sentence comes from `segments/kinds.py`
   (`segment_kinds_v1`): `brand` → "reports each of these brands as its own business segment";
   `product_category` / `geography` → "its segments are product categories / geographies, not
   brands". No label is parsed to decide either.
3. **The sentence is computed, never asserted.** Built by a pure frontend function from the API
   payload, with these rules and no others:
   - brand-level impairment: name every brand with a write-down in the latest fiscal year, with
     amounts, or state that none was filed that year;
   - name the largest brand by latest carrying value; "unchanged since it was acquired in FY{y}" only
     when every owned year's stored value equals the latest one (owned = from the first year that is
     not `pre_acquisition_comparative`), otherwise "acquired in FY{y}"; "with no write-down filed"
     only when that brand has no impairment in the latest year;
   - `filer_only` impairment: list the brands with values, then state that write-downs are reported
     only for the company as a whole, so the page cannot say whether any one brand was written down;
   - aggregate-only filer (ZTS): one combined figure, latest and first year, and that it is not broken
     out by brand.
   The company is named by `display_name`, and no template appends "'s" to it ("The Campbell's
   Company's" is the defect the mockup hit).
4. **Every value is cited, or not shown as fact (AD-19, NFR-4).** Each brand-year figure is a
   `MemberFigureOut` from `member_figure_out` (13.7a). A figure whose citation is unresolvable renders
   as not shown with its reason, never as a number. Each shown value links to its filing
   (`edgarFilingUrl`), and the analyst table exposes the citation: accession, XBRL concept, member,
   period end.
5. **Write-down status is encoded by more than colour (AD-16 accessibility floor).** Each brand carries
   an icon AND words: "▼ Written down $X in FY{y}", "● No write-down filed", or "◌ Write-downs not
   reported per brand". The dashed stub has a text equivalent in the bar's accessible name.
6. **The 10%-or-less disclosure is the filer's own statement.** Shown as a callout titled as the
   filer's statement, with the latest value and the first year's, the sentence "The 10% line is
   {filer}'s, not ThesisTrace's. The filing does not say which brands these are." It is never placed
   beside, or attributed to, any single brand (13.4e: it cannot be broken down by brand).
7. **Pre-acquisition and odd rows are honest.** A `pre_acquisition_comparative` year shows "not yet
   owned", never $0. A `nonrecurring_fair_value` value is marked as fair value after a write-down, not
   a year-end carrying value. A brand with an impairment but no carrying value (CPB's Late July) shows
   "carrying value not filed separately". A brand whose last carrying value is before the latest year
   says "last filed FY{y}".
8. **Jargon goes through `Term`.** "carrying value", "written down" (impairment) and "trade names" use
   the existing `Term` component, with definitions added to `termDefinitions.ts` (v4). The sentence
   "A change in carrying value is not a write-down unless {filer} reports one." appears under the bars.
9. **No section is ever blank.** A filer with no brand figures renders an explicit `insufficient_data`
   card naming its declared reason:
   - `no_brand_intangibles` (OTEX, SHOP, CP): files no brand or trade-name intangibles; for OTEX, name
     what it does carry (technology and customer intangibles);
   - `out_of_scope_ifrs` (BCE, SU, CCJ): IFRS / 40-F filer, brand figures are read only from US-GAAP
     10-Ks;
   - `not_reviewed` (the default for every undeclared filer, AAPL, MSFT, NVDA, KO and NKE included):
     "Nobody has reviewed {filer}'s filings for brand-level figures yet. This does not mean it holds no
     brands."
   A declared filer that later gains brand rows shows the rows (data wins over the declaration), and a
   test covers it.
10. **Amounts are formatted by `compactAmount`.** No `toFixed` on a money figure. Popeyes' 1,355M
    renders "1.36B" (the PR #74 tie trap); a test pins that literal.
11. **Phones.** At 360px and 390px nothing overflows; the analyst table pins the brand column, opens
    scrolled to the newest year, and says so ("Opens at the newest year. Scroll sideways for earlier
    years."). Both themes.

## Tasks / Subtasks

- [x] **1. Coverage declaration** (AC 9): `backend/brands/specs/brand_coverage_v1.yaml` (frozen once
      stamped, like `segment_kinds_v1.yaml`) with OTEX, SHOP, CP → `no_brand_intangibles`, BCE, SU,
      CCJ → `out_of_scope_ifrs`, an `undeclared: not_reviewed` default, and a `note` per entry citing
      `acquisition_epic_scoped_to_us_gaap_filers`. Loader `backend/brands/coverage.py` with a test that
      every declared CIK is in the universe and that CPB, QSR and ZTS are NOT declared absent.
- [x] **2. API** (AC 1, 4, 7, 9): `CompanyOverviewOut.acquired_brands: AcquiredBrandsOut` (always
      present). Shape: `status` (`ok` | `insufficient_data`), `reason_code`, `reason_note`,
      `segment_kind`, `impairment_level`, `latest_fiscal_year`, `brands[]` (label, kind, years[] of
      {fiscal_year, period_end, carrying: MemberFigureOut | None, impairment: MemberFigureOut | None,
      basis, caveats}), `filer_total` and `residual` (same row shape or None), `disclosure` (rows or
      None). Read rows at the CURRENT `MAPPING_VERSION` and the three current formula versions only
      (13.6c F2). Built in a new `backend/api/acquired_brands.py`, called from `get_company_overview`.
- [x] **3. API tests** (AC 1, 4, 7, 9): seeded rows with literal expectations: an uncited value comes
      back `value=None` with `provenance_unresolvable`; a pre-acquisition year carries its caveat; an
      old formula version's row is ignored; an undeclared filer with no rows is `not_reviewed`; a
      declared-absent filer WITH rows returns the rows; the overview's other keys are unchanged.
- [x] **4. Sentence** (AC 3): pure function `acquiredBrandsSentence(payload, displayName)` in
      `frontend/app/components/acquiredBrands.ts`. Unit tests with literal strings for CPB, QSR and
      ZTS shapes, plus: a largest brand whose value moved after acquisition does NOT say "unchanged";
      a latest year with no write-down says "filed no brand write-down in FY{y}"; a display name
      ending in "'s" never yields "'s's".
- [x] **5. Component** (AC 1, 2, 5, 6, 7, 8, 10, 11): `AcquiredBrands.tsx` per mockup C. Bars on one
      within-filer scale; status icon + words; stub with text equivalent; callout; accordion with the
      year table (sticky brand column, opens at newest year, scroll cue); absence card. Amounts via
      `compactAmount`. Render test per state: brand-level, filer-only, aggregate-only, each absence
      reason.
- [x] **6. Terms** (AC 8): `carrying-value`, `impairment`, `trade-name` in `termDefinitions.ts`, bump
      `TERM_DEFINITIONS_VERSION` to v4, comment saying why.
- [x] **7. Page** (AC 9, D-ac): section `acquired-brands` in `SECTIONS` and `page.tsx`, with a
      `FreshnessNote` for the latest fiscal year (none on an absence card).
- [x] **8. Live-data DoD** (a figure is rendered to a user):
  - [x] 8.1 `engineering-findings.yaml`: re-read `acquisition_epic_scoped_to_us_gaap_filers` and the
        13.7a dev sweep before coding. No new EDGAR fetch is needed or planned.
  - [x] 8.2 Per-year coverage: **not applicable, no new concept.** Every value shown is already
        verified against filings by 13.6b's golden entries; record that, with the entry names.
  - [x] 8.3 Before treating any row as a defect, grep the mapping spec `note` (e.g. Allied Brands'
        and Pop Secret's FY2024 `nonrecurring_fair_value` basis is a filed fact, not a gap).
  - [x] 8.4 Golden fixture: **not applicable**, no golden entries are added.
  - [x] 8.5 Render on `make api` + `make web`, chosen by code path: CPB (brand-level impairment,
        pre-acquisition Rao's, fair-value rows, Late July, disclosure, filer total and residual), QSR
        (brands as segments, `filer_only`, Firehouse pre-acquisition), ZTS (aggregate only), OTEX
        (`no_brand_intangibles`), KO (`not_reviewed`), BCE (`out_of_scope_ifrs`). Both themes,
        keyboard (Term, accordion), 360px and 390px.
  - [x] 8.6 Record the render in `engineering-findings.yaml` (`story_13_7b_render`).
  - [x] 8.7 Triage anything found: blocking only if it contradicts these ACs or shows a wrong figure;
        else `engineering-findings.yaml` and 13.8a.
- [x] **9. Records:** sprint-status 13.7a `done # merged #200, 2026-12-04`, 13.7b `review`, glance
      counts; "Review focus" below.
- [x] **10. Pre-review checks** after the last edit: `make test`, `make lint`, frontend tests and `tsc`.
      Mutations, each must fail a test: drop the "unchanged" equality check; replace `compactAmount`
      with `toFixed(2)`; remove the status icon/words (keep colour); infer absence from missing rows;
      emit an uncited value as a number; draw the disclosure beside Rao's. Results go in the PR body.

## Dev Notes

- **Dev data, read 2026-12-04 (concepts_v21, current versions):** CPB 10 named brands + aggregate +
  residual + disclosure (FY2022-25: 434M, 434M, 1,293M, 2,587M); brand-level impairments: Snyder's
  150M FY25, Allied Brands 53M FY24 and 15M FY25, Pop Secret 76M FY24, Late July 11M FY25; Rao's
  `pre` FY23, 1,470M FY24-25. QSR 4 named brands, FY2018-25, impairment `filer_only`, Firehouse `pre`
  FY20. ZTS one `aggregate` "Brands", FY2018-25, `filer_only`. No brand rows for any other issuer.
  The mockup's `data.js` holds these values.
- **Reason codes already stored:** `no_impairment_disclosed_for_brand` (level `brand`),
  `impairment_reported_only_at_filer_level` (`filer_only`), caveats `pre_acquisition_comparative`,
  `filer_defined_threshold`. Labels from the mapping spec (`us-gaap_v20.yaml`, e.g. "Rao's",
  "Popeyes Louisiana Kitchen"); never derived from a key.
- **Query cost:** `member_figure_out` is one query per row (13.7a). CPB has ~60 cited rows. Measure the
  overview's response time for CPB; if this section adds more than ~300ms, batch the citation lookups
  in this story, keeping 13.7a's checks.
- **Files:** NEW `backend/brands/coverage.py`, `backend/brands/coverage/brand_coverage_v1.yaml`,
  `backend/api/acquired_brands.py`, its tests, `frontend/app/components/AcquiredBrands.tsx`,
  `acquiredBrands.ts` and tests. UPDATE `backend/api/schemas.py`, `backend/api/repository.py`
  (one call), `frontend/app/company/[ticker]/page.tsx` (it also holds the overview payload's TS type:
  add `acquired_brands` there; no separate types file exists), `termDefinitions.ts`,
  `sprint-status.yaml`, `engineering-findings.yaml`.
- **Preserve:** every other overview key and its frontend consumer; `MemberFigureOut`'s validator and
  13.7a's builders unchanged (only batched if the measurement says so).

### Out of scope / deferred

- QSR per-brand revenue or operating income (would show "performance" beyond carrying value): not
  mapped, a new mapping version; not on the frozen list.
- Breaking CPB's 10% disclosure down by brand: impossible, the filing does not say (13.4e).
- IFRS filers: out of scope by decision (2026-09-08).
- Reviewing KO, NKE and the other undeclared filers for brands: a new survey, not on the frozen list.
- The full browser sweep across all six US-GAAP filers and an IFRS filer: 13.8a.
- Any `data_quality_issues` row from this epic: 13.8b.

## Codex review (2026-12-04)

Reviewed head `6e50910` against `6b260ac`, following `docs/CODE_REVIEW.md`.
The original code had four blocking correctness issues and four should-fix gaps.
Each confirmed issue was reproduced before its fix; no settled decision changed.

### Review Findings

- [x] **F1, blocking — unknown impairment became a filed absence.**
  `acquiredBrandsCard.ts:102`: set Snyder's latest impairment to
  `{value: null, reason: "provenance_unresolvable"}`. `make web-test` exited 2:
  `never turns an unresolved or missing impairment into a filed absence` failed,
  receiving "filed no brand write-down ... with no write-down filed". Only the
  explicit stored no-disclosure reason now permits that claim; other reasons or
  missing rows remain explained absences in the sentence, status and table.
  Fixed **872ac7e**.
- [x] **F2, blocking — prose and disclosure amounts lost their filing links.**
  `AcquiredBrands.tsx:57`: removing anchors from rendered CPB left visible money.
  `make web-test` exited 2 at `links every displayed amount, including the
  summary, statuses and disclosure`. The "every shown amount links" comment
  expressed the right contract; the code and its one-link existence assertion
  were wrong. Sentence/status parts now retain their individual source objects;
  every visible amount, including both disclosure years, uses `CitedAmount`.
  Distinct disclosure accessions have literal expectations. Fixed **4bbfea6**.
- [x] **F3, blocking — bars concealed special measurement/missing-value states.**
  `AcquiredBrands.tsx:132`: existing Allied Brands FY2024 showed $43M as ordinary
  carrying value. `make web-test` exited 2 at `labels fair value and missing
  separate carrying value in the visible bars`. The blanket carrying-value
  caption was wrong; stored basis metadata was right. Visible/accessible bars
  and the largest-brand clause now label fair value; Late July's "carrying value
  not filed separately" is visible as well as accessible. Fixed **99ff0b6**.
- [x] **F4, blocking — withheld acquisition-year value moved the acquisition.**
  `acquiredBrandsCard.ts:90`: Rao's pre-FY2023, withheld FY2024, cited FY2025
  incorrectly yielded "acquired in FY2025". `make web-test` exited 2 at
  `dates acquisition from ownership even when that year's amount is withheld`.
  Ownership now uses the first non-pre-acquisition row independently of whether
  its amount can be cited. Fixed **730580e**.
- [x] **F5, should-fix — a zero-width write-down stub passed every test.**
  `acquiredBrandsCard.test.ts:214`: setting `lostPct: 0` left **301 tests passing**,
  exit 0. Literal carrying/stub percentages and the rendered style are now
  asserted, including a write-down that determines the scale. Fixed **7426283**.
- [x] **F6, should-fix — deleting total/residual rows passed every test.**
  `acquiredBrandsCard.test.ts:281`: deleting `extra.map(...)` left **301 tests
  passing**, exit 0. A realistic render fixture now requires both analyst rows,
  asserts row count, and keeps their amounts out of the bars. Fixed **20feecc**.
- [x] **F7, should-fix — static rendering never exercised scroll effects.**
  `ui/ScrollToNewest.test.tsx:12`: replacing the effect's scroll assignment with
  zero left **301 tests passing**, exit 0. A mounted test now verifies initial
  positioning and reopening; removing the toggle listener also fails it.
  Fixed **8e0a81d**.
- [x] **F8, should-fix — all-withheld values produced broken/empty summaries.**
  `acquiredBrandsCard.ts:193`: withholding all QSR carrying values produced
  "carries  (FY2025)"; the equivalent aggregate summary was empty.
  `make web-test` exited 2 at `keeps an honest answer when every carrying value
  is withheld`. Both now explain that no cited value is shown. Fixed **76e1111**.

The three surviving mutations above were installed and run by
`make py F=scripts/verify_acquired_brands_guards.py` before adding regressions:
**0/3 killed**, exit 2. Each then failed its named assertion after the test fix.
The durable audit contains **17 cases**, including all six story-required
breakages, separate icon/words checks, the new correctness cases, and table
reopening. A crash is not credited: a named assertion must fail. In particular,
uncited-output corruption must produce a valid absence payload; the test turns
a validation exception into an explicit assertion verdict. Every mutation is
restored in `finally`; exact final counts are in the review report.

### Browser evidence and boundaries

- Independently rendered CPB, QSR, ZTS, OTEX, BCE and KO on isolated `make api
  API_PORT=8017` / `make web WEB_PORT=3017 API_PORT=8017`. Real browser iframe
  viewports exercised **360 and 390px, light and dark**: 24 combinations. No
  overflow inside the new section. On CPB/QSR/ZTS, the analyst table opened and
  reopened at its maximum scroll position, with sticky brand cells and 12/4/1
  rows respectively. Term buttons toggled their actual client state. CPB's
  disclosure has two filing links. No source filing links were followed.
- The already-recorded Financial Health overflow remains outside this section:
  360px page overflow was 151px for CPB and 122px for QSR/ZTS/KO. Thus AC11's
  section behavior passes; the whole page still has that pre-existing limitation.
  Citation batching and that overflow remain in `story_13_7b_render.deferred`;
  neither was silently counted as fixed.
- Positive paths, current-version filters and declared absence behavior remain
  covered. No new figure, schema migration, mapping/spec version, pipeline write,
  provider fetch, dev/production write, or settled-decision change was introduced.
  Historical survey wording was not expanded into a new provider survey.
- Rejected candidate: the coverage loader rejecting a newly mapped filer still
  declared absent is a declaration-consistency check, not a failure of runtime
  "rows win". A future survey must update its versioned declaration too; no such
  contradictory mapping is introduced by this branch.
- After the last edit: full backend suite/lint, frontend suite/types/lint, and
  `make py F=scripts/verify_acquired_brands_guards.py`. Results are reported with
  the pushed commit. Story and sprint status remain **review**; never merged here.

## Review focus

- `acquiredBrandsSentence`: every clause must be implied by the payload; look for a claim that holds on
  dev data by coincidence (the mockup's first draft did this with "unchanged").
- The absence path: is any filer able to read "no brands" when it was never reviewed?
- The version filters in `acquired_brands.py`: an old formula version's rows must never mix in.
- Not verified: production data (Render), which may lag dev until a pipeline run.
- Query cost: the overview's fixed budget rose 10 -> 12, but 13.7a's builder still costs one SELECT
  per brand value (CPB ~95, 118 ms), which the query-count fixture cannot see. Recorded as backlog.

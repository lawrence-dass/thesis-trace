# Ops 17: Altman and Beneish components cite their inputs

Status: done
Date: 2026-12-01
Records: `component_scores_record_no_input_facts` (engineering-findings.yaml) — resolves it.
Scope: scoring input links, one API field, the arithmetic table's Sources column. No score,
no formula, no mapping changes.

## Why

AD-19: provenance travels with every value. Piotroski and Sloan record each signal's
`(concept, fiscal_year)` inputs; the runner turns them into `score_inputs` rows and the page
into source chips. Altman and Beneish never set `SignalOutcome.inputs`, so the dev store
holds 0 fact links for either (Piotroski 3154, Sloan 776). Altman already links the market
price (and FX rate) it used (`score_inputs.market_price_id` / `fx_rate_id`), but the
overview's provenance query joins on `canonical_facts`, so that link never reaches the API.
Ops 14 therefore shipped the arithmetic table without a Sources column.

## Decisions (Lawrence, 2026-12-01)

- **The market price is cited as a non-filing source chip** ("Tiingo close · {date}"), and the
  Bank of Canada FX rate the same way when the filer reports in CAD. It names where the
  figure came from without dressing it as an SEC filing. Not a link: Tiingo has no public
  per-date page.

## Acceptance criteria

1. **Altman records its fact inputs.** Every *computed* component's `SignalOutcome.inputs`
   lists each canonical fact it read, year t:
   - x1: current_assets, current_liabilities, total_assets
   - x2: retained_earnings, total_assets
   - x3: ebit, total_assets
   - x4: shares_outstanding, total_liabilities (the price stays a `market_price_id` link)
   - x5: revenue, total_assets
   An `insufficient_data` component records none (Piotroski's existing rule). A
   financial-sector exclusion records none.
2. **Beneish records its fact inputs**, years t and t-1, per index, matching what
   `beneish.py` actually reads: dsri (receivables, revenue), gmi (revenue, cogs), aqi
   (current_assets, ppe_net, total_assets), sgi (revenue), depi (depreciation, ppe_net),
   sgai (sga, revenue), tata (net_income, cash_from_operations, total_assets; year t only),
   lvgi (current_liabilities, long_term_debt, total_assets).
3. **The runner writes them.** `score_altman` and `score_beneish` add one `ScoreInput` per
   recorded fact with a resolvable `fact_id`, exactly as `score_piotroski` does. Altman's
   existing price/FX row is unchanged.
4. **The API serves market sources.** `SignalOut` gains `market_sources: list[MarketSource]`
   (default `[]`), each `{kind: "market_price" | "fx_rate", source, date, value_display}`
   (e.g. `market_price`, `tiingo`, `2025-12-31`, `"106.20 USD"`; `fx_rate`,
   `bank_of_canada`, date, `"1 USD = 1.3706 CAD"`), loaded in the same batched style as
   `_provenance_for_runs` (one query for all runs, no per-signal query). `Provenance` is not
   overloaded: it requires an accession number, which a price does not have.
5. **The arithmetic table shows Sources** (Altman, Beneish): one cell per component row
   holding its fact chips (labelled via `conceptLabels.json`) and, for x4, a non-link
   "Tiingo close · {date}" chip and, when present, "Bank of Canada rate · {date}" (each
   chip's tooltip carries the value the scorer used). A row
   with no sources shows "—" (insufficient components, and the 39 legacy runs in
   `live_score_runs_the_pipeline_no_longer_produces`, which no rescore replaces). The phone
   stacked layout labels the cell "Sources", as Ops 14's F2 fix does for condition rows.
6. **Old API, new page.** If the API predates this story (no `market_sources`), the page
   renders exactly as Ops 14 did for that table — never an error, never an all-dash layout.
   (The 2026-12-01 outage: Vercel ships on merge, ahead of Render.)
7. **Scores unchanged.** After `make rescore` on dev, every non-superseded run's aggregate
   value and every component's stored arithmetic equal their pre-rescore values (a script
   compares before/after and exits nonzero on any difference, and on reading zero rows).
8. **Tests, literal expectations:** scorer unit tests pin each component's `inputs` tuple
   (AC 1-2); a runner test asserts `score_inputs` rows land for both models (count first,
   then content); a repository test asserts `market_sources` for a CAD filer (price + FX)
   and a USD filer (price only); render tests for the Sources cell, the "—" row, the
   market chips and the old-API case.
9. **Browser render (DoD 5)**, subjects chosen by code path: CP (CAD → FX chip; derived
   facts), a USD us-gaap filer (price only), an IFRS filer (BCE or CCJ, Beneish via ifrs
   concepts), SHOP FY2023 (facts only as a later filing's comparative). Phone width once.
10. **Production**, guided, one verified step at a time: backend deploys first (auto,
    migrate-on-start; no migration in this story), then `make prod-rescore YES=1` with an
    explicit yes, then a read-only overview check that x4 carries a Tiingo chip.

11. **What Changed reports no phantom facts** (added 2026-12-02, found by the pre-review
    behaviour search; blocking under rule 3 because the wrong claim is user-visible and
    this story causes it). `diff/engine.py` compares two runs' input facts. An Altman or
    Beneish run written before Ops 17 computed every component but linked no facts, so
    against a rescored run every input read as appearing from nothing: on dev, OTEX's
    DEFAULT view showed 725 such rows across 50 runs, and CP since the rescore 566, with
    no figure moved. A signal that was computed but linked no facts is "inputs not
    recorded": a fact missing on that side is skipped, not reported. An
   `insufficient_data` signal has no successfully computed input set (it may have read
   partial inputs before failing) and keeps today's behaviour (its new facts are reported
   with coverage_gained).

## Tasks

- [x] AC 1: `scoring/altman.py` records inputs; unit tests.
- [x] AC 2: `scoring/beneish.py` records inputs; unit tests. Recorded from the reads each
      index makes (a wrapping `g`), not declared, so citation and arithmetic can't drift.
- [x] AC 3: `scoring/runner.py` writes them via `_link_fact_inputs`, now shared by all four
      scorers; runner tests (`tests/test_component_inputs.py`, 7 tests). Suite 818 passed.
- [x] AC 4: `MarketSource` schema + `_market_sources_for_runs` (one IN query; overview
      9 → 10 queries, slope still 0, `test_overview_query_count` updated with the reason);
      `tests/test_market_sources.py` (3). `_plain_decimal` goes through `str()`: the test
      caught `Decimal(float)` printing 1.43890000000000006785... for an identity-map row.
      Live: `scripts/check_market_sources.py` on dev — 5192 signals, 190 price links,
      40 with FX, all served exactly as stored. Suite 821 passed.
- [x] AC 5-6: `SignalBreakdown.tsx` Sources column (shared `SourcesCell`, also used by the
      condition table), `ui/MarketSourceChip.tsx`; 7 render tests (30 in the file, 267 web).
      The column is keyed on the field's PRESENCE, so an Ops 14-era API keeps the exact
      four-column table. Chip text is "Bank of Canada rate · {date}", not "USD/CAD": the
      pair is not an API field and the page doesn't parse display strings; the value
      ("1 USD = 1.3706 CAD") is in the tooltip. Mutations M1-M8 all caught (PR body).
      tsc and eslint clean.
- [x] AC 7: `scripts/check_rescore_unchanged.py` snapshot → `make rescore` → compare, on
      dev. Positive control first: against a snapshot copy with two planted changes it
      printed both as named FAIL lines and exited 1. Rescore: 862 runs (901 live; the 39 not
      rescored are `live_score_runs_the_pipeline_no_longer_produces`'s). Compare: 901 runs,
      5192 signals, no field changed. Fact links: altman 0 → 2043, beneish 0 → 5715,
      piotroski 3154 → 3154, sloan 776 → 776 (the shared `_link_fact_inputs` writes what
      the two old loops did). AC 4's sweep re-run after: 190 price links, 40 FX, OK.
- [x] Record the deferred finding: `piotroski_signals_under_cite_their_inputs`. Counted
      per signal before writing it: 6 of 9 signals, not the 2 first noticed (11 missing
      links per computed run). Out of this story's ACs; no wrong figure (rule 3).
- [x] AC 11: `_computed_without_inputs` in `diff/engine.py`; 4 tests in
      `test_diff_engine.py` (2 fixes, both directions; 2 controls: coverage_gained still
      reports its facts, and a real change beside an unrecorded signal still shows). Live
      after the fix: CP since the rescore `no_change` (was 566 rows); OTEX's default view
      3 fact rows (was 725+), each a real change (the 2026-09-02 share-count scale fix).
- [x] Pre-review checks (CLAUDE.md rule 5), after the last edit: backend 825 passed, ruff
      clean; web 268 passed, tsc and eslint clean, `next build` 19/19 pages against the dev
      API (`make web-build` omits CI's ALLOW_OFFLINE_BUILD, so it needs a live API).
      Behaviour search (every reader of score_inputs, every provenance consumer) found
      AC 11. Literal expectations throughout. Mutations: backend 15/15, frontend 8/8.
- [x] AC 9: browser render (dev, worktree API :8001 + web :3001, Chrome), no console errors.
      - CP FY2025 Altman: Sources column; each component's facts; X4 adds dashed
        "Tiingo close · 2025-12-31" and "Bank of Canada rate · 2025-12-31".
      - **Found and fixed:** the new column narrowed Component, so "Market Value of Equity"
        wrapped and its Term button centred the lines. Names are one line from `sm` up
        (`sm:whitespace-nowrap`); re-rendered: 21px tall, table 1198px in a 1238px card.
        A render test pins the class (jsdom has no layout; the screenshot is the check).
      - BCE FY2025 Beneish (IFRS): every index cites t and t-1 with readable labels; SGAI
        "—" (by-nature filer, no SG&A, correct). No raw key in the table.
      - AAPL: X4 cites Tiingo only, no FX chip.
      - SHOP FY2023: Beneish cites the FY2024 10-K (…-25-000012), where its FY2023 facts
        live; its Altman run is legacy (dashes, as designed).
      - Phone (386px same-origin iframe; Chrome would not size the window below 1280): rows
        stack, labels Input ratio / × Weight / = Adds / Sources, no chip past the edge.
        The page scrolls sideways 125px, measured as the maturity table, not the
        breakdown (unchanged with every breakdown hidden): noted on
        `fundamentals_and_maturity_chips_show_raw_concepts`, pre-dates this story.
      - After the fix: 268 web tests, tsc and eslint clean.
- [x] Close `component_scores_record_no_input_facts` with the evidence.
- [x] Codex review: unused market links filtered from the served sources; provenance
      identity and AC 11 boundary tests added. See the review notes below.
- [x] After merge, AC 10 (2026-12-02, each step confirmed before the next):
      - Render was still on b3d6003 (#180); a manual "Deploy latest commit" put cdb5aca
        (#182) live, confirmed by Lawrence. The AC's "auto" was wrong.
      - The local checkout was one commit behind. `make prod-rescore` runs LOCAL code, so
        it was synced to cdb5aca first; the old scorers would have linked no facts.
      - `make prod-check`: schema up to date. `make prod-rescore YES=1` (explicit yes):
        792 runs, 13 issuers, exit 0.
      - One read-only GET of CP's production overview: FY2025 X4 cites Tiingo 2025-12-31
        (73.63 USD) and Bank of Canada 2025-12-31 (1 USD = 1.3706 CAD). Beneish: 93 of 93
        computed components cite facts. Altman: 80 of 82; the two without are FY2009 X1
        and X2 (`live_score_runs_the_pipeline_no_longer_produces`).
      - Not done: no before/after score comparison on production (AC 7 ran on dev), no
        browser render of the production page, no filer but CP.
- [x] Second Codex review's tests (9886a92) were committed 11 minutes after #182 merged,
      so they reached `main` in the follow-up PR, not in #182.

## Codex review (2026-12-02)

- **Fixed:** a resolved market price was served even when X4 never computed (financial
  exclusion or missing shares). The runner's existing stored link is preserved (AC 3);
  the batched API query now requires a matching computed ScoreResult. The live sweep uses
  the same eligibility rule. Both regression cases failed before the correction.
- **Fixed:** runner tests checked counts without verifying the linked facts. They now
  compare canonical concept/year identities with literal input pairs. Routing every
  Beneish input to the latest year fails the test despite unchanged row counts.
- **Fixed:** AC 11 tests now cover a fact added/removed beside another recorded input,
  all four models, coverage lost, facts without a ScoreResult, and a signal present at
  only one endpoint. Broadening the unknown-input classification fails these controls.
- **Verified:** X1's three declared facts include working capital's external reads and
  cached total assets. Removing each fixture fact independently checks all five Altman
  components' actual missing-input dependencies against literal expectations. Beneish's
  first-read tuple order is incidental: the API explicitly sorts provenance by year and
  concept; downstream diffs key facts by signal/concept/year.
- **Verified:** loaded scoring values and fact IDs come from the same canonical rows,
  so a computed input cannot lose its ID on the current database loader path. A missing
  ID in a deliberately incomplete lookup is still treated as unknown recording under
  AC 11; no version inference or heuristic was added. The 39 non-rewritten runs remain
  under the same explicit legacy rule.
- **Verified:** HTTP serialization retains market_sources even when empty; it is not
  excluded by defaults/null settings. The query-count test still proves a flat ten-query
  overview across different history lengths.
- **Documentation corrected:** AC 4's stale `detail` example was wrong; schema, API and
  page consistently use value_display. The runner comment also overstated a resolved
  price as always used, and AC 11's prose overstated insufficient components as reading
  nothing. Their existing storage and comparison semantics are retained.
- **Fixture corrected:** the CP filing-link test had paired CP's accession with CPB's
  CIK. It now passes CP's CIK and asserts the corresponding literal EDGAR URL.
- **Read-only re-verification:** the saved pre-rescore snapshot still matches all 901
  runs and 5,192 signals. The corrected market-source sweep serves 187 computed price
  links (40 with FX), excluding three resolved links belonging to insufficient X4 rows.
  CP's five-column card shows filing sources, a Tiingo close and the Bank of Canada
  rate; its component button remains 21px tall and the table 1,198px wide. At 386px,
  all five rows retain Input ratio / Weight / Adds / Sources labels and no source chip
  extends past the viewport. AAPL shows price only; BCE's computed IFRS indices show
  their t/t-1 filings while SGAI shows a dash; SHOP FY2023 cites the later comparative
  filing and its legacy Altman sources remain dashes. No dev rescore or production
  write was performed for this review.
- **Deliberately unchanged:** explicit Altman tuples, recorded Beneish reads, Tiingo's USD
  denomination and the pipeline's six-letter base+quote FX pairs. These match their
  producing paths. Piotroski under-citation and the pre-existing maturity-table phone
  overflow remain the recorded deferred work. Production AC 10 remains pending.

## Codex second review (2026-12-02)

- **Scope:** reviewed the first review's market-source eligibility fix, downstream
  provenance consumers, and the new tests' expected values. No new production-code
  defect was confirmed; the first review's settled scoring and AC 11 decisions remain
  unchanged.
- **Market-source controls added:** financial-sector exclusion writes an
  `insufficient_data` X4 result and an `excluded_out_of_scope` run. Tests now retain a
  stored market link while independently checking the API query and sweep against
  literal expectations for `pass`, `fail`, `insufficient_data`, and an absent X4
  result. Both computed statuses retain their source; the latter two cases do not.
  Restricting either query to `pass` fails the `[fail]` test. Allowing a missing result
  through either query fails the `[no_result]` test (each mutation run independently
  with `make test-one T=tests/test_market_sources.py::test_market_api_and_sweep_require_a_computed_result`,
  exit 2). All mutations were restored.
- **Explanation controls added:** Altman and Beneish gain distinct accession citations
  without changing their literal explanation text. Raw values, arithmetic display
  strings, and market display values cannot enter that text. A planted market-value
  leak fails both model cases in
  `test_new_component_provenance_adds_citations_without_adding_explanation_figures`
  (exit 2); restored. The HTTP test also checks the new component citations while
  keeping an armed LLM spy: even `polish=true` never calls it.
- **Other consumers verified:** compare reads verdicts, not input-link counts; a render
  control pins its four model rows and displayed verdicts despite different source
  counts. `sectionFreshness` uses fact period ends, ignoring market observation dates
  and duplicate citation periods; a literal control now covers component sources.
  Golden scoring assertions read run/result values, not provenance counts. The other
  market-input readers filter by the market/FX foreign keys, so new fact links do not
  change their inputs.
- **Literal-expectation audit:** the component-input, diff-engine, and market-source
  tests compare independently specified facts, events, or display strings. Set
  comparisons are backed by counts where duplicates matter; none of their assertions
  depends on a loop over an unchecked empty result.
- **Comment corrected:** the market-source test header claimed a resolved stored
  price was necessarily used. The code is correct: a resolved link can survive an
  excluded or insufficient X4. Only the header changed, not that storage policy.
- **Deliberately unchanged:** production logic, the first review's settled areas,
  deferred Piotroski under-citation, and the phone-layout finding. This review adds no
  layout change. The story remains `review`; production AC 10 remains pending. No dev
  or production rows were changed; database mutations used the guarded test database.

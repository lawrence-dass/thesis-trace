# Ops 17: Altman and Beneish components cite their inputs

Status: in-progress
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
   (default `[]`), each `{kind: "market_price" | "fx_rate", source, date, detail}` (e.g.
   `market_price`, `tiingo`, `2025-12-31`, close as a display string; `fx_rate`,
   `bank_of_canada`, date, `USDCAD`), loaded in the same batched style as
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
    `insufficient_data` signal genuinely read nothing and keeps today's behaviour (its new
    facts are reported with coverage_gained).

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
- [ ] Codex handoff prompt; after merge, AC 10.

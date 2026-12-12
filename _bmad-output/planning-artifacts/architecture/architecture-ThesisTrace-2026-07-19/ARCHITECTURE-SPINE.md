---
name: 'ThesisTrace'
type: architecture-spine
purpose: build-substrate
altitude: initiative
paradigm: 'Batch Pipeline + Read-Only Query API (CQRS-style split, pipes-and-filters internally)'
scope: 'ThesisTrace whole-system architecture spine, derived from prd.md FR-1-21 and foundational-decisions.md D1-D7'
status: final
created: '2026-07-19'
updated: '2026-07-21'
binds:
  - FR-1
  - FR-2
  - FR-3
  - FR-4
  - FR-5
  - FR-6
  - FR-7
  - FR-8
  - FR-9
  - FR-10
  - FR-11
  - FR-12
  - FR-13
  - FR-14
  - FR-15
  - FR-16
  - FR-17
  - FR-18
  - FR-19
  - FR-20
  - FR-21
sources:
  - '_bmad-output/planning-artifacts/prds/prd-ThesisTrace-2026-07-17/prd.md'
  - '_bmad-output/planning-artifacts/foundational-decisions.md'
companions: []
---

# Architecture Spine — ThesisTrace

## Design Paradigm

**Batch Pipeline (write path) + Read-Only Query API (read path) — CQRS-style split.** The pipeline is internally structured as pipes-and-filters: EDGAR/Tiingo -> ingest -> raw store -> canonicalize -> validate -> score -> Postgres.

- **Write path (batch, scheduled):** ingestion, raw storage, canonicalization, validation, and scoring run on a schedule (Render Cron Job), never inside a user request.
- **Read path (query, on-demand):** FastAPI and Next.js query materialized Postgres state only. They never compute a score, never call EDGAR or Tiingo, and never trigger the pipeline.
- **Why this shape:** the problem is batch-computation-dominant (periodic filings, deterministic scoring against a fixed formula), not runtime-swappable — hexagonal/ports-adapters would add abstraction the problem doesn't need.
- **Maps to source tree:** write path = `backend/ingestion/`, `backend/raw_store/`, `backend/canonicalization/`, `backend/validation/`, `backend/scoring/`, `backend/formulas/`; read path = `backend/api/`, `backend/explanation/`, `frontend/`.

## Invariants & Rules

```mermaid
flowchart LR
    subgraph Write["Write Path — Batch Pipeline (scheduled, Render Cron)"]
        EDGAR[(SEC EDGAR)]
        TIINGO[(Tiingo)]
        INGEST[Ingestion]
        RAW[(raw_facts)]
        CANON[Canonicalization]
        VALID[Validation]
        SCORE[Scoring]
    end
    subgraph Store["Postgres (Supabase)"]
        DB[(canonical_facts / market_prices / score_runs / score_results / data_quality_issues)]
    end
    subgraph Read["Read Path — Query (on-demand)"]
        API[FastAPI read-only endpoints — Render Web Service]
        WEB[Next.js frontend — Vercel]
    end
    OPERATOR[Operator-only trigger]

    EDGAR --> INGEST
    TIINGO --> INGEST
    INGEST --> RAW
    RAW --> CANON
    CANON --> VALID
    VALID --> SCORE
    SCORE --> DB
    DB --> API
    API --> WEB
    OPERATOR -.->|protected, shared-secret| INGEST

    WEB -.->|never calls| EDGAR
    WEB -.->|never calls| TIINGO
    API -.->|never calls| EDGAR
    API -.->|never triggers| SCORE
```

### AD-1 — Batch Pipeline (write) + Read-Only Query API (read), CQRS-style split

- **Binds:** all
- **Prevents:** the read path computing scores or calling EDGAR/Tiingo live; the write path serving a user-facing request; ports-adapters-style runtime-swappable seams the problem doesn't need.
- **Rule:** all computation runs in the scheduled batch pipeline (ingest -> raw store -> canonicalize -> validate -> score -> Postgres), never inside a request. FastAPI/Next.js only query materialized Postgres. Dependency direction is one-way: pipeline -> Postgres -> API -> frontend (see diagram above).

### AD-2 — Immutable raw storage + versioned canonicalization

- **Binds:** FR-3, FR-4, FR-6, FR-7, FR-8, FR-11
- **Prevents:** raw source data or canonical facts being overwritten or silently reinterpreted, breaking audit trail and reproducibility.
- **Rule:** `raw_facts` is append-only, keyed by `(accession_number, content_hash)`. `canonical_facts` are derived via versioned `concept_mappings`; a mapping change produces a new mapping version, never an in-place mutation.

### AD-3 — Deterministic Canonical Fact selection rules

- **Binds:** FR-3, FR-4, FR-6, FR-7, FR-8
- **Prevents:** silent, arbitrary default selection among ambiguous or conflicting XBRL facts.
- **Rule:** selection order is **(0) a fact carrying DIMENSIONS is not a candidate for an undimensioned canonical concept at all** — it is a different fact, excluded before ranking begins — then (1) as-originally-filed over restated comparative, (1a) within the originally-filed tier, an amendment of that same fiscal year (10-K/A, 40-F/A) over the original it amends — the filer's own supersession, which AD-6 depends on, not a guess; two competing amendments of one year remain ambiguous — (2) higher decimals precision. Any unresolved ambiguity writes a `data_quality_issues` row with status `needs_review` — never a defaulted guess. *(1a added 2026-09-02 closing `canonical_facts_amendment_gap`: without it AD-6's "referencing the new canonical_facts" was unsatisfiable, since an amendment's restated value could only ever tie with — and be flagged against — the original.)* *(Clarified 2026-12-07, Ops 32: "originally filed" means the filing's own reporting period is the fact's year — its stored year end, corrected to its full-year statement period — never EDGAR's `fy` label, which is wrong on some filings (NVDA FY2011-14, SHOP FY2023). A `needs_review` ambiguity row is marked `resolved`, never deleted, once the rules select a figure for its concept-year.)* *(Extended 2026-12-07, Ops 33, for consolidated facts — member facts keep their own order, and have never raised an ambiguity: **(1b) in every tier, an amendment replaces the filing it amends for every year that filing carries** (D-33-1). "The filing it amends" is the one original of the same form family (10-K/A → 10-K, 40-F/A → 40-F) and reporting period, filed before it; with none, or two, the amendment replaces nothing. That filing's candidates are dropped only when the amendment itself shows the figure, so a Part III amendment displaces nothing. **(2a) with no original, the earliest annual report showing the figure wins, by filing date** (D-33-2) — the closest to "as originally filed", and the column the next year's figures sit beside under the same accounting. An amendment takes the date of the filing it amends. Rule 2a never applies inside the originally-filed tier. The ambiguity test runs through 2a, so a conflict remains only between reports filed the same day, or between two amendments of one filing. Before this, any disagreement among comparatives stayed blank with a warning: 43 on the dev store, AAPL, NKE, CP, KO, BCE, MSFT.)*
- **Rule 0 replaces the original rule (2), "least-dimensioned/most-specific member" (Story 13.1, 2026-09-10).** That clause assumed a single flat candidate pool in which a dimensioned fact could legitimately compete and simply rank lower. It was never implemented, and never needed to be, because the only production source — the Company Facts API — carries no dimensional data at all. It therefore read as enforced from 2026-07-19 until Story 13.1, over a year. Ranking is the wrong mechanism: a segment's revenue is not a worse measurement of consolidated revenue, it is a measurement of something else. Two failure modes were reproduced against the real canonicalizer before the guard landed — a dimensioned fact that DISAGREES opens a spurious `ambiguous_selection` (which also suppresses the consolidated fact entirely), and a dimensioned fact that is the SOLE candidate for a filer-year silently becomes the canonical consolidated value with no flag raised, the same lone-candidate blind spot as `otex_capex_sign_error_fy2007_fy2009`. Enforced by `backend/tests/test_dimensional_fact_contract.py`. A dimensioned fact may enter candidacy only through an explicit axis/member-scoped mapping for a dimension-aware canonical concept; no generic consolidated or total-segment member is a fallback. The current `canonical_facts` key cannot represent multiple member facts for one issuer/concept/year/mapping_version, so member-aware facts require a separate store or key extension (Story 13.4).
- **Rule 0's one exception (Ops 38, 2026-12-11): a share count from the statement of equity.** A fact whose dimensions are EXACTLY `{StatementEquityComponentsAxis: <member>}`, with the member `CommonStockMember`, `TreasuryStockMember` or `TreasuryStockCommonMember`, is the company's own share count in the statement of equity, and may source an undimensioned share-count concept (`shares_outstanding`, `shares_issued`, `treasury_shares`). Its limits are enforced at load by `mappings/engine.py` (`_check_equity_component`), not by convention: share-count concepts only, us-gaap only, the declared members only, and ranked after the undimensioned source of the same tag. At selection it must also be dated exactly at a fiscal year end and come from **that year's own annual report** (`originally_filed_only`): a later report's statement of equity restates earlier balances for any split since, and the price it is paired with is the unadjusted close of that year (SHOP FY2021, read from the FY2024 10-K after the 2022 10-for-1 split, gave a ~$1.73T market value on the dev store). A second axis (NKE's class axis) makes it a per-class figure, and it stays out. Every other dimensioned fact remains excluded; `test_ops38_year_end_shares.py` holds both sides of the boundary. Widening the axis, the members or the concepts is an amendment of this AD, not a mapping change.

### AD-4 — Dual-source ingestion

- **Binds:** FR-3, FR-4, FR-6, FR-7
- **Prevents:** silent gaps for custom-taxonomy facts the Company Facts API omits.
- **Rule:** SEC Company Facts API is the primary ingestion source; raw Inline XBRL parsing is the audit/fallback path for facts the Company Facts API omits **and the only path to facts it structurally cannot carry**. On a value conflict between the two sources for the same fact, Company Facts wins and the divergence writes a `data_quality_issues` row (AD-17); Inline XBRL only supplies facts Company Facts omits, never silently overrides.
- **Extended 2026-09-10 (Story 13.1) for DIMENSIONED facts.** The Company Facts API carries no dimensional data whatsoever — not sparsely, not by exception; segment- and member-level facts are absent by design, verified live against a 4.6 MB fetch (`company_facts_api_carries_no_segment_dimensions`). So for a dimensioned fact Inline XBRL is not a *fallback* but the sole source. For a dimensional-vs-undimensioned pair, the conflict clause above does not apply: there is no Company Facts dimensional counterpart, and a dimensioned fact is never the "same fact" as its undimensioned counterpart (AD-3 rule 0). This is a contract for Story 13.2's future Inline ingestion path, not a claim that source-conflict detection is implemented by this story; if that path produces genuinely overlapping same-identity facts, it must apply the existing conflict policy. Dimensions form part of a fact's identity in `raw_facts` (they are hashed into `content_hash`, or two members reporting an equal value collide on `(accession_number, content_hash)` and one is silently dropped).

### AD-5 — Versioned exact formula specification

- **Binds:** FR-3, FR-4, FR-6, FR-7, FR-11
- **Prevents:** ambiguity between named model variants (Altman Z vs Z' vs Z", Beneish 8-var vs 5-var, Sloan balance-sheet vs cash-flow approach) and untracked silent formula changes.
- **Rule:** each formula's equation, inputs, thresholds, rounding policy, missing-data policy, and divide-by-zero policy lives in a versioned config/spec artifact (e.g. `formulas/piotroski_v1.yaml`), not a DB table. Every `score_run` records the `formula_version` used, referencing the spec version by string. A spec declares rounding via an **enumerated mode** (default `ROUND_HALF_EVEN`) applied by one shared decimal engine — never free-form per spec (AD-15). Each spec also pins the stable `signal_key` vocabulary and the cited band copy its results use (AD-12, AD-18).

### AD-6 — Append-only versioned score_runs

- **Binds:** FR-3, FR-4, FR-6, FR-7
- **Prevents:** amended/restated filings (10-K/A) silently overwriting or invalidating prior scores.
- **Rule:** an amendment triggers a new `score_run` referencing the new `canonical_facts`; the prior run is marked superseded, never deleted or mutated. The "current" score for an issuer/model is the single latest non-superseded `score_run`; superseded runs stay queryable but are never the default surfaced result. Resolves PRD Open Question 2.

### AD-7 — Deterministic-first explanation; LLM as constrained rewrite only

- **Binds:** FR-12
- **Prevents:** the LLM introducing a new claim, number, or citation not already present in `score_results`/`canonical_facts`.
- **Rule:** explanation text is generated as a template directly from `score_results`/`canonical_facts`, with no LLM in the computation loop. An LLM, if used, may only rewrite/polish already-correct text — never originate content. Tightens FR-12 beyond the PRD's "cited narrative" language; flagged as a PRD-touching refinement pending PM confirmation.

### AD-8 — Strict Python/TypeScript domain boundary

- **Binds:** all
- **Prevents:** scoring or canonicalization logic leaking into the frontend.
- **Rule:** Python owns ingestion, canonicalization, and all score computation — **including threshold-band classification**: the band label (e.g. Safe/Grey/Distress) is computed in scoring and stored in `score_results`. Next.js owns presentation only — it renders exactly what the read API returns, contains no scoring/canonicalization logic, and never recomputes or hardcodes band cutoffs (AD-12).

### AD-9 — EDGAR access discipline

- **Binds:** FR-3, FR-4, FR-6, FR-7 (ingestion)
- **Prevents:** violating SEC fair-access policy, or non-reproducible ingestion runs.
- **Rule:** ingestion uses an identifying User-Agent, stays at or under 10 req/s, caches and retries with backoff, is idempotent by `(accession_number, content_hash)`, and is replayable.

### AD-10 — Read path never triggers writes

- **Binds:** FR-1, FR-2, FR-5, FR-8, FR-9, FR-10, FR-13, FR-14
- **Prevents:** an anonymous user request triggering recomputation or pipeline execution.
- **Rule:** all public FastAPI endpoints are read-only against materialized Postgres. Recompute/admin operations require a protected, operator-only path (shared-secret header), never exposed anonymously. Ties to foundational-decisions D4 (no end-user auth; operator-only if any).

### AD-11 — Altman market-data gap resolved via Tiingo `[ADOPTED]`

- **Binds:** FR-4, FR-5
- **Prevents:** substituting book value for market value of equity; using `EntityPublicFloat` (wrong as-of date — Q2, not FYE); using `dei:EntityCommonStockSharesOutstanding`, which is a **cover-page fact dated to the 10-K's filing date** (confirmed live 2026-07-21 against CP, QSR, OTEX — commonly 45-75+ days after fiscal year-end for a December filer), not FYE — the same class of as-of-date bug this AD exists to eliminate. Because canonicalization groups facts by `period_end.year`, using this fact would silently starve Altman's X4 (and Piotroski's `shares_not_diluted` signal) of data for every real filer whose FYE and filing date span a calendar-year boundary — i.e. most December-FYE companies.
- **Rule:** Altman Z-Score's market value of equity = period-end closing price (Tiingo free tier, "most recent close on or before FYE") x shares outstanding, sourced from a priority-ordered concept fallback chain (never `dei:EntityCommonStockSharesOutstanding`): (1) `us-gaap:CommonStockSharesOutstanding` — confirmed genuinely FYE-dated for single-class filers (CP, QSR, OTEX); (2) `us-gaap:WeightedAverageNumberOfSharesOutstandingBasic` — fallback for multi-class-share filers whose 10-Ks don't tag the point-in-time concept (confirmed against SHOP, whose 10-Ks lack `CommonStockSharesOutstanding` entirely). A lower-priority concept never contends for "ambiguous" against a higher-priority one — they measure different things; the priority tier is a hard preference, not a tiebreak among equals. Altman stays in Phase 1 scope; never computed with a book-value substitute.

### AD-12 — Verdict synthesis: per-model threshold juxtaposition `[ADOPTED]`

- **Binds:** FR-9
- **Prevents:** the Verdict becoming a further blended/weighted single number across models, or an LLM-invented figure.
- **Rule:** the Verdict shows each live model's own published, cited threshold classification side by side — never combined into one score. Bands are each model's own, not an invented split: Piotroski per its original paper (Strong 8-9, Weak 0-1, and 2-7 shown as **Middle/mixed** with no invented cutoff); Altman >2.99 Safe / 1.81-2.99 Grey / <1.81 Distress; Beneish >-1.78; Sloan per its versioned formula-spec threshold. The band label is precomputed in scoring and stored in `score_results` (AD-8); the frontend renders the stored label and never recomputes cutoffs. Exact band copy and its citation live in each formula spec (AD-5).

### AD-13 — Backend hosting = Render `[ADOPTED]`

- **Binds:** all (infra)
- **Prevents:** split-platform DevOps overhead for a solo builder (Fly.io lacks built-in cron; Railway has no free tier and per-service billing).
- **Rule:** the FastAPI read API runs as a Render Web Service; the scheduled batch pipeline runs as a Render Cron Job. Both on one platform/bill.

### AD-14 — market_prices entity

- **Binds:** FR-4
- **Prevents:** Altman computation depending on a live, unlogged Tiingo call at read time.
- **Rule:** `market_prices` (`issuer_id`, `price_date`, `close_price`, `source`, `fetched_at`) persists every fetched close price. Altman computation joins through this table; it never calls Tiingo live during a read request. The FYE market price is the close on the **last trading day on or before fiscal-year-end** (not an exact-date-only match, which would miss weekend/holiday FYEs).

### AD-15 — NUMERIC/DECIMAL, never FLOAT/DOUBLE

- **Binds:** FR-3, FR-4, FR-6, FR-7, SM-1
- **Prevents:** silent floating-point rounding divergence between independently-built calculation code, which would break golden-dataset matching (SM-1) in hard-to-trace ways.
- **Rule:** every financial figure stored or computed anywhere in the pipeline or Postgres schema is `NUMERIC`/`DECIMAL`. `FLOAT`/`DOUBLE` is never used for a financial value. Rounding uses one enumerated policy (default `ROUND_HALF_EVEN`) applied by a single shared decimal engine (AD-5), never a per-module choice — otherwise two independently-built evaluators could classify the same company differently at a threshold boundary.

### AD-16 — Tri-state signal status; never a defaulted zero

- **Binds:** FR-3, FR-4, FR-5, FR-6, FR-7, FR-8
- **Prevents:** a missing input being stored as NULL and silently coerced to a failing `0` (or a passing value) downstream — the exact guess/default FR-3 forbids.
- **Rule:** every per-signal / per-component result carries an explicit `status` enum — `pass` | `fail` | `insufficient_data`. A missing or unresolvable input is `insufficient_data`, propagated verbatim through scoring → API → frontend; no layer coerces it to a numeric default.

### AD-17 — Single `data_quality_issues` contract and mutation owner

- **Binds:** FR-3, FR-4, FR-6, FR-7, FR-8
- **Prevents:** canonicalization and validation (both of which raise issues) writing clashing row shapes, or either stage unilaterally rewriting another's issue status.
- **Rule:** `data_quality_issues` has one documented row shape and a closed `status` enum — `needs_review` | `resolved` | `dismissed`. Any pipeline stage may **append** an issue; only the protected operator path (AD-10) mutates a status. No in-place status rewrite by a pipeline stage.

### AD-18 — Canonical `score_results` shape and `signal_key` vocabulary

- **Binds:** FR-3, FR-4, FR-5, FR-6, FR-7, FR-9, FR-10, FR-12
- **Prevents:** scoring, explanation, and the API diverging on an EAV-vs-JSON-blob row shape or on ad-hoc signal names.
- **Rule:** `score_results` is one row per model per signal/component — `(score_run_id, model, signal_key, value NUMERIC, status [AD-16], band_label, threshold_ref)`. `signal_key` is a stable snake_case vocabulary pinned in each formula spec (AD-5); every consumer reads by that key.

### AD-19 — Provenance is a first-class invariant

- **Binds:** FR-5, FR-8, FR-9, FR-10, FR-11, FR-12
- **Prevents:** the product's core "traceable to the filing line item" promise degrading into a rendering convention the backend and frontend can diverge on.
- **Rule:** every displayed canonical value and every score input resolves to a provenance reference — `(accession_number, xbrl_concept / line item, filing period, source)` — end to end. The read API returns provenance alongside the value; the frontend links to it. A value with no resolvable provenance is not displayed as fact.

### AD-20 — Sector-scope applicability state

- **Binds:** FR-4, FR-5, FR-6, FR-8, FR-9
- **Prevents:** an out-of-scope company (financials, per D6) or a caveated one (capital-intensive, per D6) being shown a bare number as if unconditionally valid.
- **Rule:** each model result carries an `applicability` state — `computed` | `excluded_out_of_scope` | `computed_with_caveat`. Scoring sets it per D6 (financials excluded from Altman/Beneish; capital-intensive firms carry the interpretive caveat); the API and frontend render it uniformly — never a bare score for an excluded or caveated case.

### AD-21 — FR-12 LLM: small, cheap, env-keyed, out of the numeric loop

- **Binds:** FR-12
- **Prevents:** an unpinned or expensive model, or a hardcoded provider key, in the Phase-1 explanation feature.
- **Rule:** FR-12's explanation uses a small, cheap model — default Anthropic Claude Haiku 4.5 — with the API key supplied via env var and the provider swappable. It performs constrained rewrite only (AD-7) and is never in the numeric/computation loop. Fits the ~$25/mo cost ceiling.

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Naming (entities, files, interfaces, events) | Internal PKs are UUID, except `issuers` (keyed by CIK string) and `filings` (keyed by SEC `accession_number` string) — natural external keys. |
| Data & formats (ids, dates, error shapes, envelopes) | `DATE` for fiscal/filing dates; `TIMESTAMPTZ` for `computed_at`/`fetched_at`; ISO 8601 throughout. All FastAPI errors use one documented envelope: `{error: {code, message, details}}`. A lens not yet covered for a company is a **success**-envelope `not_available` state, never an error and never a fabricated zero (aligns with the AD-16 status semantics). Financial figures are `NUMERIC`/`DECIMAL` only, never `FLOAT`/`DOUBLE` (AD-15). |
| State & cross-cutting (mutation, errors, logging, config, auth) | Config via env vars only for secrets (EDGAR contact, Tiingo key, LLM key, DB connection) — never hardcoded. No end-user auth in Phase 1 (foundational-decisions D4); admin/recompute endpoints protected by a shared-secret header, operator-only, not a full auth system. |

## Stack

| Name | Version |
| --- | --- |
| Next.js | 16.2.10 |
| React | 19.2.7 |
| FastAPI | 0.139.x |
| Pydantic | 2.13.x |
| SQLAlchemy | 2.0.51 (async `AsyncSession`) |
| Python | 3.12 / 3.13 |
| Postgres (Supabase) | 17 |
| Render | Web Service + Cron Job (~$8-10/mo) |
| Vercel | free/hobby tier ($0) |
| Tiingo | free tier API ($0) |

## Structural Seed

```mermaid
erDiagram
    ISSUERS ||--o{ FILINGS : files
    FILINGS ||--o{ RAW_FACTS : contains
    RAW_FACTS }o--|| CONCEPT_MAPPINGS : mapped_by
    CONCEPT_MAPPINGS ||--o{ CANONICAL_FACTS : produces
    ISSUERS ||--o{ CANONICAL_FACTS : has
    ISSUERS ||--o{ MARKET_PRICES : has
    ISSUERS ||--o{ SCORE_RUNS : has
    SCORE_RUNS ||--o{ SCORE_INPUTS : uses
    SCORE_RUNS ||--o{ SCORE_RESULTS : produces
    CANONICAL_FACTS ||--o{ SCORE_INPUTS : feeds
    MARKET_PRICES ||--o{ SCORE_INPUTS : feeds
    FILINGS ||--o{ DATA_QUALITY_ISSUES : flags
    CANONICAL_FACTS ||--o{ DATA_QUALITY_ISSUES : flags
```

```text
ThesisTrace/
  frontend/           # Next.js — presentation only, renders read API output (AD-8)
    app/               # overview, methodology, comparison pages
  backend/
    ingestion/         # EDGAR Company Facts + Inline XBRL fallback, Tiingo close price (AD-4, AD-9)
    raw_store/         # raw_facts — append-only (AD-2)
    canonicalization/  # concept_mappings, canonical fact selection (AD-2, AD-3)
    validation/        # data_quality_issues (single contract), accounting-identity checks (AD-3, AD-17)
    formulas/          # versioned formula specs, e.g. piotroski_v1.yaml — rounding mode + signal_key + cited bands (AD-5)
    scoring/           # score_runs / score_inputs / score_results — tri-state status, applicability, backend band label (AD-5, AD-6, AD-15, AD-16, AD-18, AD-20)
    explanation/       # deterministic template + constrained LLM rewrite, Claude Haiku default (AD-7, AD-21)
    api/               # FastAPI read-only query endpoints, provenance in payload (AD-1, AD-10, AD-19)
  db/
    migrations/        # schema incl. market_prices (AD-14)
```

**Deployment & environments:** Render Web Service (FastAPI read API) + Render Cron Job (batch pipeline), both on one platform/bill (AD-13). Vercel free/hobby tier for the Next.js frontend. Supabase free-tier Postgres 17 (500MB DB, 5GB egress) auto-pauses after 7 days of DB inactivity; the daily scheduled batch ingestion job doubles as the keep-alive ping, so no extra mechanism is needed. Single production environment plus local dev (Python/Node run locally against a local or dev Supabase project) — no staging tier, matching hobby/solo scale; NFR rigor (monitoring, alerting, rollback) is deferred to Phase 4.

## Capability → Architecture Map

| Capability / Area | Lives in | Governed by |
| --- | --- | --- |
| FR-1 Starter list display | `frontend/app` | AD-8, AD-10 |
| FR-2 Ticker search | `frontend/app`, `backend/api` | AD-8, AD-10 |
| FR-3 Piotroski F-Score | `backend/scoring`, `backend/formulas` | AD-2, AD-3, AD-4, AD-5, AD-6, AD-15, AD-16, AD-18 |
| FR-4 Altman Z-Score | `backend/scoring`, `backend/formulas`, `market_prices` | AD-2, AD-3, AD-4, AD-5, AD-6, AD-11, AD-14, AD-15, AD-16, AD-18, AD-20 |
| FR-5 Quality/Health sub-signal display | `backend/api`, `frontend/app` | AD-3, AD-10, AD-16, AD-19 |
| FR-6 Beneish M-Score | `backend/scoring`, `backend/formulas` | AD-2, AD-3, AD-4, AD-5, AD-6, AD-15, AD-16, AD-18, AD-20 |
| FR-7 Sloan accruals ratio | `backend/scoring`, `backend/formulas` | AD-2, AD-3, AD-4, AD-5, AD-6, AD-15, AD-16, AD-18 |
| FR-8 Integrity sub-signal display & Provenance | `backend/api`, `backend/validation` | AD-3, AD-10, AD-17, AD-19 |
| FR-9 Company overview page (Verdict) | `backend/api`, `frontend/app` | AD-8, AD-10, AD-12, AD-18, AD-19, AD-20 |
| FR-10 Expandable sub-factor breakdown | `frontend/app` | AD-8, AD-10, AD-19 |
| FR-11 Methodology page per score | `backend/formulas`, `frontend/app` | AD-5, AD-19 |
| FR-12 Cited narrative explanation | `backend/explanation` | AD-7, AD-18, AD-21 |
| FR-13 Add to comparison | `frontend/app` (session-only) | AD-8 |
| FR-14 Side-by-side comparison view | `backend/api`, `frontend/app` | AD-8, AD-10 |
| FR-15 Cited filing Q&A | Deferred | — |
| FR-16 Valuation metrics | Deferred | — |
| FR-17 Growth trajectory metrics | Deferred | — |
| FR-18 Thesis save and re-verification | Deferred | — |
| FR-19 Thesis re-verification notification | Deferred | — |
| FR-20 Deep research request submission | Deferred | — |
| FR-21 Deep research fulfillment notification | Deferred | — |

## Deferred

- **Phase 2 entities (thesis/thesis_diff tables)** — FR-18 depends on Filing Q&A maturity and a browser-local persistence design not yet settled.
- **Phase 3 entities (deep_research_requests, notifications)** — FR-19-21 depend on async queue/worker infrastructure and Filing Q&A maturity, both Phase 2/3 work.
- **LangGraph Filing Q&A orchestration internals** — FR-15 is directional only in the PRD; detailed at that phase's own architecture pass.
- **Full auth system** — a startup-optional pivot per foundational-decisions D4; not needed while the product stays single-user/no-login.
- **SEDAR+/TSX-only ingestion pipeline** — explicit PRD Non-Goal, no phase scheduled.
- **Exact accounting-identity validation rule set** — the `data_quality_issues` tracking mechanism exists now; the specific checks are an implementation detail, not a spine-level invariant.
- **Sloan accruals exact threshold value** — pinned in the versioned formula spec (AD-5) at implementation time, not at spine level.
- **CI/CD, monitoring, rollback** — Phase 4 per the PRD; hobby-scale posture defers operational rigor. Note the exception: the **golden-dataset regression harness** for SM-1 (all four models' outputs matched against hand-verified/published values) is **in Phase-1 scope** — only its *CI automation* is Phase-4-deferred, so SM-1's correctness bar is enforceable from the first story.

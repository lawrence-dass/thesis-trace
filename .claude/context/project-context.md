# Project Context — Durable Rules & Learnings

> Loaded in every session. Keep it under ~200 lines. This holds the things that
> stay true across tasks — patterns, conventions, hard-won learnings — NOT
> session state (that lives in `.claude/handoff/CURRENT.md`).
>
> **Focus on the unobvious** — the details an agent would otherwise get wrong. State
> rules the agent must follow, not general knowledge. Where a rule comes from a real
> file, cite it: `[Source: path#section]`. Rules here are authoritative over model priors.
>
> Distilled 2026-07-29 from the now-archived `HANDOFF.md` (see
> `_bmad-output/archive/HANDOFF-2026-07-29.md` for the full narrative history —
> commit messages and PR descriptions carry the same detail going forward).

## Tech Stack

- Backend: FastAPI + async SQLAlchemy 2.0, Python, managed with `uv` (never bare `pip`/`venv`). Batch pipeline (ingest → canonicalize → validate → score) in `backend/pipeline/`.
- DB: Postgres 17. Local dev = Docker container `thesistrace-pg`; production target = Supabase (not yet provisioned).
- Migrations: Alembic, run from repo root (`db/migrations/`), not from `backend/`.
- Frontend: Next.js 16 (App Router) + Tailwind v4, semantic design tokens in `frontend/app/globals.css`.
- Deploy target (not yet live): Render (backend + cron job) + Vercel (frontend) + Supabase (DB). Cost ceiling ~$25/mo total.
- External data providers (deliberate, narrow exceptions to "no multiple providers"): SEC EDGAR (primary), Tiingo free tier (market close prices), Bank of Canada Valet API (USD/CAD FX rates, for CAD-reporting filers like CP).
- LLM: Claude Haiku 4.5, Phase 1 only — constrained rewrite of an already-computed deterministic template, never a plain wrapper doing free generation. LangGraph reserved for Phase 2 Filing Q&A only.

## Core Patterns

1. **Deterministic/LLM boundary is inviolable.** Every score/number is computed in Python, deterministically. The LLM only explains and cites an already-computed figure — it never originates one, never gives investment advice.
2. **AD-3 canonicalization tiebreak** (`backend/canonicalization/canonicalize.py`): as-originally-filed > concept-priority > decimals > fetched_at. A genuine conflict the rules can't resolve gets flagged as a `data_quality_issues` row (`needs_review`) — never silently guessed or defaulted.
3. **Tri-state signal status** (AD-16): every signal is `pass` / `fail` / `insufficient_data`. A missing input is `insufficient_data`, never a defaulted 0/false/zero.

## Naming Conventions

- Branches: `claude/<short-task-description>-<date>`, one new branch per session — never reuse an old branch name.
- Merge via PR only — never push directly to `main` (binding, see Anti-Patterns).

## Security Rules

- `.env` holds `DATABASE_URL` (dev) and `TEST_DATABASE_URL` (test) as **separate** values — see Anti-Patterns below for why this must never collapse to one.
- No end-user auth in Phase 1 (public, read-only product). Phase 3 notifications are email-capture only, no accounts.

## Anti-Patterns (do NOT do)

- **Never push directly to `main`.** Every session works on its own fresh branch, merges via PR. A real git divergence happened once from two concurrent sessions pushing straight to `main` — see `CLAUDE.md`'s Git workflow section (binding, read every session).
- **Never run `pytest` with only `DATABASE_URL` set** (no `TEST_DATABASE_URL`) — the test teardown drops all tables, and it will wipe the *dev* database if the test URL isn't distinct. Real incident; documented in `.env.example`.
- **Never trust that an XBRL tag's mere existence means it covers the right fiscal years.** Different filers use different tag variants for the same concept, and some switch tags mid-history (e.g. CP switched its PP&E tag in FY2021). Always verify live, per-year coverage against real `data.sec.gov` company-facts JSON before adding a fallback mapping — the original `shares_outstanding` bug (dei cover-page date corrupting fiscal-year bucketing) was exactly this class of mistake.
- **Never treat "no XBRL tag for concept X" as automatically meaning X is zero.** It can be a genuine reclassification artifact (e.g. SHOP's convertible debt flips between `Current`/`Noncurrent` tags as it nears maturity — mapping only the Noncurrent tag would make leverage look like it swings to zero when the debt hasn't actually been repaid). When genuinely ambiguous, leave `insufficient_data` rather than force a fallback.
- **Never assume the "latest fiscal year" is the right one to surface per model.** A model can resolve for some historical years and not the most recent one (e.g. Beneish needs 8 sub-indices simultaneously); picking "latest run that exists" regardless of whether it has a value can hide real, valid results behind an unrelated newer insufficient year — see `api/repository.py`'s `get_company_overview` Verdict-selection logic.
- **No TradingView / off-the-shelf charting** — custom visualizations only (differentiates from the sibling portfolio project `equipulse`).
- **Never render a visual blend of the four models** (D12, 2026-08-27): no filled multi-axis polygon, no aggregate shape/number/grade summarizing multiple models — that is the Verdict rule applied to pixels, and Simply Wall St's snowflake is additionally design-patented. The hero glyph keeps every model's axis separate. Do not "improve" it into a snowflake.
- **Never add a writer to the batch pipeline without an idempotency key.** `pipeline/run.py` is a *daily* cron (`0 6 * * *`) over the same canonical facts, and `get_company_overview` surfaces every `data_quality_issues` row whose status isn't `dismissed`. A stage that inserts unconditionally accumulates one row per night and the UI shows the same warning N times after N days. `canonicalize_issuer` already models the pattern (skip what exists); `run_validation` had to be given it before wiring in (PR #22). Dedup must ignore status, or a `dismissed` issue gets resurrected.
- **Never select "the latest filing" with `max(accession_number)` over `form_type LIKE '10-K%'` — it returns the 10-K/A, not the 10-K.** Bit twice in one session (2026-09-08, SHOP and CP). An amendment's XBRL instance carries only the amended portion: ~12-13 KB with 7 contexts, visually identical to a failed download, and it will make a filer look like it reports no segments/intangibles at all. Match `form_type = '10-K'` exactly, or order by filing date among originals. [Source: `engineering-findings.yaml#acquisition_epic_scoped_to_us_gaap_filers`]
- **Never let a test infer its precondition from ambient environment.** `Settings` (`app/config.py`) resolves values from the process env *and* an `.env` file (`env_file=".env"`, resolved relative to the CWD). A test asserting a var is absent passes in CI — which sets neither — while failing for anyone who sourced a real `.env`. That's deterministic-per-environment with the environments disagreeing, and green CI wrongly implies soundness. Pin both inputs: `monkeypatch.delenv(...)` **plus** neutralising the file fallback (`Settings(_env_file=None)`, or `monkeypatch.setitem(Settings.model_config, "env_file", None)` when the call is internal). See `test_health.py` and `test_verdict_explanation.py`.

## Standing/locked decisions

- Phase 1 company universe: CP, QSR, OTEX, SHOP (cross-listed Canadian, US-GAAP 10-K filers, non-financial sector) — do not silently re-litigate.
- **D11 (2026-08-27): the universe follows the researcher.** D8's Canada-first *posture* is superseded (its technical consequences — IFRS/40-F support, derivations, per-filer validation — all stand). Universe = companies Lawrence genuinely researches; US-primary in practice. All seven existing filers stay. The first US filer is named by the first decision packet (D10), never by a planning doc. "Not a screener", SM-C1 and the live-data DoD govern every addition. [Source: `foundational-decisions.md#D11`]
- All four deterministic models are in scope for Phase 1 (Piotroski, Altman, Beneish, Sloan). Value + Growth lenses are Phase 2.
- Verdict is always a transparent per-model threshold classification shown side by side — never a blended/weighted single score.
- Golden-dataset verification (PRD OQ1 / SM-1) is **CLOSED** as of 2026-07-29 — all four companies hand-verified against real EDGAR data. See `backend/tests/golden/phase1_golden.yaml`.

## How Lawrence works

- **Wants research-backed grounding, not assertions.** Verify claims (live data checks, web research) before locking in a feature, competitor claim, or technical assumption — expected even when not explicitly asked.
- **Quality over reduced scope.** When a real technical gap surfaces, solve the underlying problem rather than defaulting to the option that cuts scope. Willing to invest more engineering effort to keep something fully correct.
- **Catches gaps himself and expects them taken seriously.** "Wait, did we cover X?" is genuine gap-finding — verify before reassuring from memory.
- **Values honest pushback**, not reflexive validation of every idea.
- **Standing preferences (every session):** (1) mark the recommended option whenever presenting choices; (2) commit frequently, always at the end of a major task, with a clear message; (3) explain in plain language after each major task — what was done, how to review it.

## Learnings — 2026-07-29

- Real EDGAR company-facts JSON has several sharp edges, all fixed in canonicalization: `dei` cover-page facts are dated to the filing date (not FYE) and must be excluded from fiscal-year-end determination; 10-K/A amendments can carry a less reliable `fiscal_year_end` than the original 10-K; a 10-K's own "selected quarterly financial data" footnote tags quarterly sub-periods under the same accession/fiscal-year label as the true annual figure; an accounting-standard-adoption "opening balance as of Jan 1" snapshot can land in the same calendar year as the true Dec-31 closing balance. All resolved by filtering candidates to full-year-duration facts whose `period_end` matches the issuer's own recognized fiscal-year-end day (with tolerance for non-Dec-31 FYEs like OTEX's June 30).
- CP is a genuine railroad-accounting edge case: no COGS/SGA tags at all (functional expense categories instead), reports entirely in CAD (needed the Bank of Canada FX integration for Altman's X4).

## Learnings — 2026-07-29 (later session)

- **Architecture diagrams live at `docs/diagrams/`** (3 files + README) and are rendered in-app at `/architecture`. The page **reads the markdown at build time** and extracts the ```mermaid block, so the docs are the single source — editing a diagram updates the app. Do not paste diagram source into a component. The page reads from outside `frontend/`, so Vercel needs "Include files outside the root directory" enabled.
- **Validate a diagram by rendering it, not by reading it.** `npx @mermaid-js/mermaid-cli` caught three defects that syntax inspection missed: subgraph titles with `<br/>` render *clipped behind* the first row of nodes (keep them single-line); back-edges silently scramble stage order so numbered stages render out of sequence; and `flowchart LR` with 6+ subgraphs sprawls to a 4:1 aspect that's unusable in a doc.
- **Drawing the system found a real dead-code gap.** `run_validation` had been implemented and tested since Epic 1 but was never called — tests alone never caught it because the test invoked it directly. Tracing the pipeline for a diagram is what surfaced it. Diagrams earn their keep as an audit, not just documentation.
- **`sprint-status.yaml` action items drift badly.** As of 2026-07-29 four of five were already satisfied but still recorded `open`, which would have sent a fresh session chasing solved problems. When closing one, record the *evidence* (file, commit, PR) rather than just flipping the flag.
- **Phase 2 has no epic breakdown.** `epics.md` defines Epics 1–4 only; all are done. Phase 2 exists as PRD prose only, and PRD **OQ8** (universe expansion: manual EDGAR validation vs automated screening) and **OQ9** (lens sub-metric depth) block that planning — both are Lawrence's calls.
- **Known tech debt:** nine test files assert against `backend/tests/fixtures/shop_company_facts.json`, which is entirely **synthetic** (fabricated accession numbers; tags SHOP doesn't use). Only the golden dataset uses real EDGAR data, so those nine can stay green against fiction — the same class of gap as the `shares_outstanding` and CP PP&E bugs.

## Learnings — 2026-08-01 (D8 / IFRS track)

- **IFRS is not "less comprehensive" — the mismatch is presentation, not disclosure quality.** Canadian 40-F filers tag densely (BCE 288 concepts, Cameco 250, Suncor 234, all FY2017–2025). What varies is IAS 1's allowance of expenses **by nature** vs **by function**: a by-nature filer has no SG&A line to tag at all, so Beneish's SGAI is unresolvable. Same shape as CP's missing COGS under us-gaap. Never conclude a taxonomy is unsupported from one filer — Suncor alone (2 of 4 models) would have killed D8; Cameco scores 4 of 4.
- **EDGAR XBRL for 40-F filers starts ~FY2017** — ~9 years vs OTEX's 24 under us-gaap. Fine for point-in-time scoring (needs two consecutive years) but a real constraint on the Phase-2 Growth lens's long-trend promise. Do not promise decade-plus charts for Canadian names.
- **The "tag exists but doesn't cover the years you need" trap recurs per taxonomy.** Under ifrs-full: `Revenue` can carry a single year while `RevenueFromContractsWithCustomers` (IFRS 15) carries the rest; `NumberOfSharesOutstanding` can be sparse where `NumberOfSharesIssued` is complete. Always check per-year coverage, never mere tag presence — this is the same class as the original `shares_outstanding` dei bug.
- **A caveat may annotate a score; it must never alter one.** Cameco FY2021's Beneish is +20.84 because gross margin collapsed 5.91%→0.13%, making GMI 45.1. Every input is correct and the arithmetic is right. Clamping or suppressing would be ThesisTrace originating methodology — forbidden for our own code as much as for an LLM. Presentation guards belong in the versioned formula spec, explicitly labelled as ours rather than the model author's.
- **Model-specific display logic silently applied to another model is a recurring bug class.** `bandTone()` omitted Beneish's band vocabulary; `explanation/template.py` asserted capital intensity as the reason for *every* `computed_with_caveat` run. Store the reason as data rather than inferring it from a shared enum.
- **Verify academic formulas from the PRIMARY source before encoding them — and re-verify a previous verification.** Applied twice to the same formula, with the second pass overturning the first. On 2026-08-01 a session concluded the five-factor M-score's `0.107` coefficient belongs to DEPI (not TATA as StableBread has it), citing Roxas (2011) and a secondary reproduction. Reading the Roxas original in full on 2026-08-02 showed it **contains no coefficients at all** — it applies Beneish's own model — and that it **contradicts itself** on DEPI vs TATA within three sentences. That question is OPEN, not settled; do not encode either reading. Full analysis: `_bmad-output/planning-artifacts/research-beneish-five-variable-model.md`. The general rule: a recorded "verified" claim is only as good as the source it names, so check that the cited source actually contains the thing being claimed.

## Learnings — 2026-08-04 (D8 close-out: mapping specs, golden catch-up)

- **A formula spec's `inputs` list is load-bearing, not documentation.** `scoring/runner.py` reads it to decide whether a run consumed an input that is not comparable across filers, and the methodology page publishes it. `piotroski_v1.yaml` declared 6 inputs while `scoring/piotroski.py` read 9, so the comparability caveat shipped in PR #32 could never have fired on `gross_profit`, `long_term_debt` or `revenue`. A test now asserts declared ⊇ actually-read for every model. Generalise: when a declarative list drives runtime behaviour, something must enforce that it matches the code.
- **Independent verification must not import the thing it verifies.** The golden hand-computation for the IFRS filers imports nothing from `backend/scoring` or `backend/formulas`, which is why it caught its own error rather than rubber-stamping: **Sloan uses AVERAGE total assets across two years, Beneish's TATA uses year-end.** Reusing the scoring module, or comparing only aggregates instead of every component, would have recorded a wrong figure as golden. Also confirm the guard bites — corrupting an expected value must fail the suite.
- **Spec prose has two audiences and needs two fields.** `derivations_v2.yaml` carries `note` (maintainer-facing, may cite decision records and file paths) and `rationale` (published verbatim on `/methodology`, must stand alone). The first version published "DECISION, not an identity — recorded per D8 consequence 3" to end users. Caught only by rendering the page, not by type-checking. Anything user-visible gets looked at in the browser before it ships.
- **SM-1 is a claim about the universe, so expanding the universe reopens it.** Golden coverage was closed 2026-07-29 against 4 filers; D8 grew it to 7, leaving three scored nightly with no test pinning any value. Structural tests (which models resolve) are not numeric guards. Any future filer addition must extend `phase1_golden.yaml` in the same change, or SM-1 silently stops holding.

## Learnings — 2026-08-04 (Phase 2 planning opened)

- **A superseding decision is not landed until every document it contradicts is updated in the same change.** D8 shipped IFRS support on 2026-07-29, but a week later `SPEC.md` (the *canonical contract* per CLAUDE.md) still read "Universe is fixed and US-GAAP-only" and listed "No IFRS-reporting companies" as a non-goal, and `prd.md` still deferred IFRS "indefinitely" against a universe of 4. Code, universe and golden dataset were all correct — only the contract lagged. This is dangerous precisely because BMad derives epics from SPEC + PRD: Phase 2 planning read off that contract would have produced epics for a product that no longer exists. When a decision supersedes another, grep for the superseded claim across `_bmad-output/` and fix every hit in the same commit.
- **Check whether an open question has been overtaken by events before answering it.** PRD OQ8 asked how Phase 2 should grow the universe "to 5–10 companies" — but D8 had already grown it 4 → 7 during Phase 1, using the very manual process OQ8 posed as one of its options. The question had been answered by precedent; the real decision left was only whether to keep that process. Re-read an open question against current state, not against the state it was written in.
- **Two proposed metrics can silently duplicate shipped ones.** OQ9's "receivables-vs-revenue" is substantially Beneish's DSRI and "cash-vs-earnings" substantially the Sloan accruals ratio — both already computed and displayed. Adding them would have shipped a second, differently-computed view of the same figure, creating exactly the "why do these disagree?" problem the provenance invariant exists to prevent. Before adopting a metric from an older planning doc, check it against what the models already compute.
- **`sprint-status.yaml` was unparseable by any YAML reader** from ~2026-08-02 to 2026-08-04 — an unterminated quoted string in `d8_ifrs_track` step 5's `follow_up`. Nothing caught it because the file is only ever read by humans and agents, never parsed. If you add prose to it, run `python3 -c "import yaml; yaml.safe_load(open(...))"` afterwards.
- **Phase 2 shape is D9, not the PRD's feature list.** Sequenced around one real investment decision (change detection → narrow reverse DCF → thesis journal/diff → growth → filing Q&A), with the next feature chosen from *the largest observed research failure* rather than the next list item. Epics 6–9 in `epics.md` are deliberately under-decomposed for this reason — do not "finish" them ahead of the evidence.


## Learnings — 2026-08-04 (Epic 5 implementation)

- **Rendering a page in a browser found 4 real bugs that 27 passing tests missed.** Story 5.4 alone surfaced an engine boundary defect (a first-ever run became its own predecessor, so the page reported "No change since {date}" about a comparison that never happened), a date rendering a day early west of Greenwich, silent rounding of a filed figure, and a duplicated band row. None was reachable from the API contract or a unit test. The standing rule earns its keep — treat it as mandatory, not diligence.
- **A wrong fix can still diagnose the right bug.** The first attempt at the 5.4 defect was a `has_real_prior` heuristic; it broke four existing tests, and *those failures* showed the boundary operator (`<=` vs `<`) was the actual defect. When a fix breaks unrelated tests, read the failures before reaching for a second patch.
- **Semantics that vary per model belong in the spec, not in code.** Piotroski/Altman are higher-is-better; Beneish/Sloan are LOWER-is-better because they measure risk. Encoding "improving = value rose" would have told readers that rising manipulation risk is good news. Declared per model with a citation, and a test enforces the citation.
- **A comment is not a published rationale.** `trajectory_v1.yaml` stated in a YAML *comment* that its thresholds were ThesisTrace's own, but not in the machine-readable `note` — the field a reader actually sees. Instance 2 of the conformance rule (see 2026-08-13).

## Learnings — 2026-08-05 (post-Epic-5 hygiene + the v2 profile fix)

- **"Rule B subsumes rule A" is a claim about every input, so deleting A needs a test where the two disagree.** Story 5.7's review replaced "a schedule needs at least one middle year" with "a schedule must be contiguous from year one", recording that the latter subsumed the former. It does not: a lone year-1 bucket is a contiguous prefix of length one. The rules differ on exactly one shape, that shape was live (OTEX, six fiscal years), and it shipped a one-row "Repayment schedule" restating the near-term debt card with a different measurement basis. Spec v2 requires both, with a test on each side of the boundary. When a refactor retires a rule as redundant, the boundary case is the deliverable, not an optional extra.
- **A golden entry whose fixture cannot reproduce its own stated reason is pinning an outcome, not verifying it.** `phase1_golden.yaml` asserted `no_profile` for OTEX in every year and passed throughout, because the trimmed fixture carries none of OTEX's year-1 facts — so it structurally could not produce the shape that broke. The entry's own note had already said the fixture could not reproduce the reason; nobody drew the conclusion that the guard was therefore inert. Where a fixture cannot exercise the reason, say so **and** cover the reason somewhere that can.
- **Documentation of a rule does not hold the rule.** The same golden entry's comment described a requirement the review had already removed, correctly stating the intent and incorrectly stating the implementation, with nothing connecting them. Fixed by making the profile loader pin both admission rules as declared spec fields. Instance 3 of the conformance rule (see 2026-08-13).
- **SPLIT 2026-08-20.** The 14 finding sections below moved to `engineering-findings.yaml`; `sprint-status.yaml` is now the tracker only (~260 lines) and `test_the_tracker_holds_only_tracking` keeps it that way. Findings accumulated there because `bmad-sprint-planning` REGENERATES the tracker and preserves only `action_items`, so the tracker was the one place a finding was both read every session and test-protected from the generator. It survived where it did not belong.
- **`sprint-status.yaml`'s failure mode is always "meaning parked in a comment".** Four failures now, one cause. Epic titles lived in trailing `#` comments or nowhere; the reason Epics 6-9 had no stories was prose. `epic_catalog` (added 2026-08-05) carries title + `decomposition: decomposed | deferred` + `deferred_under`/`decompose_when`, and a test requires any epic with no tracked stories to declare the deferral. Story keys are DERIVED from `### Story N.M` headings in `epics.md` — adding one to sprint-status alone fails CI, so an "inconsistency" there is usually upstream and often deliberate.
- **A value used only to decide whether to FETCH is invisible when it is wrong.** `pipeline/run.py`'s `_payload_reporting_currency` read `us-gaap` only, so it returned None for every IFRS filer and no USD/CAD rate was fetched for CCJ/BCE/SU — all three CAD reporters. Nothing broke, because `scoring/runner.py` asks the CANONICAL facts for the currency and found a rate CP had already stored for the same Dec-31 year ends. Correct by coincidence: drop CP, or add an IFRS filer with a non-Dec-31 year end, and Altman's X4 divides USD market cap by CAD liabilities. Two lessons: **two code paths answering the same question must not use different sources** (payload vs canonical facts), and a hardcoded `us-gaap` gate can survive the whole D8 sweep when its output only gates a side effect. The function had **no test at all** — check coverage on the helpers that decide what to fetch, not just on what computes.
- **A binary enum collapsed four different situations into one word.** `epic_catalog`'s `decomposition: decomposed | deferred` deferred Epics 6-9 as a block, but each had a different blocker: Epic 6 needed a data spike, Epic 7 an architecture decision (its "on return the system diffs" requires persistence, and Phase 1 has no auth), Epic 8 two design calls, Epic 9 a citation-evaluation framework that does not exist. The fix was not a third enum value — it was replacing "is this deferred?" with the per-item question **"can its acceptance criteria be written truthfully today?"** Generalise: when one flag governs several items, check whether they actually share a cause before treating the flag as the decision.
- **A gap appearing in EVERY concept at once is a method smell, not a coverage finding.** The Epic 6 spike briefly reported a uniform FY2023 gap for SHOP across capex, cash, tax, CFO and D&A. Artifact: EDGAR company-facts' `fy` field is the FILING's fiscal year, not the fact's period, so a 2023-ending fact appears under `fy=2024` and `fy=2025` as a comparative. Re-bucketing on `end` showed no gap. Real tagging gaps are concept-specific — a filer omits a line item, never an entire year of its cash-flow statement. Same fiscal-year-bucketing trap as the original `shares_outstanding` dei bug.
- **Re-canonicalizing to a new `MAPPING_VERSION` needs no EDGAR fetch.** `canonicalize_issuer` reads stored `raw_facts`, and its idempotency skip is scoped per mapping version, so a bump writes new rows rather than skipping. Verified 2026-08-05 going `concepts_v3` → `concepts_v7` on the dev DB. The debt queries filter on `mapping_version` and the score queries do not, so until that pass runs the model cards render while both debt cards silently return empty — a half-degraded page that looks healthy.

## Learnings — 2026-08-13 (Epic 6 retrospective — reverse DCF, stories 6.1–6.7 + the AD-1 fix)

- **THE CONFORMANCE RULE (canonical statement — six instances, this project's most-repeated bug class).** *If prose claims conformance to an AD, either a test enforces it or the claim is decoration.* The tell is always the same: **nothing fails when the claim is false, and nothing needs editing when it becomes true.** `sensitivity.py`'s docstring read "Computed deterministically in Python on the write path (AD-1) — a read never triggers 35 solves"; it was false the day it was written, stayed false through two stories, and became true when PR #69 moved the computation **without needing an edit**. Story 6.4's AC said "stored" and the code stored nothing. Instances, all same shape: (1) `derivations_v2.yaml`'s `note`/`rationale` · (2) `trajectory_v1.yaml`'s comment-not-field · (3) the OTEX golden entry · (4) `epic_catalog`'s binary enum · (5) `sensitivity.py`'s AD-1 docstring · (6) **AD-3's "least-dimensioned/most-specific member" clause and `raw_facts.dimensions`, declared since 2026-07-19 and never implemented** (2026-09-08, Epic 13 — see that section). Instance 6 generalises the rule beyond prose to *declared-but-unexercised mechanisms*: an unused column and an unimplemented spine rule read exactly like enforced ones. [Source: PR #69, `backend/tests/test_reverse_dcf_store.py`]
- **The golden fixtures are TRIMMED SUBSETS, and every new capability hits that wall.** Story 6.7 found CP's fixture carried 23 us-gaap tags and neither a capex nor a cash-and-equivalents tag, so all seven filers resolved `insufficient_data` — the golden entries would have looked complete while asserting nothing about the new capability. The mappings were fine; the fixtures were the gap. Rebuild missing entries from the dev store's own `raw_facts` joined to `filings` (already-ingested real EDGAR data, keyed to accession numbers) rather than re-fetching. **Assume the next capability hits this too, and check the fixture can exercise the new concepts BEFORE writing the golden entries.** Distinct from the OTEX entry above: that was one fixture that could not reproduce its own reason; this is every fixture being blind to anything added later. [Source: `story_6_7_golden_coverage`]
- **When a standard PERMITS a choice, verify which choice each filer made from its own tags — never infer it from the standard.** IFRS lets filers classify interest paid as operating or financing, and the two IFRS filers chose differently: BCE `InterestPaidClassifiedAsOperatingActivities`, Cameco `InterestPaidClassifiedAsFinancingActivities`, both 10 years. **Consequence that survives the epic: Cameco's `cash_from_operations` EXCLUDES interest paid while every other filer's includes it, so `CFO − capex` is not the same measurement across the universe and Cameco's free cash flow reads systematically high.** Carried as versioned spec data and applied as a caveat at computation time — it annotates, never alters. [Source: `story_6_2_live_verification`]
- **An overlap-year equality proof licenses a fallback for ONE filer and must be pinned by a test.** QSR files both `CashAndCashEquivalentsAtCarryingValue` and the restricted-inclusive tag in FY2016–18 and they are identical to the dollar, which proves QSR carries no restricted cash — so the restricted-inclusive tag IS its unrestricted cash. The proof is filer-specific: a test now requires the two tags to be equal for **every** universe filer that files both, so adding a filer with real restricted cash fails loudly instead of silently inflating cash and understating enterprise value. Same technique that validated `revenue − cogs` against filers filing `GrossProfit` directly. [Source: `story_6_2_live_verification`]
- **A tag whose name contains the concept is often not the concept.** Three live traps in one epic: `CapitalExpendituresIncurredButNotYetPaid` is an accrual disclosure, not cash capex (SHOP tags it 8y, QSR 4y — the exclusion is load-bearing, not theoretical); cash-plus-restricted-cash is not cash; and the two us-gaap pre-tax-income tags differ on equity-method income and are not interchangeable. Check accrual-vs-cash and inclusive-vs-exclusive semantics before mapping, not just the name.
- **A browser spot-check only covers the code paths YOUR chosen filers exercise.** Story 6.6 was verified live against CP/OTEX/QSR/SU and looked clean; `/code-review` then found the operand label map omitted the four derivation-leaf concepts the API emits recursively — reachable only via CCJ and BCE, neither of which was in the spot-check. **Choose spot-check subjects by which code paths they exercise, not by convenience**, and treat a review after a clean visual check as complementary rather than redundant. [Source: `story_6_6_browser_verification`]
- **A NUMERIC column's scale must be chosen against the producing algorithm's tolerance, not copied from its neighbours.** The reverse-DCF solver converges to 1e-7 and returns ~26 significant digits; the codebase's usual money-shaped `NUMERIC(28,6)` would have rounded the answer **coarser than the bisection that produced it**. Rate columns are `NUMERIC(18,10)`. Two corollaries: assert the *quantization contract* rather than raw equality when comparing a stored figure to an in-memory one, and use `ROUND_HALF_UP` to match Postgres — Python's default is `ROUND_HALF_EVEN`, and the two agree on every non-tie, so the default passes indefinitely and then disagrees once. [Source: PR #69]
- **Moving computation to the write path means the feature is ABSENT until the pipeline runs.** After PR #69 a company page shows no reverse DCF until the cron has materialized that issuer. That is correct CQRS behaviour and is asserted deliberately (an unmaterialized issuer renders nothing rather than solving on the fly), but a fresh database is blank until 06:00. Any future read-path→write-path move inherits this; plan a post-deploy pipeline run rather than discovering it as a blank page.
- **A spike answers the DATA question and leaves the PRODUCT questions open.** Story 6.1 proved the operands could be assembled for 6 of 7 filers and deliberately did NOT unblock Epic 6's decomposition, because the horizon, terminal-value method, discount-rate treatment and solve target were still undecided. Do not let a green spike be read as "the epic is ready".
- **RESOLVED 2026-08-14.** `EPIC_STATUSES` now carries `blocked`, Epics 7-9 use it, and `test_blocked_status_agrees_with_the_catalog` binds it to `epic_catalog` **both ways** — a deferred epic left as `backlog` fails, and a `blocked` epic with no recorded deferral fails. Adding the enum value alone would have been a seventh instance of the same bug. Both directions were verified to fail before being declared fixed. The learning below still governs how to read the file. [Source: `test_sprint_status.py`]
- **`development_status: epic-7: backlog` READS AS "ready to pick up", and Epic 7 is not.** Its real gate lives in a different key — `epic_catalog`'s `decomposition: deferred` / `deferred_under: D9` — and `EPIC_STATUSES` has no `blocked` value, so `backlog` is the only legal thing to write. Two handovers consequently claimed "Nothing blocks Epic 7", which is false: D9 forbids selecting the next epic from list order at all; it must be chosen by the largest research failure named in a **decision packet (D10)**, which is also **D3.2**. **Before planning ANY epic, check `epic_catalog`, not `development_status`.** *(D3.2 CLOSED 2026-09-10 — the CPB packet's section 6 recorded "yes, and it reversed the decision", and its largest research failure selected Epic 13. Phase 1 has met its success definition for the first time. Epics 7-9 stay `blocked`: D9 selects ONE epic per packet, and this packet selected Epic 13.)* Sibling of the four `sprint-status.yaml` failures above — one field carries the meaning, another carries the answer a reader actually sees. Consider adding a `blocked` status so the two cannot disagree. [Source: `epic_catalog`, `foundational-decisions.md` D9/D10/D3.2]

## Learnings — 2026-08-14 (the `compactAmount` boundary fix; reading a coverage gap)

- **A recorded finding's blast-radius analysis can itself be scoped to the wrong branch.** The `compactAmount` write-up measured its two options precisely — "1 input changes" vs "461 inputs change" — and closed with "no real filer figure is exactly 950,000, so nothing is broken on the page today". Both statements were true *of the millions gate*, which is the only gate it examined. The **billions** gate had the identical defect with a far wider reachable window, and it was live: CP's FY2025 Year-4 repayment bucket rendered "0.99B" in a column of "M" values, and Suncor's near-term debt *headline* read "0.97B of 9.99B". The documented case genuinely never occurs; the undocumented sibling occurred on two pages. **When a finding is scoped to one branch, boundary or filer, check its siblings for the same shape before trusting its impact assessment** — a precise measurement of the wrong thing reads exactly like a precise measurement. [Source: PR #74]
- **A gate and the display it admits values into must read the SAME quantity.** The billions gate tested one decimal (`round(abs / 1e8) / 10 >= 1`) while its branch printed two, so a value that only reaches 1.0B at one decimal was promoted and then rendered below 1 — the gate asserting "at least 1.0B" and the formatter printing "0.97B". Each branch now tests the integer count of the unit it actually renders (hundredths of a billion, tenths of a million). Generalise: **whenever a predicate decides which formatter runs, express the predicate in the formatter's own units**, or the two will eventually disagree on a boundary nobody enumerated.
- **`toFixed` breaks ties on the stored double, not half-up.** `(0.95).toFixed(1)` is `"0.9"` and `(900.05).toFixed(1)` is `"900.0"`. This is the JS sibling of the `ROUND_HALF_UP` vs `ROUND_HALF_EVEN` trap already recorded for Postgres in the Epic 6 learnings: the default agrees with the intended rounding on every non-tie, so it passes indefinitely and then disagrees once. Round explicitly (`Math.round` on the magnitude, sign reattached) rather than trusting a formatter's tie behaviour.
- **The browser check earned its keep for the sixth time**, and this instance is the strongest argument yet for the still-open Epic-4 action item ("add a live-data spot-check to the DoD"): 34 passing tests, a clean `tsc`, a clean `eslint` and a written analysis of this exact helper all missed a defect that was visible in one screenshot. Choosing the spot-check subjects by which components they exercise (CP → `MaturityProfile`, SU → `NearTermDebtShare`) rather than by convenience is what made two pages enough.
- **A deliberate mapping decision and a tag-switch defect have IDENTICAL signatures in the data — check the spec's rationale before calling one a bug.** BCE's reverse DCF resolves only to FY2023 because `CurrentPortionOfLongtermBorrowings` covers FY2016–2023 and then stops, while the wider `CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings` runs through FY2025. That is the exact shape of CP's FY2021 PP&E switch and of the `shares_outstanding` bug, and it was one step from being reported as a defect. It is the opposite: `ifrs-full_v4.yaml:217` records a live-verified (2026-08-04) comparability decision — the wider tag exceeds the narrow one by 1.4–4.1bn in every shared year, the difference being commercial paper and securitized receivables, which the denominator excludes. "Fixing" it would have inflated BCE's ratio against every other filer while looking like a correction, and the missing years are correct `insufficient_data` under AD-16. **Before treating a coverage gap as a defect, grep the mapping spec for the concept and read the `note`, not just the mapping row.** This is why those notes carry the argument ("the wider tag includes X, which the denominator excludes") rather than merely recording the choice — a note saying "don't use tag X" would not have survived this challenge. [Source: `ifrs-full_v4.yaml:217`, `test_near_term_debt_share.py:204`]

## Learnings — 2026-08-27 (Epic 10, Story 10.2)

- **An SVG `<title>` child element causes a real React hydration mismatch — use a `title` attribute instead.** `VerdictGlyph.tsx` originally used `<title>{...}</title>` inside each axis's `<a>` for a hover tooltip. React's server-side HTML string serializer treats `<title>` specially (it doubles as HTML page metadata, normally unique-per-document in `<head>`), in a way that disagrees with how the browser's real SVG-namespace DOM parses the same tag when hydrating — a genuine, reproducible mismatch (production error #418), not a testing artifact. Confirmed by reverting just that one hunk and reproducing the error, then re-fixing it. Fixed by using a plain `title` string attribute on the `<a>` instead of a child element — no serialization ambiguity, and the anchor's accessible name still derives correctly from its own visible text content either way. Applies to any future component embedding `<title>` inside an `<svg>`, not just this one.

## Learnings — 2026-08-30 (Epic 11 planning + Codex review workflow)

- **`bmad-create-epics-and-stories`'s own first step is destructive on a mature project.** Its Step 1 copies `epics-template.md` over `{planning_artifacts}/epics.md` wholesale, then re-extracts FRs/NFRs from the PRD — built for greenfield epic generation, and it would have overwritten Epics 1–10 (47 done stories, all the `epic_catalog` deferral metadata for Epics 7-9) had it run. When adding a new epic to a project that already has a mature `epics.md`, add it by hand, matching the file's own existing conventions (`## Epic N:` summary in the Epic List, `### Story N.M:` Given/When/Then detail sections, `epic_catalog`/`development_status` entries in `sprint-status.yaml` with story keys derived via `_kebab()` in `test_sprint_status.py` — split the title on `—`/`(` first) — never invoke the skill's own generation step against an already-decomposed project.
- **Codex code review is worth the round-trip, but it consistently marks the story `done` instead of `review`.** Across two real reviews (PR #95, #96) it found genuine, verifiable issues both times — two real WCAG AA contrast failures on #95 (independently recomputed, its `4.630:1` figure was exact), and an invisible needle marker plus a missing `role="img"` on #96 (independently re-rendered and zoomed in to confirm the fix). Both times it also edited `sprint-status.yaml` to mark the story `done` while the PR was still open. This project's convention is `done` = merged to `main`, `review` = PR open (every prior epic follows this). Always re-check and correct that one field after applying Codex's fixes — verify its code changes AND audit its status-tracking edits, not just the former.

## Learnings — 2026-08-31 (Epic 11, Stories 11.3–11.8: Codex review and Term composition)

- **A reviewer's fix can be internally consistent and still wrong-direction — check which side of a reported mismatch is actually broken before applying it.** PR #101's Codex round correctly found that a `termDefinitions.ts` comment claimed Piotroski's definitions were "verbatim" from `piotroski_v1.yaml` while the code was actually adapted plain-language prose. Codex's fix made the CODE match the claim — rewriting readable "return on assets (net income ÷ total assets)" back into the spec's raw `net_income / total_assets`, reintroducing an unexplained "ROA" acronym, and deleting an explanatory clause entirely. That satisfied the comment's letter while breaking Story 11.5's own AC ("expand inline into a PLAIN-LANGUAGE definition") — the comment was the wrong side of the mismatch, not the code. Reverted the code, corrected the comment instead. When a review reports "X doesn't match Y", verify which of X/Y is actually correct before resolving toward either.
- **The same review round's two contrast findings WERE correct**, verified by independently recomputing WCAG relative luminance from the actual token hex values rather than trusting the reported ratio — matched to 3 decimal places both times. A reviewer can be right on some findings and wrong on others in the same round; one accurate finding doesn't buy blind trust for the rest.
- **Nesting an interactive element (`Term`) inside a semantically-colored container (`Badge`) is safe when status is redundantly encoded.** Badge's icon shape + background/border already carry pass/fail/insufficient-data status (AD-16's Accessibility Floor: color is never the only signal), so `Term`'s own fixed amber text color overriding just the nested label's text doesn't lose status information — confirmed live in both themes and both tones (Story 11.7, BCE + SHOP), not assumed from reasoning alone. Before assuming a color-override conflict is unsafe, check whether the information it might clobber is ALSO encoded another way (shape, position, a sibling element).

## Learnings — 2026-09-02 (`canonical_facts_amendment_gap` fix)

- **A finding's recommended option can be structurally impossible — re-derive the fix from the constraints, not from the recommendation.** The finding recommended "narrow the idempotency skip, no migration, keeps append-only". Those three cannot coexist: with a full unique key on `(issuer, concept, year, mapping_version)`, a changed winner leaves only UPDATE-in-place, which mutates a row that prior `score_inputs` reference. The recorded analysis was correct about the *bug* and wrong about the *fix*; the same care that goes into verifying a finding's reachability goes into verifying its remedy.
- **Two ADs can contradict each other silently when no live data exercises the seam.** AD-3 ranked a same-year 10-K/A as a tie with its original (→ ambiguity flag); AD-6 required the amendment's value to be what a new run references. Both were "implemented" and both were tested, and the contradiction never surfaced because no filer in the universe has an amendment carrying a value its original lacks. When a fix to one AD's mechanism does nothing observable, check whether a sibling AD's rule is what actually blocks it — here the supersession machinery was hollow until AD-3 gained rule 1a.
- **A partial unique index plus SQLAlchemy's flush order is a trap: INSERTs go before UPDATEs within one flush.** Retiring an old row (`superseded = true`) and inserting its replacement in one flush violates `UNIQUE ... WHERE NOT superseded` even though the end state is valid, because the index is checked per statement. Flush the retirement first, then insert, then set the back-reference (an FK to the new id). `canonicalize.py`'s `_supersede` is the pattern; anything else that adopts the AD-6 supersession shape on a partially-indexed table inherits it.
- **A dry run with rollback over the real dev DB is the cheapest live verification for a canonicalization change.** `begin_nested()` → canonicalize → inspect → raise-to-rollback, per issuer. It found in one pass what the trimmed golden fixtures cannot see (they carry no amendment that disagrees with an original): under the new tier, 115 facts across CP/OTEX are now sourced from amendments and none changed a figure. It also showed, incidentally, that seven of nine filers on the dev DB were still at `concepts_v9` — the half-degraded-page state — which no test reports.

## Learnings — 2026-09-02 (`otex_capex_sign_error_fy2007_fy2009` — a second AD-3 gap, found live-verifying a Phase 2 catalog row)

- **AD-3's ambiguity check only fires when two candidates DISAGREE — a lone wrong candidate with no competitor sails through untouched.** OTEX's own FY2009 10-K tagged capex with a nonstandard negative sign for FY2007 and FY2009; no later filing ever re-tagged FY2007 (10-Ks carry only two years of comparatives) and FY2009's later positive re-tags sit in AD-3's lower "not originally filed" tier, so neither wrong value ever had a same-tier competitor to flag. FY2008, which happened to get a same-tier competing candidate (a later 10-K's sign-flipped, magnitude-identical comparative), WAS correctly caught as `ambiguous_selection` — proving the detection machinery works exactly as designed for the case it's built for, and exposing that "no candidate disagrees" is not the same claim as "the candidate is right". Same root shape as the AD-3/AD-6 contradiction above (a rule doing exactly what it was built for, on a seam no live filer had exercised) — different mechanism, same lesson: a rule can be fully correct in isolation and still leave a gap only live data surfaces.
- **A concept that is definitionally a magnitude (never negative by what it means, not by any rule) is a distinct kind of mapping-spec fact from a source-tag fallback, and normalizing it fixes a sign disagreement AND a sign-flip "conflict" with one rule.** Added `non_negative: true` at the concept level (not per-source, since the property belongs to what `capex` *is*, not to which tag reports it) and apply `abs(value)` in canonicalize.py BEFORE the ambiguity check, not just at the final write — doing it only at the write would still let a lone wrong-signed candidate through, and doing it only after the ambiguity check would still spuriously flag two sign-flipped-but-identical candidates as an unresolvable conflict. Both symptoms are the same underlying problem; one normalization point fixes both.
- **A bug found in canonical_facts is not automatically a bug visible on the live product — check what actually reads the corrupted years before writing the impact section.** The initial finding assumed the sign error was "currently rendering an inflated FCF" on OTEX's Overview page. It was not: `reverse_dcf_runs` upserts exactly one row per issuer (the current latest resolvable year only), and OTEX's latest year was unaffected. The corruption was real and worth fixing (the data layer's own correctness, and any future feature reading historical capex — Q1.6 itself, which is how this was found), but the live-product impact claim in the first draft was an assumption, not a check; the DoD's "render it" instinct applies to writing the impact section too, not only to shipping the fix.
- **A stale `needs_review` flag left behind by a fix is a one-time data cleanup, not a reason to add auto-resolution logic to the pipeline.** Fixing the sign bug made FY2008's old `ambiguous_selection` row inaccurate (a fresh run under the new mapping version never reaches the ambiguity check for that key any more), but canonicalize.py deliberately never auto-transitions an issue's status anywhere else in the system. Dismissing the one stale row directly, with a resolution note in its `detail`, closes the gap without adding new runtime behavior nothing else needed.

## Learnings — 2026-09-02 (`zts_stale_reverse_dcf_cash_gap` — an unverified EXCLUSION, found live-verifying a second Phase 2 catalog row the same session)

- **`excludes_issuers` is a claim about a specific filer's data and needs the SAME live-verification rigor as adding a fallback — Story 12.3 added the mechanism but skipped that step for the one exclusion it used it for.** ZTS was excluded from a proven-safe cash fallback because it has a nonzero `RestrictedCashCurrent` tag — a reasonable-sounding inference from the tag's NAME plus a red flag, never actually checked against ZTS's own overlap-year values. Checked live: the fallback tag equals ZTS's primary cash tag exactly in both years they overlap, despite the nonzero restricted balance — the exclusion was wrong. This project's DoD already says "never trust that a tag's mere existence means X" for ADDING a source; the same instinct has to apply to REMOVING/excluding one, and hadn't been stated that way before this.
- **A one-row-per-issuer upsert table can hide a total freeze behind a plausible-looking "it just hasn't updated yet."** `reverse_dcf_runs` stores only the current latest RESOLVABLE year, so when `cash_and_equivalents` stopped resolving for ZTS after FY2018, the card silently stayed at FY2017 through every later pipeline run, including two mapping-version bumps in this same session, with nothing anywhere flagging "this hasn't moved in years." The API does expose which fiscal_year the row is from, so it wasn't lying — but nothing surfaced WHY a filer's card was stuck, and the only way this was found was noticing one filer's row looked different from the other eight while checking something unrelated (Q3.3). A future "how stale is each filer's reverse DCF relative to its newest scoreable year" check would have caught this without needing to stumble into it.
- **A golden dataset entry can encode the same unverified assumption as the mapping spec it was written alongside, in the same session, and both need correcting together.** `phase1_golden.yaml`'s ZTS entry asserted `insufficient_data` for the exact same (wrong) reason the mapping spec's `excludes_issuers` comment gave — both written in Story 12.3, both wrong for the same underlying cause. `test_active_companies_match_golden` caught it immediately once the mapping fix made the concept resolve ("golden says insufficient_data but every operand is present"), which is the test doing exactly its job — but the fix wasn't complete until the golden entry was independently hand-verified and replaced, not just deleted.
- **Two real defects surfaced from ONE session verifying two unrelated cheap catalog rows (Q1.6, Q3.3), both live-user-facing, neither previously suspected.** Reinforces the standing case for periodically live-verifying "already shipped and believed fine" surfaces, not just new catalog items — both bugs were sitting in features that had shipped and been marked done weeks/days earlier. (A third followed within the same session — see below.)

## Learnings — 2026-09-02 (`otex_shares_outstanding_scale_error_fy2007_fy2009` — a third defect, found by browser-checking the second fix)

- **A defective filer's first-ever XBRL filing is worth checking for MORE than one defect once it's shown to have one.** OTEX's FY2009 10-K (its first-ever XBRL submission) already had the capex sign bug found and fixed this session; the shares_outstanding scale bug is a SECOND, independent defect in the exact same filing, same failure shape (self-corrected in later filings, no formal amendment), different concept. First-time XBRL filers commonly have several teething defects in their debut filing — once one is confirmed, that filing's other concepts are a reasonable place to look, not a coincidence to dismiss.
- **"Verify the fix didn't break anything" and "browser-check the feature" found a THIRD, unrelated bug neither was looking for.** This finding came from spot-checking that OTEX's one remaining `ambiguous_selection` flag wasn't the just-fixed capex issue resurfacing. It wasn't — but looking at it at all surfaced a second, more serious defect. The instinct to check an adjacent flag "while I'm here" earned its keep a third time in one session.
- **Not every same-shaped bug gets the same-shaped fix.** The capex sign bug was fixed with a concept-level `non_negative: true` flag — safe because `abs()` is unconditionally correct for a magnitude concept, no filer-specific knowledge required. The shares_outstanding scale bug looks identical in failure shape (lone-candidate blind spot, same defective filing, self-corrected later with no amendment) but does NOT admit the same kind of general fix — there's no safe, filer-agnostic rule for "which of two candidates differing by 1000x is correct." Needed a new, narrower mechanism (`excludes_accessions`, keyed to the one specific bad filing) instead. When two bugs share a root-cause shape, that's a reason to look for a shared fix, not a reason to assume one exists.
- **A live "before → after" classification flip is worth hand-computing from the formula spec BEFORE calling it a live bug, not after.** Recomputed Altman's Z-Score for OTEX FY2009 by hand from `altman_v1.yaml` against the actual stored operands, both with the wrong share count and the corrected one — the wrong-share computation reproduced the exact stored 0.926726 to six decimals before any code changed, which is what turned "a data-quality flag exists" into "this is currently showing the wrong classification to anyone who looks." Skipping that hand-computation and asking for the fix on the strength of the ambiguity flag alone would have been the same shortcut this project's DoD keeps warning against — an unverified number treated as a finding.

## Learnings — 2026-09-08 (Epic 13 decomposition — decomposition as an audit)

- **Decomposing an epic is an AUDIT of the existing system, not paperwork.** Writing Story 13.1's acceptance criteria honestly — asking "where do these new rows actually land?" rather than "what will we build?" — is what found that `canonicalize.py`'s candidate grouping keys on `(canonical_concept, period_end.year)` and never reads `rf.dimensions`, while `us-gaap:Revenues`, `CostOfGoodsAndServicesSold`, `OperatingIncomeLoss` and `PaymentsToAcquirePropertyPlantAndEquipment` are all mapped canonical sources **and** all tagged per-segment by CPB. A spike would not have found it: a spike asks whether the new data is *reachable*, never what happens to the *existing* data once it arrives. Same shape as "drawing the system found a real dead-code gap" (`run_validation`, 2026-07-29) — the artifact is a byproduct; tracing the system to produce it is the value. **Budget decomposition time as verification time, and read the code the new stories will touch rather than planning from the findings alone.** [Source: `engineering-findings.yaml#dimensioned_facts_would_contaminate_consolidated_canonical_facts`]
- **A HALF-ANTICIPATED architecture is more dangerous than an unanticipated one, because it reads as finished.** `raw_facts.dimensions` (JSONB) and `source = 'inline_xbrl'` exist in the schema, AD-4 declares the Inline XBRL path, and AD-3 rule (2) says "least-dimensioned/most-specific member" — every surface says dimensions are handled, and nothing populates, reads or implements any of it. **Before building on a declared mechanism, check whether anything *executes* it.** Instance 6 of the conformance rule (2026-08-13), which it extends from prose to unexercised code.
- **`ARCHITECTURE-SPINE.md` is the thing to grep when a new capability touches ingestion or canonicalization** — it holds AD-1…AD-21 with the actual rule text, and the ADs are load-bearing on seams that no live data currently exercises. `epics.md`'s "Additional Requirements" section paraphrases them and is NOT the source of truth; the paraphrase of AD-4 there omits nothing important, but the paraphrase is what a planning session naturally reads first.

## Learnings — 2026-09-11 (Story 13.3 — member-aware mapping)

- **A month/day fiscal-year-end tolerance is the wrong instrument for an INSTANT fact.** `_matches_fiscal_year_end`'s ±10-day window is correct for durations and silently wrong for balances: a 52/53-week filer's OPENING balance is dated one day after the prior close, so it falls in the prior calendar-year bucket and competes with that year's real annual figure. Member balances must match an EXACT fiscal-year-end date drawn from an original annual filing (`_issuer_fye_dates`); event-dated facts such as an acquisition opt out through the spec's `period_policy`, never by inferring the distinction from a tag name. Same family as the quarterly-footnote and opening-balance traps already recorded for the undimensioned path — a third shape of "two facts that look annual and are not". [Source: `canonicalize.py`, commit `b121f88`]
- **Where a guard and a lookup share a loop, their ORDER is load-bearing.** AD-3 rule 0 sat AFTER the `SOURCE_TO_CANONICAL` lookup, so a concept mapped ONLY as a dimensioned rule was discarded on the undimensioned miss before the guard could collect it: the mapping resolved perfectly in unit tests and wrote ZERO rows. A unit test over a lookup structurally cannot catch this; only a test asserting rows LAND can. Whenever a new selection path is added beside an old one, write the end-to-end assertion first. [Source: `test_member_canonicalization.py`, commit `a30d0bf`]

## Learnings — 2026-09-17 (Story 13.3 close-out: live run, two Codex rounds, history rewrite)

- **A spec is frozen the moment ANY database stamps its mapping_version, merged or not.** An in-place amendment of an unmerged `us-gaap_v13` was argued safe because "v14 never shipped". Once Codex restored the original, the local dev DB held six `concepts_v14` rows that no spec could reproduce. Always bump. [Source: `engineering-findings.yaml#story_13_3_multi_axis_member_identity_verified`]
- **A dedup is not a retraction.** Every data-quality writer is idempotent, but none can ever resolve or delete an issue, and issues carry no `mapping_version`. A fix that removes a warning's cause therefore stops NEW copies without clearing stored ones. Decide "what unsays this" when a diagnostic writer is built. [Source: `engineering-findings.yaml#story_13_3_data_quality_issues_are_write_only`]
- **Read the metadata that states a mechanism before inferring it from the numbers' shape.** 22 ZTS share-count conflicts were written up as an as-of-date mismatch because 501,900,000 "didn't look rounded". Their XBRL `decimals="-5"` said otherwise.
- **An unmapped-X guard needs three states, not two:** mapped, unknown, and known-and-deliberately-excluded. Without the third, a recorded mapping decision becomes a permanent nightly warning.
- **A history rewrite invalidates every commit id cited anywhere,** in messages and in files. Remap them in the same pass (`git filter-branch`'s `map`), keep both dates (`filter-branch` preserves committer dates; a plain rebase does not), and pin the force-push lease to the exact remote id.
- **A concept name is a CLAIM about every row in it, and the axis does not enforce it.**
  `IndefiniteLivedIntangibleAssetsByMajorClassAxis` carries every indefinite-lived
  class, so `brand_intangible_carrying_value` quietly collected ZTS's in-process R&D
  and product rights (8 rows each) while the SAME spec excluded customer and lease
  intangibles as "a different asset class". Two exclusions and three inclusions could
  not both be right. When a mapping admits members by axis, check what else that axis
  carries for each filer — and when two entries in one spec imply different readings
  of a concept, that is the finding.
  [Source: `engineering-findings.yaml#story_13_3_zts_non_brand_intangibles_land_as_brand_value`]
- **Deleting a mapping turns a decision into a nightly warning — exclusions need to be
  DATA.** An unmapped-X guard needs three states (mapped / unknown / known-and-excluded);
  without the third, removing a member makes it unknown and the guard flags it forever.
  `us-gaap_v15`'s `excluded_members` is that third state: it never resolves, never
  flags, is rejected at load if it carries no reason or is also mapped, and is scoped
  per filer so the same member at an unverified filer is still flagged.
- **The latent instance is worth the same grep as the live one.** ZTS's leak was live;
  QSR's franchise rights and agreements were the identical defect one filing from
  landing (both tagged finite-lived only today). The `compactAmount` lesson in reverse —
  there the documented case was safe and its undocumented sibling was live.
- **"Backend unreachable" can mean another app owns the port.** Before assuming this project's server died, check `lsof -iTCP:<port>` and that process's working directory. Port 8000 is often Lawrence's riskpulse dev server; render ThesisTrace on a spare port via `NEXT_PUBLIC_API_BASE_URL`.

## Learnings — 2026-09-20 (Story 13.3 merge; the workflow and permission fixes)

- **A safety check belongs beside the destructive operation, not in the runner that usually
  calls it.** `make test`'s guard compared the two DSNs as TEXT, so
  `.../thesistrace?sslmode=disable` beside `DATABASE_URL=.../thesistrace` passed and started a
  full run against the dev store — it survived only because asyncpg rejects that parameter.
  Two faults, one shape: the check was at the wrong ALTITUDE (a direct `pytest` never reaches a
  make target) and compared the wrong THING (a query string, a spelled-out default port, other
  credentials or another driver prefix all change the text and address one database). It now
  lives in `backend/tests/conftest.py` beside the `drop_all` and compares (host, port,
  database). Generalise: a guard protects the callers it sits in front of, and `drop_all` does
  not tolerate an approximate comparison. [Source: `tests/test_conftest_guard.py`]
- **Exempting CI from a guard means the guard never runs where it runs most.** That check
  failed CI immediately, correctly: `ci.yml` pointed `DATABASE_URL` and `TEST_DATABASE_URL` at
  one database. A `CI=true` branch or an `ALLOW_SHARED_TEST_DB` opt-out was the smaller change
  and was rejected — it leaves the guard unexercised on every push and lets the two
  environments disagree about what a legal configuration is (the ambient-environment trap
  already recorded for `Settings`). CI got its own migration database instead: one step, and
  the invariant has no bypass to misuse.
- **Splitting a story drops the constraints its parent stated once.** Three of five review
  findings on the Epic 13 re-cut were exactly this: AD-1's write-path requirement, the
  "confirm the fixture can exercise it BEFORE writing an entry" rule, and the defect-closure
  gate each appeared once in the old 13.4/13.6/13.8 and were inherited by none of the
  children. The new stories were individually sound and collectively weaker. **When splitting,
  diff the old ACs against the UNION of the new ones** — the split triggers in `CLAUDE.md` say
  when to cut, not what must survive the cut.

## Learnings — 2026-10-07 (Story 13.4a's Codex round: vacuous tests, self-referential validators)

- **A VACUOUS TEST PASSES A MUTATION AUDIT.** Story 13.4a round 1 mutation-verified its unit tests properly, and the one test meant to prove the resolver reachable against real stored data queried `canonical_member_facts` **without seeding it** — empty result, empty failure list, pass. No mutation of the resolver can fail a loop that never executes, so the audit reported a clean sweep over a suite with a hole in it, and the fix applied after that run (a wiring test) closed a different hole, which made the whole thing feel thoroughly checked. Its docstring even excused the emptiness ("Empty is a pass here only in the sense that..."), which is the tell: a test that needs its own disclaimer is asserting nothing. **Assert the row COUNT before asserting anything about the rows**, so an empty fixture fails instead of passing. Generalise: a mutation audit proves a test discriminates only if that test's assertion actually runs. Same family as DoD rule 6 ("an entry a fixture cannot reproduce pins an outcome while asserting nothing") — one level down, because here the fixture did not exist at all.
- **A VALIDATOR THAT ONLY COMPARES DECLARATIONS TO EACH OTHER CANNOT CATCH A CONSISTENT MISTAKE.** Four of `_check_brand_identity`'s five load-time rejections checked the spec against itself, so one typo repeated in BOTH `brand_axis` and `segment_brand_members.axis` satisfied every one of them while every row resolved to `insufficient_data` — an inert declaration inside the mechanism added to prevent inert declarations (instance 4 of the conformance rule in Epic 13 alone, after `excluded_members` shipped three unreachable exclusions for the same reason). The check that bites derives the legal axis set from `DIMENSIONED_RULES`: something the pipeline actually reads. **When adding a validator, ask what it compares against. If the answer is "another thing in the same file", it will pass a coherent error.** [Source: `engineering-findings.yaml#story_13_4a_codex_round_found_four_acs_unmet`]
- **A PR DIFF IS NOT WHAT A MERGE DOES, and the gap grows with the branch's age.** GitHub shows `base...head` against the merge base; a merge applies `head` over current `main`. PR #140's diff listed two files; merging it would have deleted `us-gaap_v17.yaml`, `brand_identity.py`, `test_brand_identity.py`, three migrations, the `Makefile` and 81 lines of `CLAUDE.md` — reverting six merged PRs — because its base was three weeks old. This is the direction-of-diff hazard `CLAUDE.md`'s git workflow already documents, arriving through the PR UI rather than through a shared checkout. **Run `git diff --numstat origin/main origin/<branch>` before merging anything whose base is more than a few days old**, and test-merge locally when in doubt (that is how #139 was cleared and #140 was caught). Corollary, also hit this session: squash-merging a branch that a second branch was cut from rewrites the second one's merge base, so expect a conflict even where the content on both sides is byte-identical.
- **Stale-PR cost tracks what the branch TOUCHES, not how old it is.** #139 (a test file nothing else had edited since Story 1.1) stayed cleanly mergeable for three weeks; #140 (`engineering-findings.yaml`, which every story appends to) was unmergeable within days. Triage an open-PR queue by contended files first.

## Learnings — 2026-10-08 (Story 13.4b, the BMad upgrade, the permission audit)

- **A finding's own scope is a claim, and it needs the same count as any other.** `story_13_3_member_exclusions_are_not_axis_scoped` named three inert exclusions (QSR's); one query against the dev store's Inline-XBRL `raw_facts` showed seven of nine, across all three filers. Nobody had counted — the finding was written from the example that surfaced it. Before scoping a story from a finding, re-derive its numbers from the data. [Source: `engineering-findings.yaml#story_13_3_member_exclusions_are_not_axis_scoped`]
- **An empty result from a wrong call reads exactly like "no issues".** The 13.4b DoD check hit `/companies/…` without the `/api` prefix, got a 404, and the script printed "0 data-quality items" for all three filers. Caught only because a clean zero looked suspicious. Assert the field EXISTS before reading its emptiness, and pair every expected zero with a positive control (SHOP's 18 open issues). Same family as the 2026-10-07 vacuous-test lesson, one level up: there the fixture was empty, here the request never reached the data.
- **Measure on the full data before writing a conclusion into a rule.** The first permission-prompt analysis truncated each command to 150 characters and concluded chain length "did not matter" (50% vs 53%); on full commands it is 92% vs 49%. The wrong version was already in a draft of `CLAUDE.md`. A quick script is fine for finding a pattern; the number that becomes a rule comes from the re-runnable tool (`make permissions-audit`), not the scratch pass.

## Learnings — 2026-12-01 (Ops 10-12, the pre-review checks)

- **A lesson written as prose recurred; build it into the script.** The 2026-10-08 entry above
  ("an empty result from a wrong call reads exactly like 'no issues'") happened again. Ops 12's
  sweep read `lenses` where the API returns `explanations` and printed "component sentences
  claiming 'met': 0" over 0 explanations. Reading the entry had not prevented it. What would
  have prevented it is a guard in the script itself. **Every verification script exits nonzero
  when it reads none of the rows it exists to check.** `scripts/check_explanation_wording.py`
  is the pattern: it fails unless it read at least one Altman or Beneish explanation. Read
  fields by key (`body["explanations"]`), never with `.get(…, [])`, so a wrong name raises
  instead of returning an empty list.

## Learnings — 2026-12-01 (Ops 13-14, breakdown rows show the arithmetic)

- **A check that fails by crashing hasn't caught anything.** Ops 13's sweep "caught" probe P7
  only by raising on `Decimal(None)`, and Codex round 2 found the same thing with
  `Decimal("WRONG")`: a nonzero exit with no verdict. A probe counts as caught only when the
  check prints a named FAIL line for it. The fix that closed both was to stop parsing what the
  system under test returns: `scripts/check_component_arithmetic.py` derives the exact expected
  display string itself and compares strings, so a malformed value is reported, not raised.
  Same family as the entry above, one level further: there an empty read passed, here a crash
  looked like a catch. [Source: PR #177, Codex rounds 1-2]
- **An acceptance criterion can be the bug.** Ops 14's AC 4 said to print a legacy row's stored
  `value` under "Adds". The code followed it exactly, and Codex flagged it as blocking: `value`
  is Altman's weighted term but Beneish's raw index, so every Beneish row would have shown a
  wrong contribution until the production rescore. The AC was written against dev, where only
  8 rows were affected, not production, where every row was. **Check your own ACs against what
  the data means per model, and against production's state at deploy time, not just dev's.**
  [Source: PR #178, Codex round 1, F1]

## Learnings — 2026-12-01 (the production outage; Ops 16)

- **Production's shape.** Frontend: Vercel, deploys on every merge. Backend: Render, free plan,
  created in the dashboard (NOT from `render.yaml`, so a `render.yaml` change does nothing
  until the dashboard matches it). Database: Supabase, session pooler, port 5432. The nightly
  pipeline is GitHub Actions (`pipeline.yml`, 10:23 UTC) with its OWN `DATABASE_URL` secret.
  The production URL therefore lives in three places: Render, that secret, and `.env`'s parts.
- **Deploy order for a PR with a migration: backend first, schema before code.** Since Ops 16
  Render's start command runs `alembic upgrade head` before uvicorn (pre-deploy is paid-only),
  so a deploy migrates itself; `make prod-check` confirms "up to date". Before Ops 16, #177
  went live without its columns and every company page 500'd while `/health` stayed 200.
  A frontend that reads new API fields merges only after its backend is live: Vercel shipped
  #178 hours ahead of #177's API, and Piotroski rendered as an all-dash formula table.
- **Touch the production DB only through `make prod-*`** (`scripts/prod_db.py`). It builds the
  URL from `SUPABASE_PROJECT_REF` + `SUPABASE_DB_PASSWORD`, escapes the password, validates the
  ref, and masks every printed line. `.env`'s `DATABASE_URL` is dev (localhost): a bare
  `alembic`, or any `!` command in a Claude session, reaches dev, silently. A hand-built URL
  put the password in the project-ref slot and took production fully down; tracebacks pasted
  into chat exposed credentials; three resets. After a reset: `make prod-url` into Render, and
  `make prod-github-secret YES=1` for the pipeline. **Never ask Lawrence to hand-edit a DSN, or
  to paste output that may contain one.** [Source: `deploy_order_not_enforced`; Ops 16]
- **After changing Render's Start Command, use "Manual Deploy → Deploy latest commit", not
  "Save, rebuild, and deploy".** The rebuild redeploys the commit already live: Ops 16's new
  command ran against the pre-#180 alembic.ini and failed (`Path doesn't exist:
  db/migrations`). Render kept the old version serving, so migrate-on-start failed safe, as
  designed. [Source: Ops 16, AC 8]
- **Two errors from the same 500 page meant different things.** `ProgrammingError` = connected,
  schema behind. asyncpg `InternalServerError` "tenant/user not found" = never logged in. Read
  the error type before choosing a fix.

## Learnings — 2026-12-03

- **A count proves how many facts were stored, not which ones.** 13.6b's absence check matched
  the stored dimensioned facts to a literal count, and swapping one fact for a different one
  kept the count and passed. The fix compares each fact's contents against an independent
  reader. When a check counts rows to prove something was stored, ask whether a substitution
  would also pass. [Source: PR #198, Codex F3, commit 35fa981]

## Learnings — 2026-12-04

- **A new line can break an existing audit case without touching it.** The guard scripts
  (`scripts/verify_*_guards.py`) locate each mutation by a text anchor that must occur once
  in its file. 13.7a's new `assert_cited` repeated `    assert not wrong, f`, so the golden
  audit's `stored_comparison_off` case refused to run and a full rerun was lost. Before
  adding code to a file an audit mutates, grep that script for anchors your new lines
  would duplicate. [Source: PR #200, the golden audit, 2026-12-03]

## Learnings — 2026-12-05

- **A check on a value that never changes passes, and so does its mutation, for the wrong
  reason.** In 13.8a, the check that segment members don't leak into the scores read `member`
  from score provenance, but the API always sets that field to null. The check could never
  fail, and the mutation meant to break it also passed. Before relying on a check, confirm the
  field it reads can actually take the bad value. The fix read the stored source instead
  (`scripts/check_consolidated_sources.py`). [Source: PR #202, Codex F3]

## Learnings — 2026-12-06

- **Production applies a reviewed snapshot, never a second live fetch.** When a backfill uses
  external data, dev saves exactly what it fetched to a committed file, and production applies
  that file. Production then receives the values verified on dev, makes no external request of
  its own, and a test pins that its action never passes the fetch flag.
  [Source: Ops 18a, `backend/ingestion/snapshots/filing_documents.json`, PR #208]
- **Build mockups on real stored data, not made-up values.** The citation mockup, built from
  actual provenance, caught three spec errors before any code: the 40-F filer list was wrong
  (OTEX, QSR and CP now file 10-Ks), a figure can be cited to a LATER filing's comparative
  column (KO FY2016 → FY2018 10-K), and an EDGAR path built from the accession's filer-agent
  prefix instead of the company CIK points to a folder that doesn't exist.
  [Source: `.mockups/citations/index.html`, issue #207]
- **After a deploy, a fallback can hide a fault as easily as stale data. Call the
  production API directly before you trust it.** Right after the 18b deploy, the live KO
  page showed filing-only cards. That is what a stale Vercel cache produces, and also what
  a snapshot failing behind Supabase's pooler would produce. Only curling
  thesis-trace.onrender.com's three endpoints (all 200, one shared `generation`) told
  the two apart. [Source: PR #209 deploy, 2026-12-06]

## Learnings — 2026-12-06 (Ops 20 deploy)

- **A deployed field is not on the page until that page's cache entry refreshes, and the
  first visit after a deploy refreshes it.** `frontend/app/lib/api.ts` reads every API path
  through Next's data cache (`revalidate: 3600`, stale-while-revalidate), and Vercel keeps
  that cache across deployments. A company page nobody has opened since an earlier deploy
  serves THAT response once, then refreshes in the background. After Ops 20, production
  BCE first rendered the pre-Ops-19 fallback tiles (no $1 bar, no breakdown) while the API
  already served both. A reload showed the new layout. **After every deploy: one GET to
  each `/company/<T>`, then verify. Never read an old layout as a failed deploy** without
  first curling the API (the 18b learning above). On-demand revalidation stays off: a
  purge took every page to a 500 on 2026-11-24. [Source: PR #211 deploy, 2026-12-06]

## Learnings — 2026-12-07 (Ops 21 deploy)

- **A warm-up GET only refreshes an entry that is already an hour old.** Inside its
  3600 s a cached response is FRESH: Next serves it as-is and starts no background refresh.
  Ops 20 deployed at 04:48Z and its pages were warmed; Ops 21 deployed at 06:07Z, and
  AAPL kept rendering the Ops 20 response, with no trend cards, after six visits, while
  its API already served `model_histories`. **After two deploys less than an hour apart,
  expect pages warmed after the first to show it for up to an hour after the second.**
  Check the API, then wait it out; don't purge. Production covers 13 filers; NKE is
  dev-only ("not yet covered"). [Source: Ops 21 deploy, 2026-12-07]
- **Render's zero-downtime deploy shares Supabase's 15-connection session limit with the
  instance it replaces.** The first Ops 21 start failed in `alembic upgrade head` with
  EMAXCONNSESSION. The build had passed and the old deploy stayed live, so `update_failed`
  costs nothing; read `list_events` (nonZeroExit), then ask before reading logs. A retry
  went live. Root cause backlogged as #213 (`prod_db_pool_fills_supabase_session_limit`).
- **`make test` can silently run on the wrong Python.** After the repo moved from
  `~/Desktop` to `~/Documents/projects`, `backend/.venv/bin/pytest` kept a shebang to the
  old path. `uv run pytest` then fell through to pyenv's pytest (Python 3.11, Pydantic
  2.5.3, not the locked 3.12 / 2.13.4), and the suite still passed. The tell is a warning
  path under `~/.pyenv/.../site-packages`. Fix: `uv sync --frozen --reinstall` in
  `backend/`. Worktrees build a fresh venv and are not affected. [Source: 2026-12-07]

## Learnings — 2026-12-07 (Ops 23-24)

- **A check must be able to fail when its claim is false; scope it to the element the
  claim is about.** Three misses in one day, same shape. A page-wide text search passed
  a wrong headline because the right value appeared elsewhere on the page (Codex R1,
  #220). Measuring only the narrowest bar missed bars drawn on unequal tracks (#221). A
  page-wide class search "confirmed" a deploy while the browser still showed the old
  layout. What held up: compare THIS row or card with an independent source, and confirm
  a deploy by its deployment status or by a class only that component uses.
  [Source: PRs #220, #221, 2026-12-07]

## Learnings — 2026-12-07 (Ops 28)

- **A closed `<details>` hides layout bugs from a width sweep.** Chrome lays out folded
  content but never counts it toward page overflow, so a sweep with folds closed reports a
  clean page. #225 (an expanded SignalBreakdown overflowing every filer at 640–760 px)
  appeared only with every fold open. Sweep twice: as loaded, and with all `<details>` open.
- **`break-words` cannot wrap a flex item's text without `min-w-0`.** A flex item's
  `min-width: auto` keeps it at least as wide as its longest word. MSFT's
  `dei:EntityListingParValuePerShare` overflowed 26 px at 320 px although its row already
  had `break-words`; the span needed `min-w-0` too. [Source: PR #226, #225]

## Learnings — 2026-12-08 (Ops 33, Ops 36)

- **An absolute claim ("never", "every", "no float") holds only as far as the narrowest
  layer checked.** Ops 36's README audit confirmed "no floating point for money" in the
  scoring code; the v1.0 accuracy audit (finding 17) reports raw facts pass through
  `float` in the parser before storage. Check an absolute at every layer the value crosses
  (parse → store → compute → display), or narrow the wording to where it was checked.
- **A README audit checks claims, not figures.** 31 claims matched the code and the live
  site while the same pages showed figures the filings contradict (audit findings 1-9).
  Before tagging a release, pair the text audit with a figure-vs-filing check.
- **Synthetic tests built from one fictional filer miss real filer variation.** Both of
  Codex's blocking Ops 33 findings (amendment matched by calendar year, not period end;
  replacement across different measurements) were invisible to tests with one year end and
  one tag. Before writing tests, list how real filings differ (period, tag, unit, form) and
  cover each. [Source: PRs #237, #240]

## Learnings — 2026-12-08 (Ops 37)

- **After a rescore, a page can show the old result while the API serves the new one.**
  The site caches each API response for an hour (`REVALIDATE_SECONDS = 3600`) and serves
  the stale copy while it refreshes in the background. Locally that cache is
  `frontend/.next/dev/cache/fetch-cache`, not `.next/cache`. Clearing the wrong folder cost
  about 20 minutes chasing a fix that was already working. Check the API first, then load
  the page twice (production: CPB showed v1's "6" on the first loads and "6–7" only after
  a refresh).

## Learnings — 2026-12-10 (Ops 42 deploy)

- **"Load twice" is not always enough: a page's data can stay stale for more than a day.**
  After the Ops 42 rescore, /company/CCJ served an overview older than the Ops 37 rescore
  (FY2015 Piotroski "0; Weak", FY2018 Beneish -1.781) on three loads over ~15 minutes,
  while its explanation call had already refreshed to -2.35 on the same page. The API
  had slept in that gap (the next overview GET took 43 s, then 2 s). It went fresh only
  after a GET woke the API and two more page loads. Not yet proven: why the earlier
  background refresh of the overview did not land. **After a rescore: GET the API's
  `/companies/<T>/overview` first, then load the page twice, and read the chart and the
  versions list, not only the explanation text.** [Source: Ops 42 T8, 2026-12-10]
- **A mapping-version bump must rebuild every table stamped with it, not only canonical
  facts.** `brand_figures` and `segment_payloads` carry `mapping_version` and are served
  only for the current one, so after `concepts_v22` + recanonicalize, dev's QSR Acquired
  Brands fell back to "Nobody has reviewed this company's filings", which is false, until
  `make brands` / `make segments` ran. **Production order after a mapping bump:
  prod-recanonicalize, prod-brands, prod-segments, prod-rescore, prod-reverse-dcf.** When
  adding a table stamped with the mapping version, add its `prod-*` rebuild too, and in
  the dev check render a company that HAS that data (QSR, CPB, ZTS for brands), not only
  the story's subject. [Source: Ops 43 review round 1, 2026-12-10]
- **With no migration, run a mapping bump's data steps BEFORE the deploy, and save a copy of
  the site before each step.** The new code reads every canonical figure under the new mapping
  version, so deploying first would have left all 13 pages without fundamentals and citations
  until prod-recanonicalize finished. The data steps only ADD new-version rows (supersede
  lookups are scoped to one mapping version), so the live code keeps serving the old version
  while they run. Order used for Ops 43: prod-recanonicalize → prod-brands → prod-segments →
  deploy → prod-rescore → prod-reverse-dcf. Saving all 13 API overviews before each step
  separated the effects: deploy = version label only, rescore = Suncor's caveats plus
  same-value citations, reverse DCF = one message. A story WITH a migration may need the
  deploy first; check before reusing this order. [Source: Ops 43 T8, 2026-12-10]

## Learnings — 2026-12-12 (Ops 47)

- **Every production run ends with `make prod-warm`, after `make prod-reverse-dcf`.** It
  supersedes "GET the overview, then load the page twice" above. Inside the data cache's
  hour no visit refreshes an entry, and the frontend deploys on merge, BEFORE the data
  steps, so its build refills every page from pre-run data. prod-warm marks every cached
  read stale (Next 16 `revalidateTag("api", "max")`, which keeps serving the old copy and
  never purges), reloads each page, and compares the page's read stamp (a digest of each
  API response it rendered from) with the API. It fails naming the stale read. The nightly
  pipeline runs it too, once the `REFRESH_SECRET` secret exists. **Never `expire: 0` or
  the one-argument form:** those delete, and a delete while the API slept took every page
  to a 500. [Source: Ops 47, #255]
- **Render the pages a change reaches, not only the ones its tests cover.** Ops 37's tests
  checked the comparison's grouping key, the what-changed text and the verdict logic, but
  Codex found the comparison's visible cell, the methodology worked example and cached
  older API payloads all still wrong. List every page that prints the changed field
  (grep the field name in `frontend/app`) and open each one.
- **`make rescore` only reaches years that have a prior year.** A run stored for a year that
  stopped qualifying stays current indefinitely: the seven "0, Weak" first years were
  four-month-old v1 runs. A spec change needs a check that every current run is on the
  new version, not just that the loop finished. [Source: PR #252, #241]

## Learnings — 2026-12-09 (Ops 41)

- **A mapping flag protects only the readers that ask for it.** `like_for_like: false` on
  Suncor's inventory cost reached scoring through `load_facts`, but the fundamentals
  engine read the same canonical fact directly and subtracted it into gross profit from
  Story 10.4 (2026-08-27) on, and that story's live check recorded the wrong figure as
  correct. When a
  new feature reads a canonical concept, grep the mapping spec for that concept's
  `like_for_like`/`note` and route through `scoring.facts.source_mismatches`.
  [Source: PR for #246]

## Learnings — 2026-12-09 (Ops 42)

- **A validation that once passed for a filer is not evidence about every later year.**
  beneish_v1's gross-margin caveat accepted any year's gross profit, so QSR's
  2012-2014 Burger King filings silently validated its 2017-2020 franchisor margins.
  Decide comparability for the exact years a ratio compares. [Source: PR for #247]
- **Preferring a filed figure can make NEW years computable, not just change old ones.**
  Filed gross profit with unmapped cogs turned seven empty Beneish years into scores,
  one of them a flag. Diff every current run against a pre-rescore snapshot (including
  the null ones), not just the years the story names. [Source: PR for #247]
- **Commit before running a mutation script that restores with `git checkout`.** It
  restores the COMMITTED file, so an uncommitted edit to the same file is silently lost
  at the first mutation; Ops 42 lost one that way and found it only because the next
  mutation's target text was missing. [Source: PR for #247]

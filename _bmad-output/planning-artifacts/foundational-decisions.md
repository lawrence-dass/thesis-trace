# ThesisTrace — Foundational Decisions

**Date:** 2026-07-17
**Status:** Locked (revisit only via explicit correct-course)
**Input:** LedgerLens/Fundalens consolidation review (`_bmad-output/planning-artifacts/ledgerlens-fundalens-consolidation-review.md`, copied into the repo 2026-07-20 from its original location outside version control)

## D1 — Product name: ThesisTrace

One consolidated evidence-backed equity intelligence platform, replacing the separate LedgerLens and Fundalens concepts. The name encodes the product promise: every investment thesis traceable to evidence.

## D2 — Primary user

**The diligence-driven retail investor** — someone practicing value and/or growth investing who wants to understand a company to the core, run the cost-benefit analysis, and evaluate all material risks *before* committing capital.

- **User zero is Lawrence himself** — the product must be genuinely used for real investment research, not just demoed.
- **Secondary audience (≈20% weighting):** technical evaluators / hiring managers in the financial-engineering space. Served by building the primary product well and documenting the engineering legibly — never by adding features the primary user doesn't need.

## D3 — Phase 1 success definition

Phase 1 has "worked" when **both** hold:

1. **Correctness:** every deterministic score (Piotroski, Altman, Beneish, Sloan) for the Phase 1 company universe matches a hand-verified or published golden dataset, enforced by regression tests.
2. **Real use:** ThesisTrace informs at least one real investment decision by user zero.

**Status (2026-09-10). BOTH CLOSED — Phase 1 has met its success definition.**

D3.1 **closed** 2026-07-29, reopened and re-closed 2026-08-04 when D8 grew the universe to 7 — a
claim about the universe reopens when the universe grows.

D3.2 **closed 2026-09-10** by the CPB decision packet (`decision-packets/2026-09-01-CPB.md`,
section 6), open since Phase 1 until then. The verdict is **yes, and it reversed the decision**:
section 1 recorded an intent to BUY with real capital, written before the product was opened, and the
position was not initiated. Two figures drove it — the reverse DCF's implied **14.9%/yr** growth
against **7.3%/yr** achieved (with both post-acquisition years coming in *below* the long-run
average, checked year by year), and a leverage picture still deteriorating (`leverage_decreasing`
failing FY2024 and FY2025, `x4_market_value_equity` 0.988 → 0.731 → 0.526, Z-Score 2.624 → 1.850).

**Three things worth carrying forward, because the packet is evidence and not just a checkbox:**

1. Epics 5-9 were planned, and Epic 5 shipped, on top of a Phase 1 that had not met its own
   success definition. That was true for five weeks and is now resolved, not retroactively excused.
2. The product changed the decision **despite failing to answer Question 1**, the question Lawrence
   cared most about. The two figures that moved him came from questions he ranked lower — an
   argument against pruning "secondary" surfaces on the assumption the headline question is what
   earns the product its keep.
3. The same packet's largest research failure selected **Epic 13** (acquisition performance), so
   D3.2 and D9's gate closed together exactly as this section predicted they would.

## D4 — End-state posture: portfolio-complete, startup-optional architecture

- **Governing exit criterion:** a polished, hosted, well-engineered tool that is genuinely used and can be shown. No payments, subscriptions, or growth features planned.
- **Architectural constraint:** designs must not foreclose a future B2C pivot — keep multi-user extensibility, clean auth seams, and a cost model that could scale. Do **not** build auth, multi-tenancy, or billing early; just avoid decisions that make them expensive later.

## D5 — Lens sequencing (not lens cutting)

All four lenses — **Value, Growth, Quality/Health, Integrity & Evidence** — ship in the finished product. Sequencing:

- **Phase 1:** Integrity + Quality/Health lenses (Piotroski, Altman, Beneish, Sloan — fully mechanical from XBRL), with field-level provenance.
- **Phase 2:** Value lens (DCF, reverse DCF, Graham Number, yields, multiples) and Growth lens join; first portfolio-complete release includes all four lenses. *(Re-timed by **D13**, 2026-12-07: v1.0 is portfolio-complete with the reverse DCF as its only Value piece and no Growth lens. The four-lens end state stands.)*
- Rationale: the core assumption to validate first is *deterministic forensic scores computed from raw XBRL with provenance are achievable and trustworthy*. Valuation modeling is judgment-heavy and belongs after that foundation exists.

## Standing constraints carried forward from the consolidation review

- **Deterministic/LLM boundary (inviolable):** deterministic services compute every number, score, threshold, and verdict input. LLMs explain completed calculations, summarize risk-factor changes, extract qualitative signals, and answer filing Q&A — always cited, never canonical. The Fundalens LLM-generated 0–100 health score is **permanently rejected**, not deferred.
- **Stack:** Next.js/TypeScript + FastAPI/Python + Supabase Postgres (+ pgvector for first RAG). No MongoDB, Qdrant, DynamoDB, or multiple data providers before an end-to-end product exists.
  - **Exception (added 2026-07-19, via architecture spine `architecture-ThesisTrace-2026-07-19`):** Tiingo (free tier) is added in Phase 1 as a single, narrowly-scoped market-price data source — solely to supply the closing price needed for Altman Z-Score's market-value-of-equity term, which EDGAR structurally cannot provide (EDGAR gives book equity and shares outstanding, not market price). This is not the redundant multi-provider complexity the rule was written to block — Tiingo fills a gap, it doesn't duplicate a source EDGAR already covers for anything else. No other new data provider is introduced.
- **Universe:** Phase 1 = 3–5 cross-listed Canadian companies **that file US-GAAP 10-Ks on EDGAR** — **validated 2026-07-17**, see below.

## D6 — Phase 1 company universe (validated against live EDGAR data, 2026-07-17)

Checked every major cross-listed Canadian ticker against `data.sec.gov` for annual filing form, XBRL taxonomy, and history depth. Most large cross-listed Canadians (CNI, Suncor, TC Energy, BCE, Nutrien, Cameco, Thomson Reuters, CGI, Stantec, Barrick, Lightspeed, BRP) file **40-F under `ifrs-full`** and are excluded — they would break the Piotroski/Altman/Beneish/Sloan formulas as specified.

**Selected universe (4 companies, all 10-K / `us-gaap`, non-financial sector):**

| Ticker | Company | 10-K history | Note |
|---|---|---|---|
| CP | Canadian Pacific Kansas City | 11 years (since 2016) | Clean, deepest history, no caveats |
| QSR | Restaurant Brands International | 8 years (since 2019) | Clean |
| OTEX | Open Text | 24 years (since 2002) | Longest history — best base for golden-dataset regression testing |
| SHOP | Shopify | **4 fiscal years of clean US-GAAP data (FY2022–FY2025)**, not just 2 10-Ks | Included for brand recognition / demo value (serves the 20% secondary goal). Corrected 2026-07-17: comparative financials in its 10-Ks reach back to FY2022, giving 3 separate year-over-year computation periods — enough for full Piotroski/Altman/Beneish/Sloan point-in-time scoring. The real (narrower) limitation is **long historical trend charts** (a decade-plus view like OTEX's), not core score computation — and that's a Phase 2 Growth-lens concern, not a Phase 1 blocker |

**Considered and excluded:**
- **WCN (Waste Connections):** clean 10-K/us-gaap data, but re-domesticated to Delaware in 2016 — no longer meaningfully "Canadian," would undercut the differentiation narrative.
- **ENB (Enbridge):** clean 10-K/us-gaap data, optional 5th/backup if sector diversity wanted, but pipeline/infrastructure sector is capital-intensive enough that Altman Z-Score runs structurally low (calibrated on manufacturers) — would need explicit UI caveat, not a blocker.
- All IFRS 40-F filers (see above) — wrong taxonomy for the deterministic formulas as specified.

## D7 — Charting library and LLM orchestration tooling

**TradingView widgets: excluded.** A prior portfolio project (`equipulse`, at `/Users/lawrence/Documents/projects/portfolio_projects/equipulse`) already uses TradingView script-embed widgets for a public price/candlestick dashboard. TradingView widgets render off-the-shelf ticker charts, not custom visualizations over ThesisTrace's own computed data (Piotroski subscores, Altman Z components, accrual trends, provenance-tagged statement lines) — wrong fit, and would duplicate an existing portfolio piece. ThesisTrace's charts will be built directly (e.g., Recharts/visx) over its own data. If a simple price-context strip is ever wanted, it does not require the TradingView widget suite.

**LangChain: not used.** **LangGraph: adopted**, specifically for the Phase 2 filing-aware Q&A / RAG feature — not as a wrapper around Phase 1's score-explanation feature.

- **Phase 1 (score explanation):** plain, direct LLM API wrapper. Inputs are fixed, already-computed structured facts (scores + their source filing lines) — the task is narration with citations, not search. No branching or looping need, so no LangGraph here, permanently (not a stepping stone to later "upgrade").
- **Phase 2 (filing Q&A / RAG):** LangGraph, from that feature's first implementation. Justified by a genuine stateful/conditional flow: draft an answer from retrieved chunks, verify each claim is actually supported by the cited passage, re-retrieve or flag low-confidence if not (self-verifying citation loop). This ties directly to the product's Integrity-lens promise rather than being a decorative framework choice, and doubles as a deliberate learning goal for the 20% engineer-showcase weighting (D2) — motivation acknowledged and accepted as legitimate.
- **Guardrail:** LangGraph orchestration is confined to the explain/retrieve/cite/Q&A surface. It never computes or touches a canonical score — the deterministic/LLM boundary (see Standing Constraints) still holds.

## D8 — IFRS / 40-F support: Canada-first (supersedes D6's blanket IFRS exclusion, 2026-07-29)

**Decision.** ThesisTrace is **Canada-first**, expanding to the US market later. That requires
supporting Canadian MJDS filers who report under IFRS on Form 40-F. D6's blanket exclusion of
IFRS filers is **narrowed, not kept**.

> **Posture superseded 2026-08-27 by D11** — the universe now follows the researcher
> (US-primary in practice). Everything technical below — 40-F/`ifrs-full` support, the derived
> concepts, the rollout — stands unchanged as retained capability, and all filers added under
> D8 remain in the universe.

**Why D6 was only partly right.** D6 excluded 40-F/`ifrs-full` filers on the grounds they
"would break the Piotroski/Altman/Beneish/Sloan formulas." Verified live against
`data.sec.gov` on 2026-07-29, that reasoning does not hold in general:

| Filer | Taxonomy | Concepts tagged | Coverage | Models resolvable |
|---|---|---|---|---|
| BCE | `ifrs-full` | 288 | FY2017–2025 | 3 of 4 (no by-function SG&A) |
| Cameco | `ifrs-full` | 250 | FY2017–2025 | **4 of 4, all from directly-filed tags** |
| Suncor | `ifrs-full` | 234 | FY2017–2025 | 2 of 4 (no SG&A, no tagged retained earnings) |

IFRS filings are **not less comprehensive** — 234–288 tagged concepts is dense disclosure.

**What D6 got right, restated correctly.** Coverage varies **per filer, not per taxonomy**, and
for a reason intrinsic to IFRS *presentation* rather than tagging quality: IAS 1 permits
expenses **by nature** (raw materials, employee benefits, energy) instead of **by function**
(COGS, SG&A). A by-nature filer has no SG&A line to tag at all, so Beneish's SGAI is
unresolvable. That is the same shape as CP's missing COGS under `us-gaap`, and is handled
identically — `insufficient_data`, never a substitute or a guess.

**Consequences.**

1. Supported regimes are declared as data in `backend/canonicalization/taxonomies.py`:
   10-K/`us-gaap` and 40-F/`ifrs-full`. Adding a regime is a data change there plus its
   `MappingRule`s — scoring, the formula engine, the read API and the frontend consume
   canonical concepts and are already taxonomy-blind.
2. History is **shallower** for IFRS filers: EDGAR XBRL for 40-F filers begins ~FY2017, so
   ~9 fiscal years versus OTEX's 24 under `us-gaap`. Fine for point-in-time scoring (needs two
   consecutive years) but a real constraint on the Phase-2 Growth lens's long-trend promise.
3. Three canonical concepts must be **derived** rather than read for IFRS filers:
   `total_liabilities` (= EquityAndLiabilities − Equity), `gross_profit`
   (= Revenue − CostOfSales), and `ebit`. **`ebit` is a judgment, not arithmetic** — IFRS
   mandates no operating-profit line, so `ProfitLossBeforeTax + InterestExpense` and
   `ProfitLossBeforeTax − FinanceIncomeCost` are both defensible and give different numbers.
   That decision must live in a versioned formula spec with its rationale, visible on the
   methodology page — not buried in a mapping row.
4. **Derived facts are a weaker provenance class than filed facts**, and are currently
   indistinguishable in the API: `Provenance` exposes an accession number but not whether the
   value was selected or derived, so a computed figure wears a filed-number citation. This is
   already live for SHOP's `total_liabilities`. It must be surfaced before IFRS multiplies it
   from one concept on one filer to three on every IFRS filer.
5. Rollout order is **Cameco → BCE → Suncor** — 4/4 first, so the path is validated without a
   partial result obscuring whether a gap is a bug or reality.

**Non-goal unchanged.** The PRD's "no full market coverage" stands. This widens the addressable
Canadian universe from ~4 to a curated handful; it does not turn ThesisTrace into a screener.

## D9 — Phase 2 is sequenced around one real decision, not around the lens list (2026-08-04)

**Decision.** Phase 2 is built as a **decision workflow**, validated against a company Lawrence is
genuinely researching, rather than as parallel Value / Growth / Filing-Q&A / Thesis-Journal tracks.
This **reorders D5, it does not overturn it** — all four lenses still ship, and the Value and Growth
lenses remain Phase 2. What changes is that they are built in the order and to the depth that one
complete investment decision actually demands, instead of to their full specified breadth up front.
*(What v1.0 actually ships of each lens is recorded in **D13**, 2026-12-07.)*

**Why.** Phase 1 validated a *technical* hypothesis — reliable deterministic scoring from raw filing
data is achievable — and validated it well: 7 filers, two reporting regimes, 7 of 7 hand-verified
against real EDGAR data. It did **not** validate the *product* hypothesis, that these scores,
presented this way, change or improve an investment decision. D3 encodes exactly this by requiring
both correctness **and** real use; only the first half is met. The 2026-08-02 repository-wide
direction assessment reached the same conclusion independently (§2, §3.19, §5): the current product
is closer to "a reliable forensic-score browser" than a thesis-building tool, and building Value,
Growth, Q&A, journaling and a wider universe in parallel risks "a wide but shallow research
dashboard" — five simultaneous product bets, none validated.

**Ordering.** Each increment ties to a specific research task, and the next is chosen from what the
previous one exposed:

1. **Latest-filing change detection** — what moved since last look.
2. **A narrow valuation capability** — reverse DCF with explicit assumptions, not the full Value lens.
3. **Thesis journal + thesis diff** (FR-18) — the feature most directly tied to the product's name.
4. **Growth trends** — only the depth the workflow above actually consumes.
5. **Filing Q&A** (FR-15) — last, and only once the citation-evaluation framework is ready.

**Selection criterion (binding).** After the first complete decision packet, the next feature is
chosen by *the largest observed research failure*, not by the next item on this list. If step 1
reveals that change detection was not the binding constraint, the list is re-derived — it is a
starting hypothesis, not a commitment.

**Universe posture.** Expansion follows workflow validation rather than preceding it — consistent
with PRD OQ8's resolution (manual, on demand) and counter-metric SM-C1. Breadth is not progress.

**What this does not change.** D5's four-lens end state, the deterministic/LLM boundary, D4's
portfolio-complete posture, and the D7 guardrail confining LangGraph to the explain/retrieve/cite
surface all stand unchanged.

## D10 — What a decision packet is (2026-08-05)

**Decision.** A **decision packet** is a single written record of one real investment decision in
which ThesisTrace was used. It is the unit D9's binding selection criterion operates on and the
evidence that closes D3's second condition. It is a manual artifact kept at
`_bmad-output/decision-packets/YYYY-MM-DD-<TICKER>.md`, using the template committed alongside this
decision — **not** a product feature. FR-18's thesis journal (Epic 7) may later automate part of it;
until then, automating it is out of scope and would invert the ordering D9 exists to protect.

**Why this needs a decision at all.** "Decision packet" was load-bearing in three documents —
`foundational-decisions.md` (D9's selection criterion, marked *binding*), `epics.md` (the
decomposition note for Epics 6-9) and `sprint-status.yaml` — and was defined in none of them. A gate
that is simultaneously binding and unfalsifiable has exactly two outcomes and no third: it blocks
forever because nothing clearly satisfies it, or it is waved through because nothing clearly does
not. Epics 6-9 have been undecomposed since 2026-08-04 on a criterion nobody could evaluate.

It is also the same condition as **D3.2** ("ThesisTrace informs at least one real investment decision
by user zero"), open since Phase 1. D3.1 closed on 2026-07-29 with the golden dataset; D3.2 stayed
open, so Phase 1 did not meet its own success definition and Epic 5 shipped on top of a half-met
Phase 1. One packet closes D3.2 and unblocks D9 — they were never two pieces of work.

**RESOLVED 2026-09-10.** The CPB packet closed both, together, exactly as predicted: D3.2 by its
section 6 (yes — the decision reversed), and D9 by its largest research failure, which selected the
acquisition-performance epic now decomposed as **Epic 13** (merged in #133). The mechanism worked as
designed on its first real use. Epics 7-9 remain `blocked` and are NOT unblocked by this — D9 selects
ONE epic per packet, and this packet selected Epic 13; the next packet selects the next epic.

**A packet is complete when it records all six of these, for ONE company and ONE question:**

1. **The decision and its stake.** Written *before* opening the app. A real hold/sell/pass/size
   judgment on real money — not a rehearsal, and not "let me see what it says about X".
2. **What ThesisTrace was asked to contribute.** Which pages and which figures were actually
   consulted, not which exist.
3. **What it settled.** Each question it answered, with the figure that answered it.
4. **Where it ran out.** Each blocking gap, phrased as *a question the product could not answer*.
   Must be non-empty — see the re-derivation clause below.
5. **What was done instead.** Every place the work left ThesisTrace — raw EDGAR, a spreadsheet, a
   competitor, a napkin. This is usually where (4) is really discovered, because a gap you routed
   around is easy to forget and a tool you opened is not.
6. **The verdict.** Did it inform the decision — yes or no, plainly. This is D3.2, and a "no" is a
   valid, informative packet, not a failed one.

**The selection input.** The packet must name **one** largest research failure, not a ranked list.
D9 selects on a single item; a list defers the judgment the packet exists to force.

**Falsifiability clauses**, without which this definition would repeat the problem it fixes:

- **A packet with an empty (4) does not select anything, and is itself a finding.** If a real decision
  was reached with nothing missing, D9's roadmap is not evidence-led — it is unnecessary. Re-derive
  the list from scratch rather than defaulting to Epic 6.
- **One packet is one company and one decision.** Several shallow looks do not aggregate into one.
  The failure that matters is the one that surfaces at decision depth, and breadth is explicitly not
  progress (D9's universe posture, counter-metric SM-C1).
- **Check the named failure against the roadmap, and be suspicious of agreement.** If the largest
  failure happens to be the next list item, confirm it is genuinely the largest rather than the
  expected. D9's list is a starting hypothesis; a packet that only ever confirms it is not testing it.
- **Written during, not reconstructed after.** Item 1 before, items 2-6 during or immediately after.
  A reconstructed packet records what you now believe you needed, which is the roadmap talking back.

**What this does not change.** D9's ordering and its selection criterion stand exactly as written;
this defines the unit D9 already referred to. D3 is unchanged — this makes its second condition
measurable, not easier. D5, D4 and D7 are untouched.

## D11 — The universe follows the researcher (supersedes D8's Canada-first posture, 2026-08-27)

**Decision.** ThesisTrace's company universe is defined by one criterion: **companies user zero
(D2) is genuinely researching for a real value/growth investment decision.** It is
market-agnostic in principle and US-primary in practice, because that is where the researcher's
candidate list now points. D8's *posture* sentence — "ThesisTrace is Canada-first, expanding to
the US market later" — is superseded. Every technical consequence of D8 stands unchanged:
40-F/`ifrs-full` support, the derived-concept rules, the per-filer live-validation process, and
the regime-as-data design in `backend/canonicalization/taxonomies.py`.

**Why.** Lawrence's stated goal (2026-08-27) is to practice value and growth investing as a
personal discipline — understanding the business, the accounting and the forensic evidence
himself, with ThesisTrace as the instrument rather than the oracle. D2 already named exactly
this user ("someone practicing value and/or growth investing"; user zero is Lawrence) and never
made that user Canadian — the Canada framing entered through D8's positioning and the PRD
persona, not through the primary-user definition. Meanwhile D9 requires Phase 2 to be validated
against a company Lawrence is *genuinely researching*, and D3.2/D10 remained open awaiting exactly
that until 2026-09-10, when the CPB packet closed both — CPB being a US filer added under this very
decision, which is D11 vindicating itself. If the names he genuinely researches are US-listed, a
Canada-bounded universe does not
merely misposition the product — it structurally prevents the one decision packet the whole
roadmap waits on. Defining the universe by the researcher's real decisions makes D9's
validation criterion and the universe definition the same thing.

**What stays, explicitly.**

1. **All seven current filers remain** — CP, QSR, OTEX, SHOP (10-K/`us-gaap`) and CCJ, BCE, SU
   (40-F/`ifrs-full`). They are hand-verified, scored nightly, and the two-regime support they
   exercise is retained capability, not legacy. Nothing is retired.
2. **No new filer is named by this decision.** Selection is deferred to the first decision
   packet (D10): the packet's company is the first US addition, chosen because it is being
   researched — not researched because it was chosen. The packet's section 1 is written before
   the filer is ingested.
3. **"Not a screener" and "no full market coverage" stand** (PRD non-goals, counter-metric
   SM-C1). US-primary means the next filers are *expected* to be 10-K/`us-gaap` — the
   already-supported regime — not that breadth becomes a goal. Curated lists, fair-value
   opinions and moat-style ratings remain excluded by the deterministic/no-advice boundary.
4. **OQ8's resolution stands:** manual, on-demand, per-filer live EDGAR validation under the
   live-data Definition of Done (`CLAUDE.md`), extending `phase1_golden.yaml` in the same
   change — SM-1 reopens with every addition.

**Consequences applied in the same change** (per the 2026-08-04 learning that a superseding
decision is not landed until every document it contradicts is updated): the PRD's vision (§1),
JTBD (§2.1), non-user list (§2.2) and UJ-1 persona (§2.3) are reworded from Canada-framing to
researcher-framing; `EXPERIENCE.md`'s persona lines likewise; `SPEC.md`'s universe constraint
gains the D11 selection principle. SPEC's non-goals are untouched — "No SEDAR+/TSX-only
(non-EDGAR) companies" and "no full market coverage" were never Canada-first claims. The open
"Canada-specific legal review" item stays open, since three Canadian filers remain.

**Addendum (2026-08-28) — reaffirmed, with the rationale corrected.** A full rip-out of
40-F/`ifrs-full` support was briefly proposed, on the premise that Canadian filers are
data-constrained in EDGAR. That premise does not hold — the coverage table above (BCE 288
concepts, Cameco 250, all live-verified, all golden-tested) already disproves it — and the
decision reverted to D11 as written; nothing here changes what stays. Recorded because the
correct framing matters for how ThesisTrace is presented going forward: two-regime support is a
**differentiator** (a harder accounting problem — IFRS presentation variance — solved correctly),
not a limitation tolerated because removing it was too costly. New filer growth still targets
`us-gaap` per point 3 above.

**Amendment (2026-11-24) — four demonstration filers (Ops 4).** Lawrence chose to add
widely known US filers so that the live demo opens on a name an interviewer recognises. This is
an exception to the selection criterion above, not a change to it: these filers are **not**
being researched, and no decision packet names them.

1. **Bounded.** The exception names AAPL, MSFT, NVDA and KO, and closes there. It is not a
   precedent; "not a screener" and SM-C1 stand. A further demonstration filer needs its own
   amendment.
2. **Same live-data bar.** Each was trialled on the dev store before entering the universe, and
   ships only because its latest fiscal year resolves all four models plus the reverse DCF. NKE
   was trialled and **not** added (Altman X3 insufficient every year; see
   `engineering-findings.yaml#ops_4_famous_filer_trial`). **MSFT is named but withheld:** review
   found its Beneish SGAI built on G&A alone, missing selling and marketing. It enters once the
   SG&A mapping is fixed (`sga_fallback_omits_selling_and_marketing`), without a further
   amendment. *(Entered 2026-11-24 under concepts_v21, Ops 5.)*
3. **Point 4 relaxed for these four only.** They enter `phase1_golden.yaml` as
   `pending_fixture` rather than hand-verified. The SM-1 gap is declared in the golden file and
   in the README, never implied away.

## D12 — Report-style presentation, and the visual-blend prohibition (2026-08-27)

**Decision.** The company page is rebuilt as a **sectioned stock report** in the presentation
style of Simply Wall St — persistent section navigation (Overview / Valuation / Past
Performance / Financial Health / Integrity & Evidence), a rewards-vs-risks summary, a
big-figure fundamentals block with an earnings waterfall, a provenance/freshness footer, and a
dark-first aesthetic. What is adopted is the **way of presenting**; the content model is not.
Decomposed as **Epic 10** in `epics.md`.

**Two hard guards, both binding on every future visual:**

1. **No visual blend.** Simply Wall St's "snowflake" is a filled multi-axis polygon the eye
   reads as one overall rating — a *visual* blended score — and SWS claims a registered US
   design patent on it (their footer cites 29/544,281). ThesisTrace's hero visual is an
   **original four-model glyph**: one axis per model (Piotroski, Altman, Beneish, Sloan), each
   individually labelled and coloured by its own band vocabulary, never filled into a single
   shape, and never accompanied by an aggregate number, grade or shape summarizing multiple
   models. This is the locked Verdict decision ("never a blended/weighted single score")
   applied to pixels.
2. **Deterministic content only.** Every element of the report re-presents figures the
   pipeline already computes. The rewards/risks bullets are derived by versioned deterministic
   rules over existing signal states — spec data with published rationale, LLM not in the
   loop. SWS's analyst forecasts, fair values, price targets, community narratives and news
   feeds are **not** adopted; they are the originated-opinion content the
   deterministic/no-advice boundary exists to exclude.

**Design-register change, made deliberately.** `DESIGN.md`'s register previously read
"explicitly not a … gamified consumer-fintech register", and SWS is the canonical
consumer-fintech look. That register line is revised in the same change: ThesisTrace adopts
SWS's visual clarity, density and dark-first presentation while keeping the sober,
citation-forward substance — no community/social features, no gamification mechanics, no
scores as rewards.

**Relation to D9.** Epic 10 is presentation-only: no new computation, ingestion, figure or
capability. D9's binding gate governs which *capability* is built next, so it does not apply —
Epic 10 is buildable now, while Epics 7-9 remain blocked on the first decision packet (D10).
If Epic 10's build starts consuming new data or computing new figures, it has left this
decision's cover and D9 applies again.

## D13 — What v1.0 ships (re-times D5, keeps its end state, 2026-12-07)

**Decision.** v1.0 (M3, due 2027-01-15) is the first portfolio-complete release, and it ships
two of D5's four lenses in full and one piece of a third. D5's four-lens end state stands:
the rest of the Value lens and the Growth lens are still to come, built in the order and depth
D9 sets, after v1.0. What changes is D5's claim that the *first* portfolio-complete release
holds all four. (Lawrence, 2026-12-07: re-time, keep the end state.)

| D5 lens | In v1.0 | Not in v1.0 |
|---|---|---|
| Quality/Health | Piotroski, Altman, near-term debt share, debt maturity profile | — |
| Integrity & Evidence | Beneish, Sloan, data-quality warnings, field-level citations | — |
| Value | Reverse DCF (the "Valuation" section), D9 step 2 | DCF, Graham Number, yields, multiples |
| Growth | — | Growth-trajectory metrics (FR-17) |

The page also carries surfaces D5 does not name: the "out of every $1" fundamentals and their
full breakdown, the model-score trend cards, what changed since the latest filing, and
acquired brands. They re-present filed or already-computed figures; none is a Growth metric.
The page's own "Pending lenses (future phase): value, growth" line (`PENDING_LENSES` in
`api/repository.py`) therefore stays true at v1.0 and needs no change.

**Why.** D9 replaced lens-by-lens breadth with one real decision at a time, and the
v1.0 release plan (2026-12-03) froze the list. Building the rest of two lenses before
January would mean exactly the "wide but shallow research dashboard" D9 exists to avoid.

**Filers.** 13 live: SHOP, CP, QSR, OTEX, CCJ, BCE, SU, CPB, ZTS, AAPL, MSFT, NVDA, KO.
- **Hand-verified (9):** SHOP, CP, QSR, OTEX, CCJ, BCE, SU, CPB, ZTS. `phase1_golden.yaml`
  pins their four model scores, reverse DCF, near-term debt share and debt maturity profile
  (or the stated reason a filer has none). Independent recomputation uses real EDGAR facts
  plus recorded market prices and FX inputs where required, without importing the scoring
  modules. The primary fixture years are SHOP FY2024, CP/QSR FY2023, OTEX FY2019,
  CCJ/BCE/SU FY2024 and CPB/ZTS FY2025. Additional snapshots are listed in `render_checks`;
  this coverage does not certify every year currently displayed on a live page.
- **Not hand-verified (4):** AAPL, MSFT, NVDA, KO. Added in Ops 4-5 as the names a first
  visitor tries. Scored nightly and reviewed, but `pending_fixture`: no golden entry pins a
  value, so SM-1 does not hold for them.
- The fundamentals breakdown re-presents canonical facts and is not part of the golden set.

**Deliberately left out of v1.0** (all backlog, none on a milestone, as decided 2026-12-07).
*Update 2026-12-08 (Ops 36): all four issue records are closed. #213 was fixed by #224,
#219 by #228, and #222 by #226. #229 shipped the Mermaid part of #215 and removed the
katex advisory below; it did not upgrade Vitest. Vitest remains on 3.2.7, with its
test-only advisories and major upgrade still unimplemented. Issue closure does not
mean that upgrade shipped. The original entries are kept as decided:*
- #213 Production DB pool can hold all 15 Supabase session slots. Caused one failed deploy
  start (retried live, nothing user-visible). Promote if a 500 or failed deploy recurs.
- #215 vitest 3 → 5 and mermaid 11 → 12. Includes the one accepted production advisory:
  `katex` inside mermaid 11, low (GHSA-238p-pmpm-9mq7), unreachable because no diagram uses
  math (Ops 22 AC 1). The vitest advisories never ship to the site.
- #219 Methodology pages use the model key (`piotroski`) as their heading. Cosmetic.
- #222 MSFT's Integrity & Evidence section overflows at 320–340 px. Below the 375 px target;
  no figure is wrong.

**What this does not change.** D5's four-lens end state, D9's selection rule, D12's
visual-blend prohibition, and the deterministic/LLM boundary.

## Open items before PRD

1. ~~Filing-type validation~~ — **done, see D6**, narrowed by **D8** (40-F/IFRS now supported).
2. Correctness golden-dataset sourcing approach.
3. Amended/restated filings (10-K/A) supersession policy.
4. Not-investment-advice disclaimer posture.
5. Monthly cost ceiling (hosting + LLM), as a number.

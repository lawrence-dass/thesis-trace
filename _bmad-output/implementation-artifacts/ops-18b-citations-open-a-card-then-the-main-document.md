# Ops 18b: Citations open a card, then the filing's main document

Status: done (merged #209; live card verified on KO 2026-12-06: 47,941,000,000 USD,
us-gaap:Revenues, Inline XBRL link to ko-20251231.htm; overview/changes/citations share
generation 191c5f37)
Date: 2026-12-06
Issue: closes #207 (M2: Page ready, due 2027-01-08). Ops 18a (#208, merged and in production
2026-12-06) stored each filing's main document and Inline XBRL flag.
Scope: one read endpoint (the citation map), a client card behind `CitationChip`, and the
main-document link. **No migration, no ingestion, no EDGAR fetch, no score or figure change.**

## Why

Every citation chip jumps straight to the accession FOLDER (`CitationChip.tsx:9-13`), a list
of every file. The reader can't see what the chip cites, or which file holds it. A derived
figure explains itself only in a hover tooltip, which touch screens and keyboards never show.

## Decisions

Already made (Lawrence, 2026-12-05; recorded on #207 and in the 18a story):
- Approved design: `.mockups/citations/index.html` (git-ignored; 4 paths). The card opens on
  click, Esc or ✕ closes it, and focus goes back to the chip.
- **One citation map per page**, from a new `GET /api/companies/{ticker}/citations`, fetched
  server-side in `page.tsx` and handed to a client provider. **The 7 provenance shapes are not
  extended.** No click-time fetch (there is no CORS).
- The main link uses the SEC viewer only when `is_inline_xbrl` is true. No date heuristic.
  EDGAR paths use the COMPANY CIK.
- 40-F card note: the statements MAY be in an exhibit (BCE FY2025 yes, CP FY2014 no).

Made while writing this story (2026-12-06). Each follows from "never show a wrong figure":
- **D-18b-1: the map holds CURRENT facts and is looked up by (concept, fiscal year), and a hit
  counts only if the accession also matches the chip's.** Current facts are unique per
  (issuer, concept, year, mapping version), and the provenance shapes carry no fact id.
- **D-18b-2: a key whose stored value or filed tag ever differed shows no value and no tag.**
  On dev, 69 of 5,662 (accession, concept, year) keys carry more than one value or tag across
  mapping versions and amendments (OTEX 22, CPB 18, MSFT 18, SHOP 11). A chip whose run
  scored an older version (WhatChanged's prior side; a lagging pipeline) would otherwise
  show today's value beside yesterday's citation. The endpoint marks those keys
  `restated: true`. Their card keeps the filing, the links and a one-line reason, but drops
  the value and the tag. Measured 2026-12-06 with a GROUP BY over `canonical_facts` and
  `raw_facts`; none of the four mockup subjects is affected. **Confirmed by Lawrence
  2026-12-06 (option A)**, over passing a fact id through every provenance shape (B).
- **D-18b-3: a chip with no map entry still opens a card**, built from what the chip already
  has (concept, year, accession, derivation), with the folder link. That covers a failed map
  fetch, keys outside the current facts, and API-computed figures. Every chip behaves the
  same way, and nothing on the page breaks.

## Acceptance criteria

1. **Endpoint.** `GET /api/companies/{ticker}/citations` returns `{facts, rules}`, read-only
   and computed on request:
   - `facts`: one entry per CURRENT canonical fact (non-superseded, `MAPPING_VERSION`):
     `canonical_concept`, `fiscal_year`, `accession_number`, `value` (exact fixed-point
     decimal string), `unit`, `derivation`,
     `source_tag` (`taxonomy:concept` of the selected raw fact; None when derived),
     `restated` (D-18b-2), and its filing's `form_type`, `filing_date`, `fiscal_year`
     (the FILING's), `fiscal_year_end`, `primary_document` and `is_inline_xbrl`.
   - `rules`: for every derivation the page can show, the rule's operand concepts. That means
     the canonicalization rules from `derivations_v6.yaml` and the three `fundamentals_v1.*`
     rules, with operands taken from `fundamentals/engine.py`, never retyped by hand.
   - An unknown ticker gets the routes' standard 200 `{"state": "not_available"}` envelope,
     as `/overview` does (corrected 2026-12-06: the draft said 404, which no route uses).
     Unknown values are None, never "".
2. **Restated guard.** `restated` is true exactly when some `canonical_facts` row with that
   (issuer, accession, concept, year), in any mapping version and whether superseded or not,
   has a different `value`, or a different selected raw-fact tag. Tested with a literal
   two-version fixture each way, plus a third case: a derived row, which has no raw fact, is
   not counted as a tag difference.
3. **URL builder.** `edgarDocumentUrl(cik, accession, primaryDocument, isInlineXbrl)` in
   `CitationChip.tsx`: inline gives `https://www.sec.gov/ix?doc=/Archives/edgar/data/{cik}/{acc}/{doc}`,
   false or None gives the plain `https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}`,
   and a missing document gives the folder URL (today's `edgarFilingUrl`). The CIK is
   unpadded and the accession has no dashes. A document that is not a plain filename
   (contains `/`, `..`, `:` or whitespace) falls back to the folder. All 211 stored
   documents are plain `.htm` filenames, as of 2026-12-06. Literal-URL tests for KO FY2025
   (inline), KO FY2018 (whatever EDGAR flags), BCE FY2025 (40-F) and a missing document.
4. **The card** (client component, opened by the chip, which becomes a `<button>`), matching
   the mockup:
   - Heading: the label (or concept) and FY. Value with unit, unless restated, derived by the
     API, or not in the map. "Filed as" with `source_tag`. "In": "Form {form} for fiscal year
     {filing FY}" (plus "ended {fiscal_year_end}" for a 10-K), "filed {filing_date}".
     Accession.
   - Primary button "Open the {form} ↗" → `edgarDocumentUrl`. Secondary link "All files in
     this filing ↗" → the folder. Both open in a new tab with `rel="noopener noreferrer"`.
   - Notes, each produced by a rule and never by free text: **inline**, "Opens in the SEC's
     Inline XBRL viewer…"; **40-F** (any `form_type` starting `40-F`), the exhibit note;
     **comparative year** (the filing's FY differs from the figure's FY), "This FY{y} figure
     comes from the comparative column of the FY{f} report…"; **restated**, "This filing's
     figure was re-read after a restatement or mapping change, so the value isn't repeated
     here. Check the filing."
   - **Derived**: "Computed by ThesisTrace, not a line in the filing: {DERIVATION_LABEL}",
     then one row per operand of the same fiscal year, from the map: name, `source_tag`, value.
     An operand that is itself derived is marked DERIVED and not expanded further. A missing
     operand shows "not in the current facts" rather than being skipped.
   - Accessibility: `aria-expanded`/`aria-controls` on the chip; the card is
     `role="dialog"` with an `aria-label`; Esc and ✕ close it and return focus to the chip; a
     click outside closes it; only one card is open at a time. Follow `Term.tsx`'s popover
     pattern; don't add a library.
5. **Every chip site gets the card**: WhatChanged (both sides), SignalBreakdown,
   Fundamentals, ReverseDcf and MaturityProfile, with no call-site prop change beyond what
   the lookup needs. `edgarFilingUrl` stays exported for AcquiredBrands and ProvenanceFooter
   (out of scope, below).
6. **Page wiring.** `page.tsx` fetches the map in parallel with `/overview` and `/changes`.
   If the fetch fails, the page renders exactly as it does today, every card follows
   D-18b-3, and nothing throws. The added payload is measured: KO's HTML size with and
   without the map, recorded in the PR. **If it adds more than 150 KB uncompressed, stop
   and ask** before trimming.
7. **Tests with literal expectations.** Backend: endpoint shape for one filed, one derived and
   one restated key; unknown ticker's 200 `not_available` (as AC 1); a filing with no document. Frontend: the URL builder (AC 3); card
   rendering for the four mockup paths plus restated and not-in-map, from literal fixtures;
   Esc/✕/outside-click close and return focus. Each key line is mutated and a test fails
   (CLAUDE.md rule 5).
8. **Rendered in a browser** (live-data DoD 5) on `make api` + `make web`, subjects chosen by
   code path: KO FY2025 revenue (filed, inline 10-K), KO FY2025 total liabilities (derived,
   canonical), BCE FY2025 revenue (40-F, IFRS tag), KO FY2016 revenue (comparative-year
   filing), one fundamentals_v1 derived figure (API-computed rule), one restated key from
   OTEX/CPB/MSFT/SHOP (named in the findings), and the page with the map fetch forced to
   fail. Each main link is opened once and lands on the main document (the viewer when inline).
   Keyboard: Tab to a chip, Enter opens, Esc closes and focus returns.

## Tasks

- [x] AC 1-2: `api/citations.py` (query + restated set) and a route in `routes.py`; schemas in
      `schemas.py`; backend tests.
- [x] AC 3: `edgarDocumentUrl` + literal tests in `CitationChip.test.ts`.
- [x] AC 4-5: `CitationProvider` (context); `CitationChip` becomes a client button that renders
      its card (the card lives in the chip file; its content is decided in `citations.ts`);
      derived rows; notes; a11y; component tests.
- [x] AC 6: `page.tsx` fetch + provider; failure path; payload measured (+129,655 bytes on KO).
- [x] Live-data DoD:
  - [x] (1) CPB `0000016732-26-000026` re-checked 2026-12-06 23:55Z: production shows 0
        missing, filled by the 18:48Z nightly run (`production_recheck_2026_12_06`).
  - [x] (2) No live data.sec.gov fetch was needed or made.
  - [x] (3) Not applicable: no mapping change.
  - [x] (4) Golden fixtures: not applicable (no figure changes).
  - [x] (5) Rendered in Chrome: six of seven subjects plus the keyboard check. A
        fundamentals_v1 chip does not exist on any page (`not_reachable`); unit-tested only.
  - [x] (6) `ops_18b_citation_card` recorded (+ `CURATED_SECTIONS`).
  - [x] (7) Triage: three defects found in the browser were fixed on the branch (a failed map
        read as "earlier run"; raw operand keys; a restated derived key listed today's inputs).
        Nothing deferred beyond the out-of-scope list.
- [x] Carry 18a's records in the first commit: tick 18a's AC 9 (production 2026-12-06: deploy
      `dep-dcanl7s0916s73crdqe0`, 194 updated, re-check 0 to change, CPB FY2026 pending the
      nightly run) and add the production evidence to `ops_18a_filing_documents`.
- [x] Pre-review checks after the last edit: backend 1,118 passed; frontend 327 passed; ruff,
      eslint and `tsc` clean; behaviour grep (`Archives/edgar`, `sec.gov`: only `citations.ts`;
      "Derived, not filed": only the out-of-scope waterfall bar); mutations 19/19
      (`scripts/verify_citation_card_guards.py`). Results in the PR body.
- [ ] PR (`Closes #207`), then the one-line Codex prompt.

## Dev Notes

**Current state (read 2026-12-06):**
- `CitationChip.tsx` is a server-compatible `<a>` linking to the folder, with the derived
  explanation in `title`. `DERIVATION_LABEL` is tested against the derivations spec in
  `CitationChip.test.ts`. Keep that test, and extend it to the `rules` keys the endpoint
  returns, so a new rule cannot ship without a label.
- Provenance reaching chips: `Provenance` (`schemas.py:54`), `ChangeProvenance` (`:545`,
  where every field can be None), MaturityProfile buckets, ReverseDcf operands (which pass
  `derivation={null}` and `canonicalConcept={op.name}`), and Fundamentals figures. Don't
  change these shapes (decision above).
- Canonicalization-derived rows (`canonicalize.py:552`) have no `selected_from_raw_fact_id`,
  so their operands are found by (operand concept, same fiscal year) in the map.
  `fundamentals_v1.*` and reverse-DCF figures are computed at read time and are never in
  `canonical_facts`.
- `MAPPING_VERSION` is in `canonicalization/mappings/engine.py:1075`. Filter current facts as
  `api/repository.py:407` does. **Don't compare mapping versions as strings**: "concepts_v9"
  sorts after "concepts_v21".
- `Filing.fiscal_year` is the FILING's year. KO FY2016 revenue is cited to the FY2018 10-K
  `0000021344-19-000014` (mockup path 4).
- `page.tsx` uses `apiGet` (`frontend/app/lib/api.ts`) for `/overview`, `/changes` and
  `/explanation`. Copy the way `getExplanations` tolerates a failure.
- `Term.tsx` is the existing client popover (`"use client"`). Reuse its open/close/focus
  approach.

**Must preserve:** the chip's look (outline, DERIVED badge, `FY` mono digits), its label
fallback to the concept key, and `edgarFilingUrl` for its two other callers.

**Risks:** a client chip inside a server component needs serializable props only. A card
inside a table row (MaturityProfile, Fundamentals' breakdown) can be clipped by
`overflow: hidden`, so check it in the browser.

## Out of scope / deferred

- AcquiredBrands' member-level links, ProvenanceFooter's "latest filing" link and the
  Fundamentals waterfall bars' links (`Fundamentals.tsx:230`) keep the folder URL: they are
  not chips. The waterfall is redesigned by #204/#205 next; the other two go to the backlog,
  if wanted.
- ReverseDcf's API-derived operands (`free_cash_flow`, `market_cap`, `enterprise_value`)
  keep `derivation={null}` at the call site. Changing what they cite is a figure-provenance
  change, not a card change. Backlog.
- Jumping to the fact inside the viewer: there is no documented SEC URL parameter.
- Which 40-F exhibit holds the statements: the card states the limit.
- Phone-width overflow (already in the backlog from 13.8a).

## Codex review — 2026-12-06

Reviewed f388d3b against main e1a0538, using docs/CODE_REVIEW.md and independent
acceptance, blind, edge-case and verification-gap reviews. Confirmed findings were
fixed in separate commits; the story remains **review**, and nothing was merged.

| Finding | Severity | Reproduction and fix |
|---|---|---|
| Cached map can disagree with report; separate SQL reads can straddle a correction | Blocking | `make web-test` exited 2: `rejects an older cached map even when its accession matches the refreshed report` opened `100 USD` beside the refreshed report. With READ COMMITTED, `make test-one T=tests/test_citation_snapshot.py` fails `test_commit_between_restated_and_current_queries_cannot_mix_snapshots` (`assert 200.0 == 100`). Fixed in 0be984f: read-only repeatable snapshots plus a canonical-history/content generation on overview, changes and citations; mismatches safely use filing-only cards. All three initial requests now start in parallel (AC 6). Existing last-good-response caches remain. |
| Earlier derived chip expands today's different-filing operands | Blocking | `make web-test` exited 2: `an earlier derived citation never lists a different filing's current operands` found two inputs instead of `[]`. Fixed in 7a8e28c: a canonical rule needs a trusted matching parent. API-only fundamentals rules retain their fallback. |
| Cards are clipped by report panels | Blocking | Browser probe: ReverseDcf's last FY2025 chip produced a card ending at y2622 inside an overflow-hidden panel ending y2380.84. `the citation dialog escapes an overflow-hidden report card` failed. Fixed in 393e2a7: body portal, viewport positioning, scrollable height and wrapping operand rows. The original finding's claim that all table cards were unclipped was too broad; the code, rather than the visibility requirement, needed correction. |
| Missing operand claims the filer never filed it | Blocking | AC 4 requires “not in the current facts”; the component printed “not a filed figure this year”. The new literal render assertion fails under that mutation. Fixed in 3b253aa; the audit also requires an assertion failure, not a missing-text query exception. |
| BCE fixture was never requested | Should-fix | Hardcoding `us-gaap` or `10-K` still passed the original four endpoint tests. Both now fail `test_ifrs_filing_keeps_its_taxonomy_and_form` on literal response equality. Fixed in 53c294d. |
| Ordinary helper exports violate Next route contracts (pre-existing on main) | Blocking deploy check | After rendering both routes, `make web-types` exited 2 for `sectionFreshness` and `cellKey` in generated Next validators. Fixed in 4312979: unchanged report implementations live in ordinary modules; thin route files export only route entry points. A regression assertion rejects the offending helper exports even without generated `.next` types. |
| Full filed figures lose digits through floating point | Blocking | `make web-test` exited 2: `preserves all six stored decimal digits for a large filed amount` expected `47,941,000,000.123456 USD` but got `47,941,000,000.12346 USD`; the safe-integer case expected `9,007,199,254,740,993 USD` but got `9,007,199,254,740,992 USD`. Fixed in 1e31d3a: only the new citation map's values become exact decimal strings, grouped without numeric conversion. Literal endpoint and card regressions cover both cases. No affected current live value is claimed; these are valid stored NUMERIC(28,6) inputs. |

ACs 1–7 are met after these fixes. AC 7's stale “404” wording was wrong: AC 1
explicitly corrects that contract to the standard 200 envelope; its wording now agrees.
AC 8 was rechecked locally for KO FY2025 revenue and derived total liabilities,
KO FY2016 comparative revenue, BCE FY2025 IFRS revenue and OTEX SG&A FY2010
(restated: no value, tag or operands). Forcing apiGet's citations request to throw
left KO rendered with a filing-only card; the temporary mutation was restored.
The API-only fundamentals path remains unreachable on a page and is unit-tested.
SEC links were inspected, not opened, because the guide forbids SEC requests.
BrowserAct delivered trusted Enter key events but did not activate the native button;
physical Enter activation was not independently verified in this review. Esc/close,
focus return, outside click and single-card behavior have DOM regression coverage.

Phone check: a 375×667 iframe rendered the full derived card at x12–363,
y127.23–655, parent BODY, scrollWidth=clientWidth=349. Both operand labels, tags,
values and both links remained present. The pre-existing whole-page phone overflow
stays deferred. This fix addresses the new card, not that broader layout.

Payload remeasured on the same local KO URL with no-cache requests, using the real
provider map and then temporarily setting only that map to null: **4,005,263 vs
3,871,403 bytes, +133,860 bytes uncompressed**, below 150 KB. Source restored.
The three live read endpoints returned the same generation. No dev/production rows
were changed, and no SEC, Tiingo or Bank of Canada requests were made.

Existing HTTP tests that lent an already-active transaction to a request were also
adapted to start the read snapshot after their fixture writes commit (or their direct
read ends), matching production request ownership.

Final checks after the last review edit: `make test` **1,125 passed** (one existing
warning); `make lint` clean; `make web-test` **346 passed in 30 files**;
`make web-types` and `make web-lint` clean; `make py
F=scripts/verify_citation_card_guards.py` **31/31 assertion-only mutations killed**.
The original 19 mutations remain, with anchors updated for the fixes, plus twelve
regressions for cache generations, the SQL race, clipping, fallback operands,
missing-input wording, IFRS/40-F, route exports and exact decimal digits. Every mutation restores sources.
Production rendering and deployment were not verified. No migration or rescore is
needed; deploy backend and frontend, with old/mismatched cache generations degrading
to filing-only cards until all responses agree.

### Author's check of the Codex commits — 2026-12-06

All nine commits checked one by one. `4312979` is an exact move (sorted-line comparison:
only three comment lines and the re-export differ) and `next build` gives the same route
types as main (`ƒ /company/[ticker]`, 19/19 static pages). `canonical_generation` costs
3–137 ms on dev (OTEX, 6,152 rows, is the worst), on responses cached for an hour; the
API layer issues no writes, so `READ ONLY` cannot break a read. The two adapted
pre-existing tests only move transaction boundaries; no assertion changed.

One should-fix, same class as `7a8e28c` on the other path: an API-only
(`fundamentals_v1`) rule has no parent fact to pin its filing, so its inputs were looked up
by concept and year alone and could list a newer filing's figure. Unreachable on a page
today, but #204/#205 redesign that block. Inputs of an API-only rule now must share the
chip's accession; test `an API-only rule lists only inputs from the chip's own filing`,
mutation `api_rule_inputs_from_any_filing`. After this edit: backend 1,125 passed;
frontend 347 passed; ruff, eslint, `tsc` clean; mutations **32/32**.

Note for later: `make web-build` defaults to `:8000` (riskpulse's port) for its build-time
reads. Run it as `NEXT_PUBLIC_API_BASE_URL=http://localhost:8001 make web-build`.

## Review focus

- D-18b-2's restated set: can a chip ever show a value that differs from the figure it sits
  beside? (WhatChanged's prior side is the case to try.)
- Lookup by (concept, year) plus a matching accession: what happens for a chip whose
  accession is from a 10-K/A?
- `edgarDocumentUrl`'s fallback for a document name that isn't a plain filename.
- Not verified: production rendering (Vercel and Render deploy after merge).

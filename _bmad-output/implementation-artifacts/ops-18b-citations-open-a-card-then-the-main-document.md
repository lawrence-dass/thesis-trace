# Ops 18b: Citations open a card, then the filing's main document

Status: ready-for-dev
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
     `canonical_concept`, `fiscal_year`, `accession_number`, `value`, `unit`, `derivation`,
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
   one restated key; 404; a filing with no document. Frontend: the URL builder (AC 3); card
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

- [ ] AC 1-2: `api/citations.py` (query + restated set) and a route in `routes.py`; schemas in
      `schemas.py`; backend tests.
- [ ] AC 3: `edgarDocumentUrl` + literal tests in `CitationChip.test.ts`.
- [ ] AC 4-5: `CitationProvider` (context) + `CitationCard`; `CitationChip` becomes a client
      button that opens the card; derived rows; notes; a11y; component tests.
- [ ] AC 6: `page.tsx` fetch + provider; failure path; payload measured.
- [ ] Live-data DoD:
  - [ ] (1) `engineering-findings.yaml`: `ops_18a_filing_documents` already answers
        coverage (211/211 dev, 194 prod + CPB `0000016732-26-000026` pending the nightly
        run). Re-check that CPB row in production: `make prod-filing-documents` should now
        show 0 missing. If not, record it, but it doesn't block (D-18b-3 covers it).
  - [ ] (2) No live data.sec.gov fetch is needed: no concept, tag or coverage changes. Say so
        in the PR.
  - [ ] (3) Not applicable: no mapping change.
  - [ ] (4) Golden fixtures: not applicable (no figure changes). Say so in the PR.
  - [ ] (5) AC 8's seven subjects + keyboard check, in Chrome.
  - [ ] (6) Record `ops_18b_citation_card` in `engineering-findings.yaml` (+ `CURATED_SECTIONS`),
        with the restated-key count on dev and the payload measurement.
  - [ ] (7) Triage: anything that is not a wrong card, a wrong link or a broken page goes to
        the backlog.
- [x] Carry 18a's records in the first commit: tick 18a's AC 9 (production 2026-12-06: deploy
      `dep-dcanl7s0916s73crdqe0`, 194 updated, re-check 0 to change, CPB FY2026 pending the
      nightly run) and add the production evidence to `ops_18a_filing_documents`.
- [ ] Pre-review checks after the last edit: backend + frontend suites, lint, `tsc`, behaviour
      grep (`Archives/edgar`, `sec.gov`, `title={`), mutations, results in the PR body.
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

## Review focus

- D-18b-2's restated set: can a chip ever show a value that differs from the figure it sits
  beside? (WhatChanged's prior side is the case to try.)
- Lookup by (concept, year) plus a matching accession: what happens for a chip whose
  accession is from a 10-K/A?
- `edgarDocumentUrl`'s fallback for a document name that isn't a plain filename.
- Not verified: production rendering (Vercel and Render deploy after merge).

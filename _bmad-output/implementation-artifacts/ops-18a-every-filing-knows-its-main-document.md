# Ops 18a: Every filing knows its main document

Status: review
Date: 2026-12-05
Issue: part of #207 (M2: Page ready). Ops 18b (the citation card) closes #207.
Scope: two nullable columns on `filings`, an EDGAR submissions fetch, the pipeline keeping
them current, and a dev + production backfill. **No API or UI change.** 18b serves them.

## Why

Every citation chip links to the accession FOLDER (`CitationChip.tsx:12`), a list of every
file in the submission, so the reader can't tell which file holds the figure. EDGAR names
each filing's main document (`primaryDocument`) and whether it is Inline XBRL
(`isInlineXBRL`) in `data.sec.gov/submissions/CIK##########.json`. ThesisTrace stores
neither: `filings` is built from company-facts, which carries form, dates and fiscal year
only (`raw_store/repository.py:50-74`).

## Decisions (Lawrence, 2026-12-05)

- The citation card was approved from `.mockups/citations/index.html`. It opens the main
  document: in the SEC Inline XBRL viewer when the filing is Inline XBRL, otherwise the
  plain document. "All files in this filing" keeps today's folder link.
- **Split** into 18a (documents stored, this story) and 18b (citation map + card).
- **The card's data arrives as one citation map per page** (18b), not as fields added to
  the 7 provenance shapes.
- **EDGAR fetch approved for all 14 stored filers:** AAPL 0000320193, BCE 0000718940,
  CCJ 0001009001, CP 0000016875, CPB 0000016732, KO 0000021344, MSFT 0000789019,
  NKE 0000320187, NVDA 0001045810, OTEX 0001002638, QSR 0001618756, SHOP 0001594805,
  SU 0000311337, ZTS 0001555280. Submissions JSON plus its `filings.files` pages only.
  Production is written only after a separate yes.

## Acceptance criteria

1. **Migration.** `filings.primary_document` (String(256), nullable) and
   `filings.is_inline_xbrl` (Boolean, nullable), down revision `d7a2f5b8c316`. Null means
   "not yet known", never "none". Downgrade drops both.
2. **Parser.** `ingestion/submissions.py:parse_submissions(pages) -> dict[accession,
   FilingDocument(primary_document, is_inline_xbrl)]` reads `filings.recent` and every
   extra page's columnar arrays. An empty `primaryDocument` maps to None, and
   `isInlineXBRL` 1/0 maps to True/False. Pure, and unit-tested against a committed,
   trimmed real fixture.
3. **Fetch.** `ingestion/edgar.py:fetch_submissions(cik)` gets the main JSON, then each
   `filings.files[].name` page from `https://data.sec.gov/submissions/{name}`, through the
   existing `_fetch_json` (throttle, backoff, User-Agent). No other URL.
4. **Writer.** `raw_store/repository.py:apply_filing_documents(session, cik, docs)` updates
   only this issuer's STORED filings whose values differ. It never creates a filing,
   never touches another issuer, and never overwrites a known value with None. It returns
   counts `{updated, unchanged, not_in_submissions}`. A second run updates 0.
5. **Pipeline keeps it current.** `pipeline/run.py:main` fetches submissions per filer
   before the write session. A failure prints `WARN … submissions fetch skipped` and the
   primary ingestion proceeds, as the Inline XBRL fetch does. Documents are applied after
   `run_issuer`, so a filing added in this run gets them in the same run.
6. **Backfill tool.** `scripts/filing_documents.py` gives a per-ticker report: annual
   filings stored, with a document, inline true / false / unknown, and missing (each
   missing accession named). It is a dry run unless `--apply`. Targets:
   `make filing-documents` (APPLY=1 writes) and `make prod-filing-documents` (YES=1
   writes), via a `filing-documents` action in `scripts/prod_db.py`.
7. **Coverage.** After the dev backfill, every stored annual filing (10-K, 10-K/A, 40-F,
   40-F/A) of all 14 filers has `primary_document`, or each exception is named with its
   reason in `engineering-findings.yaml`. The Inline XBRL distribution is recorded per
   filer and form, as EDGAR reports it, with no date heuristic.
8. **The URL is right.** `edgarDocumentUrl` will be built in 18b. Here, the four approved
   mockup paths are opened in a browser from the stored values, using the COMPANY CIK
   (never the accession's filer-agent prefix): KO FY2025 10-K (0001628280-26-010047),
   KO FY2018 10-K (0000021344-19-000014), BCE FY2025 40-F (0001193125-26-095004), and
   one CP 40-F (FY2010-14). Each must open the main document, and the viewer when
   `is_inline_xbrl`.
9. **Production**, one verified step at a time: the backend deploys (migrating on start),
   then `make prod-filing-documents` as a dry run, then `YES=1` after an explicit yes,
   then a dry run again showing 0 to change.
10. **Tests with literal expectations:** parser (recent + extra page, empty document, 1/0
    flag), writer (update, unchanged, never creates, never another issuer, never
    None-over-value, idempotent), the fetch URL list (mocked `_fetch_json`), and the
    pipeline's WARN path. Each key line is mutated and a test fails (CLAUDE.md rule 5).

## Tasks

- [x] AC 1: migration + `Filing` model columns; `make test` migrates cleanly.
- [x] AC 2: `ingestion/submissions.py` + fixture (trimmed from the KO fetch) + tests.
- [x] AC 3: `fetch_submissions` + mocked-URL test.
- [x] AC 4: `apply_filing_documents` + tests.
- [x] AC 5: pipeline hook + WARN-path test.
- [x] AC 6: `scripts/filing_documents.py`, both make targets, the prod action + `test_prod_db` case.
- [x] Live-data DoD:
  - [x] (1) `engineering-findings.yaml` has no `primaryDocument` answer (checked 2026-12-05:
        only a CPB/ZTS `fiscalYearEnd` read, line ~2345).
  - [x] (2) Dev backfill for the 14 approved filers; report per filer: annual filings,
        with document, inline true/false.
  - [x] (3) Each missing document checked against the submissions payload before calling
        it a defect (e.g. a filing in company-facts but not in submissions).
  - [x] (4) Golden fixtures: not applicable, because no concept or formula changes. Say so
        in the PR.
  - [x] (5) AC 8: open the four filings in Chrome.
  - [x] (6) Record `ops_18a_filing_documents` in `engineering-findings.yaml` (+ `CURATED_SECTIONS`).
  - [x] (7) Triage: anything that is not a missing document or a wrong URL is deferred to 18b or the backlog.
- [x] Pre-review checks after the last edit: full suite, lint, behaviour grep (`Archives/edgar`,
      `primaryDocument`), mutations, results in the PR body.
- [x] PR #208 (`Part of #207`), then the one-line Codex prompt.
- [ ] After merge, AC 9 in production.

## Dev Notes

- **Columnar JSON.** `filings.recent` is columnar: parallel arrays `accessionNumber`,
  `primaryDocument`, `isInlineXBRL`, `form`, … indexed together. It holds the newest ~1,000
  filings of ANY form, so a large filer's older 10-Ks are in `filings.files` pages
  (`CIK##########-submissions-001.json`), each with the same columnar shape at its top
  level, not under `recent`. Read all of them.
- `primaryDocument` can be a folder path or a `.txt` for very old filings. Store it as
  EDGAR gives it. 18b decides how to link it.
- Follow `raw_store/repository.py`'s filing-metadata note: filing fields are a projection
  and may be updated. Those columns are mutable, unlike `raw_facts`.
- The pipeline's live path is `# pragma: no cover`. Test the WARN path by injecting a failing
  fetch, the way `_inline_facts_for` failure handling is tested (or factor the per-filer
  step so it can be).
- EDGAR client: reuse `_fetch_json`. Don't add a second throttle.

## Out of scope / deferred

- Serving these fields, the citation map, the card and `edgarDocumentUrl`: **Ops 18b**.
- Jumping to the exact fact inside the viewer: no documented SEC URL parameter (2026-12-05 research).
- Finding which 40-F exhibit holds the statements: the card states the limit (18b).
- Quarterly filings: ThesisTrace stores annual filings only.

## Review focus

- The writer's guards (never create, never another issuer, never None-over-value) are what keep a
  bad submissions payload from corrupting `filings`.
- Pagination: a filer whose old 10-Ks live only in a `filings.files` page (AAPL/MSFT likely).
- Not verifiable here: SEC changing `primaryDocument` semantics. Coverage is recorded as of the fetch date.

## Completion notes (2026-12-05)

- **Coverage (AC 7):** 211 of 211 stored annual filings for the 14 filers have a main
  document and an explicit Inline XBRL flag (105 true, 106 false, 0 unknown); 0 were
  missing from submissions. Per-filer counts: `ops_18a_filing_documents` in
  engineering-findings.yaml.
- **Browser (AC 8):** KO FY2025 opens in the SEC viewer; KO FY2018 (inline false) opens
  the plain 10-K; BCE FY2025 40-F is a 17 KB wrapper with statements in Exhibits
  99.1-99.4; CP FY2014 40-F holds its statements in the main document. So 18b's 40-F
  note says "may be in an exhibit".
- **Design addition:** production applies the COMMITTED snapshot
  (`backend/ingestion/snapshots/filing_documents.json`), never `--fetch`, so it gets exactly
  the values verified on dev and makes no EDGAR request (pinned by `test_prod_db`).
- **Pre-review checks, after the last edit:** backend 1101 passed, ruff clean.
  Mutation audit `make py F=scripts/verify_filing_document_guards.py`: 12/12 killed. The
  first run left `missing_flag_false` alive (a null flag was never tested); fixed by the
  present-but-null case. Behaviour grep (`Archives/edgar`, `primaryDocument`,
  `primary_document`): the only other URL builder is `CitationChip.tsx`, which 18b changes.
- Golden fixtures: not applicable (no concept, mapping or formula change).

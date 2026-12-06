# Ops 18a: Every filing knows its main document

Status: done (merged #208 2026-12-06; production AC 9 the same day)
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
- [x] After merge, AC 9 in production (2026-12-06): 194 updated, re-check 0 to change; CPB
      FY2026 left to the nightly pipeline. Evidence: `ops_18a_filing_documents.production_2026_12_06`.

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

## Codex review (2026-12-06)

Reviewed `7194607` against `034829b` under `docs/CODE_REVIEW.md`, using independent blind,
edge-case, verification-gap and acceptance reviewers. The original backfill's read-only claim was
wrong: its dry run flushed UPDATEs and then rolled back. No API or UI code was changed in review.

| ID | Severity | Original location | Reproduction | Fixed |
|---|---|---|---|---|
| F1 | Blocking | `scripts/filing_documents.py:116` | The default run emitted `SELECT, SELECT, UPDATE` on the test database despite being advertised read-only. | `a1cc8e3`: writer preview counts without assigning/flushing attributes; real SQL-write witness regression. |
| F2 | Blocking | `scripts/filing_documents.py:120` | Default preflight printed no coverage or missing accession names; original record omitted form breakdown (AC 6/7). | `f97bc2c`: projected coverage in both modes, per ticker/form, named missing accessions; read-only per-form evidence recorded in findings. |
| F3 | Should-fix | `scripts/filing_documents.py:126` | Empty store returned exit 0, `0 would change`; malformed input raised instead of reporting FAIL. | `74e2489`, `ca0c5eb`: no-empty-read guard and safe named failures, with regressions. |
| F4 | Blocking | `scripts/filing_documents.py:39` | Loading a blank snapshot document overwrote `known.htm` with an empty string. | `fae85fd`: shared normalization at both input boundaries; blank remains unknown and never erases the stored value. |
| F5 | Should-fix | `backend/tests/test_filing_documents.py:195` | Moving document application before filing creation still passed the old same-run test (exit 0); it failed the new first-ingestion test (exit 2). | `6bcad07`: literal SHOP filing expectations on the first ingestion, plus the ordering mutation. |
| F6 | Should-fix | `scripts/verify_filing_document_guards.py:61` | Original audit reported `KILLED fetch_failure_raises` and exit 0 even though the test crashed with RuntimeError before asserting. | `7872778`: structured JUnit assertion verdicts, rejection of execution/setup errors, six literal classifier tests; WARN test explicitly asserts a raised fetch failure is wrong. |

Initial negative probes (`make test-one T=tests/test_filing_document_review.py`, review file later
split by finding) produced **4 failed**, exit 2, for SQL writes, missing preflight coverage, empty
success and blank overwrite. The invalid-input witness also failed by assertion before its fix.
Every mutation is restored in `finally`; the final audit covers 18 cases, including all 12 original
cases and the new boundaries. No exception-only failure is counted as a kill.

Additional verification:

- `e770dc6` replays the full migration graph through this feature in an empty test schema, checks
  its declared parent, one graph head, the two nullable column types, preservation of existing
  columns and downgrade. It does not pin the repository's latest migration head.
- A review-only SELECT witness forced `default_transaction_read_only=on`, verified
  `SHOW transaction_read_only`, compared every stored annual row with the committed snapshot and
  ran the preview successfully. **211/211, 14 issuers, 105 true / 106 false / 0 unknown, 0 missing,
  0 to change.** Per-form counts are in `ops_18a_filing_documents.form_distribution_2026_12_06`.
- Stored ownership checked for all four AC 8 accessions, including agent-prefixed KO/BCE/CP:
  the company CIKs are 0000021344, 0000718940 and 0000016875 respectively. No SEC request was made
  in review; browser page contents remain the author's recorded check, not independently re-opened.
- The nightly workflow migrates before running the new pipeline. AC 9 remains deliberately
  post-merge: deploy/migrate the backend, inspect the production dry run, obtain the separate yes,
  apply, then inspect a zero-change dry run. Review neither deploys nor performs that write.
- No new concept/formula or frontend surface. No score changes, provider fetches or dev/production
  writes. Ops 18b's URL/card/exhibit design and source semantics remain outside this story.

After the last edit, run `make test`, `make lint`, `make py F=scripts/verify_filing_document_guards.py`
and the offline snapshot preview. Exact final counts are in the review response. The story stays
`review`; AC 9 is not claimed complete before merge.

## Review focus

- Preview must issue no SQL writes, and must report projected per-form coverage and each missing accession.
- First-seen filings must get metadata on their first run; audit kills must be named assertions.
- Source authenticity/SEC browser contents were not re-fetched in review; author evidence is retained.
- AC 9 remains the separately approved production rollout after merge; Ops 18b serves the metadata.

---
baseline_commit: dcf3c56
---

# Story 13.6a: The golden harness can express a dimensioned fact

Status: review

GitHub issue: #185 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #185`.

## Story

As Lawrence (developer),
I want a fixture format that can carry a member, proved by one entry end to end,
so that golden entries for this epic assert something rather than pinning an outcome.

## Scope boundary (read first)

**One outcome: a golden entry can name a brand or segment figure, and a wrong value fails the suite.**
Test code and golden YAML only. No production code, mapping, migration, API or page change.

Out of scope: entries for every filer and the `insufficient_data` entries (13.6b).

**Decisions (Lawrence, 2026-12-03, all as recommended):**

- **D-q: where the entries live.** A new top-level `dimensioned:` list in
  `phase1_golden.yaml`, with its own test. The scalar entries and `_run_pipeline` stay untouched, so
  the existing golden values cannot move. Rejected: extending each company's `expected` block, which
  makes every scalar entry run through a second ingestion path.
- **D-r: the proof entry.** CPB, Snyder's of Hanover carrying value, FY2025 470M and
  FY2024 620M. Both years are in one filing and differ, so a wrong year or wrong member changes the
  number. Rao's is 1,470M in both years and would hide a year mix-up.
- **D-s: brand renames across filings.** 13.6b decides. One instance is one filing, so it
  holds one era's member names; covering the older aliases needs a second CPB instance, which is not
  in the repo. 13.6a's format must allow several instances per entry, so 13.6b adds data only.

## Acceptance Criteria

1. **The format carries a member.** An entry names: ticker, company-facts fixture, a list of instances
   (fixture, accession, fiscal year), and expected figures. Each figure names its store
   (`brand_figures` or `segment_payloads`), member key, figure or concept, fiscal year, value, unit,
   source accession and member as filed. An unknown or missing key fails the test.
2. **One real entry, end to end** (D-r), through `run_issuer` from the committed fixtures: parse,
   persist, canonicalize, materialize.
3. **The fixture is proved to carry it.** Before comparing, the test reads the instance XML with the
   standard library, not `ingestion/`, and finds a fact with that value whose context holds only that
   member and the stated period end.
4. **Corruption fails.** A wrong value, year, member key or member as filed is each shown to fail the
   same comparison the real entry uses.
5. **An entry cannot pass on nothing.** Zero entries, zero figures or zero matching rows is a failure.
6. **Nothing else moves.** Every existing scalar golden entry and value is unchanged.

## Tasks / Subtasks

- [x] **0. Decisions D-q, D-r and D-s confirmed** and recorded above with the date.
- [x] **1. Format and proof entry** in `backend/tests/golden/phase1_golden.yaml` (AC 1, 2).
- [x] **2. Harness** in `backend/tests/test_golden_dimensioned.py` (AC 1, 2, 3, 5).
- [x] **3. Corruption tests** (AC 4).
- [x] **4. Mutations:** break the carrying-value stage and the member mapping, and confirm the golden
      entry fails by assertion. Record each with the test that caught it. In
      `scripts/verify_dimensioned_golden_guards.py`.
- [x] **5. Records:** update `golden_harness_cannot_reach_dimensioned_member_facts`, tracker, "Review
      focus" below.
- [x] **6. Pre-review checks** after the last edit: full backend and frontend suites, lint, results in
      the PR body.

## Dev Notes

- Fixture evidence, read 2026-12-03 from `backend/tests/fixtures/cpb_instance.xml` (accession
  0000016732-25-000112): context `c-73` is `cpb:TrademarksSnydersOfHanoverMember` at 2025-08-03, fact
  470000000; context `c-216` is the same member at 2024-07-28, fact 620000000. Each has exactly one
  dimension, `us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis`. No SEC fetch is needed.
- Existing tests already run this instance through `run_issuer` (`test_brand_figures.py`,
  `test_segment_payloads.py`). They compare rows with the parsed facts, so they share the parser. The
  golden entry adds hand-read literals that do not.
- `run_issuer` accepts several filings through `inline_filings`; use that form, not `inline_facts`.
- Do not pin `MAPPING_VERSION` as a literal: the next mapping story would break the test.
- No live provider requests.

## Codex review (2026-12-03)

- **F1, blocking — independent reader accepted a qualified subset (fixed).** Added
  a `domestic` non-XDT qualifier inside Snyder's `c-73` segment while preserving
  its sole explicit member. `make test-one T=tests/test_review_136a_probes.py`
  exited 2: `test_non_xdt_qualifier_is_not_a_member_alone` expected no match but
  received `(470000000, USD)`. This contradicted AC 3; the "member alone" claim
  was correct, and the reader was incomplete. It now rejects unknown XML or
  mixed text in segment/scenario containers and counts only their direct member
  children. Controls cover both containers, mixed text and a second explicit
  dimension, with a positive check on the original saved fact. The audit must
  kill `unrecognized_context_content_ignored` by the named assertion.
  XBRL 2.1 permits arbitrary XML in these containers: see
  https://www.xbrl.org/WGN/dimensions-use/WGN-2015-03-25/dimensions-use-WGN-2015-03-25.html.
  No production parser or fixture was changed; production hardening beyond this
  independent guard is outside this story's frozen scope.

- **F2, should-fix — fractional expectations acquired binary float digits (fixed).**
  A synthetic saved-XML copy and YAML numeric literal both contained
  `470000000.12`; the original comparison instead expected
  `470000000.12000000476837158203125` and failed the filing assertion (make exit
  2, `test_fractional_yaml_value_matches_its_filed_decimal`). The dimensioned
  loader now preserves decimal scalar text, and comparisons normalize without
  rounding. Controls cover 0.1, a fractional monetary amount and a 22-digit
  literal; a synthetic 0.1 entry also traverses the real test-DB pipeline.
  The scalar golden loader, entries and production code are unchanged.

- **F3, should-fix — multiple-instance forwarding was unprotected (fixed).**
  Slicing `run_entry` to `instances[:1]` still passed all 11 harness tests (make
  exit 0). Added a two-instance transport control with literal accession/year
  and forwarded payload expectations, plus a mandatory audit mutation. It mocks
  parsing/persistence; it does not pretend to prove an older real filing or a
  member rename. Those remain D-s / 13.6b's work. No second real fixture or new
  golden figure was added.

- **F4, should-fix — a legitimate added figure broke the corruption controls (fixed).**
  Temporarily appended Rao's FY2025 1,470M carrying value. The filing/store golden
  test passed, but `test_a_corrupted_dimensioned_figure_is_rejected` failed with
  `DID NOT RAISE` (make exit 2, 1 failed / 10 passed). Its dictionary silently
  chose the last brand; Rao's unchanged amount across years invalidated the
  control's deliberately different-year assumption. Controls now select the
  declared Snyder's/Meals proof members explicitly. A regression also proves
  the added Rao's entry independently matches the saved filing and stored row.
  The temporary golden edit was restored; no extra permanent entry was added.

- **F5, should-fix concern outside these criteria — raw backlink coverage (left).**
  On the guarded test DB, repointed Snyder's FY2025 canonical member fact to the
  saved filing's other 470M raw fact at 2025-03-23 with an additional fair-value
  dimension. Both current checks passed; the probe expecting rejection failed
  with `DID NOT RAISE` (make exit 2). The harness checks canonical fields, not
  `selected_from_raw_fact_id`. No bad live pointer was observed. The numbered
  criteria do not require a full raw-chain audit, so this was recorded under
  `golden_harness_cannot_reach_dimensioned_member_facts`, not built here. The
  comment/record was too broad; it now names the canonical fields actually checked.
- **Verification boundary:** no production code, mapping, migration, committed
  fixture, scalar golden entry or page changed in this review. The fixed proof
  figures remain Snyder's and Meals; extra synthetic figures exist only in tests.
  Real older-filing alias coverage and insufficient-data entries remain 13.6b.
  All writes used the guarded test DB; no live provider request was made. Story
  and sprint status remain `review`. Final checks are `make test`, `make lint`
  and `make py F=scripts/verify_dimensioned_golden_guards.py` after the last edit;
  the audit now has 21 required cases. Frontend has no diff from main.

## Review focus

Claims to check, not facts:

- **Independence.** `filed_values` must not share code or assumptions with `ingestion/inline_xbrl.py`.
  Look for a filing shape where it would accept a value that is not the member's own.
- **The entry fails for the right reason.** Corrupting a golden value is caught by the filing check
  first; `test_a_corrupted_dimensioned_figure_is_rejected` exercises the stored check separately.
- **Format limits.** It expresses only `ok` figures. An `insufficient_data` entry is 13.6b's, and its
  strict key set will need extending there. Is anything else 13.6b needs missing?
- **The segment figures go beyond D-r's proof entry.** They are there because AC 1 names the segment
  store, and a branch of the harness no entry uses would be untested.
- **The audit swaps file text in memory.** Check each case mutates what it claims to.

---
baseline_commit: ede9ff2
---

# Story 13.6b: Golden entries for every filer, resolving or not

Status: review

GitHub issue: #186 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #186`.

## Story

As Lawrence (developer),
I want each filer's acquisition-performance figures hand-verified and pinned,
so that SM-1 holds for this capability instead of lapsing silently.

## Scope boundary (read first)

**One outcome: all six US-GAAP filers in this epic have a dimensioned golden entry.** CPB, QSR and ZTS
pin figures; OTEX, SHOP and CP pin the verified absence. Tests, golden data, fixtures and records
only. No production code, mapping, migration, API or page change.

Out of scope: AAPL, MSFT, NVDA, KO (`not_reviewed`, D-p); BCE, SU, CCJ (out of scope, IFRS); following
a figure to its raw row (13.6a's F5); the production parser's handling of unknown context content.

**D-w: A, confirmed by Lawrence 2026-12-03.** 13.6b pins QSR's carrying values only. The reason is fixed
and its impairment entry added in Story 13.6c (#197), before 13.7b. What was found: `brand_impairment_v1` declares
QSR `none` because it "tags no impairment concept in any of four filings". That is wrong. QSR files
`us-gaap:GoodwillAndIntangibleAssetImpairment`, undimensioned, value 0, for every year 2013-2025 (dev
`raw_facts`; for FY2023-2025 also `qsr_instance.xml`, f-544 to f-546). No stored value is wrong; the
reason and level are. No API or page reads `brand_figures` yet. AC 3's "verified reason" rule means
this story must not pin it.

**Decisions (D-t, D-u and D-v: all A, confirmed by Lawrence 2026-12-03):**

- **D-t: the two missing filings.** Recommended: fetch both from www.sec.gov in one request, then trim
  them as the existing fixtures were: CPB (CIK 0000016732) FY2023 10-K 0000016732-23-000109, and OTEX
  (CIK 0001002638) FY2025 10-K 0001002638-25-000053. Alternative: rebuild CPB's from the dev store's
  `raw_facts`, and give OTEX an entry with no instance. Those rows came through our own parser, so
  the filing check would stop being independent; and the dev store has no OTEX instance facts.
- **D-u: how many figures.** Recommended: a chosen set, each there for a code path (see AC 2).
  Alternative: every stored figure, roughly 200, mostly repeating the same paths.
- **D-v: the format extension.** Recommended: an entry gives a figure's whole context as a map (QSR's
  brand is a segment member beside the trade-names class, so one member is not enough), plus an
  `insufficient_data` figure and a filer-level `absent` block. 13.6a's "this context and nothing else"
  rule stays. Alternative: a second list for these shapes, which duplicates the checks.

## Acceptance Criteria

1. **Every entry's fixture is proved first.** The instance is read without `ingestion/`, as in 13.6a.
   The company-facts fixture must carry the instance's accession.
2. **Resolving filers.** Each value is a literal read from the filing by hand:
   - CPB: the brand rename (Kettle, FY2023 `cpb:TrademarkssKettleMember`, FY2024 and FY2025
     `cpb:TrademarksKettleBrandMember`); the 10%-or-less disclosure across its rename (FY2023, FY2025;
     FY2024's 1,293M is in neither saved filing);
     Snyder's FY2025 impairment; one brand-year whose impairment is `insufficient_data`.
   - QSR: one named brand's carrying value in two years. Its impairment absence moved to 13.6c (D-w).
   - ZTS: the "Brands" aggregate in two years, and its impairment absence (level `filer_only`).
3. **Absence is pinned with its verified reason.** OTEX, SHOP and CP: no `brand_figures` and no
   `segment_payloads` row in any year, the segment-kind row's reason code, and the instance shown
   independently to hold no brand member, and no segment axis (SHOP, CP) or only the one generic
   segment member (OTEX). If one starts resolving, the suite fails.
4. **An absence cannot pass on nothing.** The run must have stored that instance's facts.
5. **Corruption fails** for each new shape: a wrong context, a wrong reason, and an absent filer that
   gains a row.
6. **13.6a's entries and every scalar golden value are unchanged.**

## Tasks / Subtasks

- [x] **0. Decisions D-t, D-u and D-v confirmed** and recorded above with the date.
- [x] **1. Fixtures** (D-t), fetched 2026-12-03 and trimmed by `scripts/trim_instance_fixture.py`:
      CPB FY2023 958 of 1,816 numeric facts, OTEX FY2025 1,047 of 1,953. The full OTEX document holds no
      indefinite-lived class member and one segment member, `otex:ReportableSegmentMember`.
- [x] **2. Format and harness** (AC 1, 3, 4).
- [x] **3. Entries** (AC 2, 3), each with its hand-read source in a comment.
- [x] **4. Corruption tests and mutations** (AC 5), added to `verify_dimensioned_golden_guards.py`.
- [x] **5. Records:** `golden_harness_cannot_reach_dimensioned_member_facts`, tracker, "Review focus".
- [x] **6. Pre-review checks** after the last edit: full backend and frontend suites, lint, audit,
      results in the PR body.

## Dev Notes

- Saved instances and the filing each should belong to, by the period ends they hold: CPB
  0000016732-25-000112, QSR 0001618756-26-000017, ZTS 0001555280-26-000011, SHOP 0001594805-26-000007.
  CP's names schema `cp-20251231.xsd` with a cover date of 2026-02-25, matching the original FY2025
  10-K 0000016875-26-000008 (the 10-K/A was filed 2026-04-23), so no CP fetch was needed. Use the 10-K, never the 10-K/A (`acquisition_epic_scoped_to_us_gaap_filers`).
- All of those accessions are in their company-facts fixtures. CPB's fixture has 10-Ks for FY2023-2025
  only, which is why the older filing is FY2023 and not FY2022.
- Candidate values, from the dev store at `concepts_v21` (read 2026-12-03; NOT yet read from a filing,
  so not expectations): Kettle 318M in FY2023, FY2024 and FY2025; 10%-or-less 434M FY2023 and 1,293M
  FY2024; ZTS Brands 66M FY2024 and 67M FY2025. Kettle's value never changes, so only the member name
  tells its years apart; the 10%-or-less figure changes value AND name.
- `make brands` was run on dev on 2026-12-03 (approved): 178 rows at `concepts_v21`, which had none.

- Design for task 2, so 13.6a's entries stay as written: an optional `context` map per figure, defaulting
  to `{axis: member_as_filed}`, compared whole in both `filed_values` and `assert_stored`. QSR needs it:
  its row's `source_axis` is the segment axis, beside `us-gaap:TradeNamesMember` on the class axis.
  Read on dev 2026-12-03: its source fact's `member_as_filed` is `us-gaap:TradeNamesMember`, the class
  member. The brand is only in `dimensions`; 13.7a must read it there (recorded in the finding).
- Read by hand from the instances on 2026-12-03 (period end, context): Kettle 318M, 2023-07-30 c-16
  (23-000109), 2024-07-28 c-218 and 2025-08-03 c-75 (25-000112); 10%-or-less 434M, 2023-07-30 c-21 and
  2,587M, 2025-08-03 c-80; Snyder's impairment 150M, FY2025 c-70; QSR Tim Hortons 6,224M, 2025-12-31 c-359
  and 5,972M, 2024-12-31 c-360; ZTS Brands 67M, 2025-12-31 c-367 and 66M, 2024-12-31 c-368.
- Impairment levels come from the spec, not from the data, so a trimmed fixture cannot change them.

## Review focus

- `read_filing` replaced 13.6a's reader. Check that it did not loosen `filed_values`, and that the
  absence checks FAIL on a context they cannot read instead of skipping it.
- Can an absence still pass on nothing? `assert_no_charge_filed` finds charges by "impair" in the
  concept name; a charge under another name would be missed.
- Not verified: that each saved instance really is the filing its accession names. The XML does not
  carry its accession; the match is by period end and, for CP, the cover date (Dev Notes).
- Not verified: SHOP, CP, ZTS and QSR's fixtures were trimmed on 2026-09-10 and their full documents
  were not re-read. The documented trim keeps every fact on the brand class and segment axes.
- QSR's impairment is deliberately not pinned (D-w, 13.6c).

## Codex review (2026-12-03)

Reviewed the branch at 61d3945 against the six criteria and `docs/CODE_REVIEW.md`.
Only saved fixtures, synthetic XML and the guarded test database were used. No dev
or production rows changed, and no SEC, Tiingo or Bank of Canada requests were made.
The story and sprint status stay `review`; this review does not merge the PR.

### Review Findings

- [x] **F1, blocking — accession text was accepted outside a fact.** Replaced every
  real CP accession in its company-facts fixture, then added the original accession
  as an unrelated JSON field. The old guard passed; the negative probe reported
  `DID NOT RAISE`. Fixed in 505fc6b: read `accn` from actual fact/unit records, with
  a regression and an audit mutation restoring the substring check (AC 1).
- [x] **F2, blocking — a missing figure could borrow another year's filing.** Kept
  Kettle's FY2025 period end and evidence but changed the requested year to FY2024.
  Filing and store checks both passed. Fixed in f98b3a8: missing-impairment evidence
  must belong to the requested store year, with CPB/ZTS regressions and a guard-off
  audit mutation (AC 5). Missing rows still correctly carry no invented date/value.
- [x] **F3, blocking — a count did not prove which facts were stored.** Replaced one
  of OTEX's 96 dimensioned raw facts with an unrelated concept and context, retaining
  the count. Both absence checks passed. The comment promising the filing's facts
  was right; the count-only code was wrong. Fixed in 35fa981: compare concept, value,
  unit, period, issuer and all dimensions with the independent XML reader. Three
  filer regressions reject substituted fields, and a duplicate-row control keeps
  the literal count guard independently necessary (AC 4). The audit weakens both
  checks separately; it still requires assertion failures, never crashes.
- [x] **F4, should-fix — QName-only namespace bindings are lost by the trimmer.**
  A synthetic retained USD fact loses `xmlns:iso4217`; a dimension-only namespace
  also disappears. Deferred: no current golden outcome was shown wrong; general
  trim-tool hardening is outside the criteria. Recorded with the reproducer in
  `engineering-findings.yaml#instance_fixture_trim_loses_qname_bindings_and_nil_facts`.
- [x] **F5, should-fix — nil evidence on a retained axis is dropped.** A synthetic
  numeric `xsi:nil` brand fact and its context disappear. The helper's unconditional
  "nothing ... is dropped" comment is broader than the code. Deferred in the same
  finding: no missing current member/figure was demonstrated; preserve evidence
  before using the helper for further absence claims.

Rejected: none. The six criteria are met against the saved fixtures after the fixes;
the source-file authentication and historical trim completeness below remain unverified.

### Verification and limits

The durable regressions replace the temporary probes. Final verification is
`make test`, `make lint`, and `make py F=scripts/verify_dimensioned_golden_guards.py`
after the last edit; exact results are reported with the review. The audit now has
56 deliberate mutations (three added), and the original 13.6a/scalar expectations
are untouched. No frontend or production code changed, so no frontend rerun or
Render migration/rescore is required by this story.

Not verified: matching each saved XML file to its claimed SEC accession, or proving
the September-trimmed fixtures retained every relevant fact from their originals.
Neither can be established from the trimmed files alone under the no-fetch limit.
QSR's impairment decision D-w, raw backlinks (13.6a F5), and the main checkout's
uncommitted handover files were deliberately left alone.

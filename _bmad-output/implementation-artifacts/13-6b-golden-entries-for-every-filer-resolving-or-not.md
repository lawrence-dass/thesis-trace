---
baseline_commit: ede9ff2
---

# Story 13.6b: Golden entries for every filer, resolving or not

Status: ready-for-dev (blocked on decisions D-t, D-u and D-v)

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

**Decisions (PROPOSED, not yet confirmed by Lawrence):**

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
     `cpb:TrademarksKettleBrandMember`); the 10%-or-less disclosure across its rename (FY2023, FY2024);
     Snyder's FY2025 impairment; one brand-year whose impairment is `insufficient_data`.
   - QSR: one named brand's carrying value in two years, and its impairment absence (level `none`).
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

- [ ] **0. Decisions D-t, D-u and D-v confirmed** and recorded above with the date.
- [ ] **1. Fixtures** (D-t), trimmed, with what was removed recorded.
- [ ] **2. Format and harness** (AC 1, 3, 4).
- [ ] **3. Entries** (AC 2, 3), each with its hand-read source in a comment.
- [ ] **4. Corruption tests and mutations** (AC 5), added to `verify_dimensioned_golden_guards.py`.
- [ ] **5. Records:** `golden_harness_cannot_reach_dimensioned_member_facts`, tracker, "Review focus".
- [ ] **6. Pre-review checks** after the last edit: full backend and frontend suites, lint, audit,
      results in the PR body.

## Dev Notes

- Saved instances and the filing each should belong to, by the period ends they hold: CPB
  0000016732-25-000112, QSR 0001618756-26-000017, ZTS 0001555280-26-000011, SHOP 0001594805-26-000007.
  CP's `cp_instance.xml` holds only 2023 and 2024 dates in its commonest periods: confirm its filing
  before using it. Use the 10-K, never the 10-K/A (`acquisition_epic_scoped_to_us_gaap_filers`).
- All of those accessions are in their company-facts fixtures. CPB's fixture has 10-Ks for FY2023-2025
  only, which is why the older filing is FY2023 and not FY2022.
- Candidate values, from the dev store at `concepts_v21` (read 2026-12-03; NOT yet read from a filing,
  so not expectations): Kettle 318M in FY2023, FY2024 and FY2025; 10%-or-less 434M FY2023 and 1,293M
  FY2024; ZTS Brands 66M FY2024 and 67M FY2025. Kettle's value never changes, so only the member name
  tells its years apart; the 10%-or-less figure changes value AND name.
- The dev store has no `brand_figures` rows at `concepts_v21`, only v19 and v20: `make brands` has not
  been run there since the mapping moved. Tests do not depend on it. 13.7b's browser check will.

## Review focus

To be written when the work is done.

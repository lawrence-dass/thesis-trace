# Ops 38: market value uses the year-end share count, or none

Status: in-progress
Date: 2026-12-11
Issue: closes #242 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

`shares_outstanding` feeds market value, Altman's X4 and the reverse DCF, all of which
multiply it by the fiscal-year-end close. Its last us-gaap source is
`WeightedAverageNumberOfSharesOutstandingBasic` (`us-gaap_v20.yaml:212`), and its last
IFRS source is `WeightedAverageShares` (`ifrs-full_v5.yaml:265`): an EPS denominator
averaged over the year, not a count at the price date. Accuracy audit finding (line 34):
Shopify FY2025 uses 1,298,955,860 where the balance sheet gives 1,303,904,301.

**Measured 2026-12-11 (`scripts/ops38_closing_share_coverage.py`, dev store, concepts_v22):**
the average is the ONLY source in every year for KO (FY2007-25), CPB (FY2008-25), SHOP
(FY2019-25), BCE (FY2016-25) and NKE (dev), and the first one or two years at AAPL, CP,
NVDA, OTEX, QSR and ZTS. The year-end counts exist, but:

- KO FY2016-25 and SHOP FY2021-25 tag `CommonStockSharesOutstanding` only on the
  statement of equity (`StatementEquityComponentsAxis = CommonStockMember`). SHOP FY2025:
  1,303,904,301 = Class A 1,225,830,706 + Class B 78,073,594 + 1 founder share.
- KO FY2008-25 tags `CommonStockSharesIssued` and treasury shares undimensioned: FY2025
  7,040,000,000 - 2,738,000,000 = 4,302,000,000, equal to the equity-component count.
- CPB FY2017-25 tags issued undimensioned and treasury only on the equity axis
  (`TreasuryStockMember` / `TreasuryStockCommonMember`, negative sign).
- BCE: no IFRS year-end count; its 40-F cover page `dei:EntityCommonStockSharesOutstanding`
  is dated December 31 for FY2017-23 (live company facts, fetched with approval
  2026-12-11). Form 40-F asks for the count "as of the close of the period covered".

AD-3 rule 0 keeps every dimensioned fact out of undimensioned concepts
(`canonicalize.py:432-456`), so none of the dimensioned counts is reachable today.

## Decisions (Lawrence, 2026-12-11)

1. **A narrow AD-3 exception**: for share-count sources only, a fact whose ONLY dimension
   is `StatementEquityComponentsAxis` with a common-stock or treasury-stock member is the
   company total, and may source the undimensioned concept. Plus issued - treasury where
   outstanding is not tagged.
2. **No year-end count means unavailable**: market value, X4 and the reverse DCF show as
   missing with the reason. The weighted-average fallback is removed.
3. **BCE fetched** (above): its 40-F cover count is used only when dated at fiscal year end.
4. (T2, same day) **`concept_mappings`' unique key gains `axis`** (nulls not distinct), so
   the equity-component rule, which reuses the plain tag, can be projected. One additive
   migration; production runs `prod-migrate` first.
5. (T2, same day) **The cover count applies to any Form 40-F**, not only IFRS filers: the
   basis is the form's instruction, so CP's and OTEX's US-GAAP 40-F years reach it too,
   behind both us-gaap counts within a filing tier.
6. (T4, same day) **Golden SHOP FY2024 and CPB FY2025 keep a real figure**: their
   year-end share facts are copied from the dev store's raw_facts (same accessions) into
   the golden fixtures, the harness ingests them, and Z and the reverse DCF are
   hand-recomputed without importing scoring code. BCE FY2024 becomes unavailable.
7. (T4, same day) **Piotroski's shares-not-diluted signal follows**: it compares year-end
   counts, and a year with none reads insufficient data. Added to AC 4; T5 lists every
   changed Piotroski year.

## Acceptance criteria

1. `shares_outstanding` never comes from a weighted-average concept, in either taxonomy.
2. Sources, in order: undimensioned `CommonStockSharesOutstanding` (IFRS:
   `NumberOfSharesOutstanding`); the equity-component `CommonStockMember` total; issued
   minus treasury (treasury undimensioned or on the equity-component treasury member,
   sign-normalised); for IFRS 40-F filers, the cover count dated at fiscal year end.
   `NumberOfSharesIssued` (Suncor) is unchanged.
3. **Literals, from filings:** SHOP FY2025 1,303,904,301; KO FY2025 4,302,000,000 and
   FY2010 2,292,000,000 (3,520,000,000 - 1,228,000,000); CPB FY2025 298,000,000
   (323,000,000 - 25,000,000); BCE FY2023 912,274,545. Each pinned by a test.
4. A year with no source has no `shares_outstanding`, and market value, Altman (X4 and the
   Z-score), the reverse DCF and Piotroski's shares-not-diluted signal (decision 7) render
   as unavailable with a reason, not a figure.
5. The AD-3 exception is written into the architecture doc with its limits, and a test
   proves any other dimensioned fact is still never a candidate.
6. `make` production order recorded for the mapping bump; the dev store is
   re-canonicalised, re-scored and re-run, and every changed filer-year is listed.
7. All five checks after the last edit; mutations recorded.

## Tasks

- [x] T1 Read the engine's source and derivation paths; confirm where the exception and
      the issued - treasury derivation belong. Split if it needs a second mapping version.
      **Found:** the exception goes at rule 0, `canonicalize.py:455`, today an
      unconditional `if rf.dimensions: dimensioned.append(rf); continue`. It must admit
      only a fact whose dimensions are exactly one `StatementEquityComponentsAxis`
      member from a declared list, for a declared source, ranked AFTER the
      undimensioned source of the same concept. That needs a mapping-schema field
      (e.g. `equity_component: us-gaap:CommonStockMember` on a source), so the loader in
      `mappings/engine.py` changes too. issued - treasury is a derivation over
      canonical operands (`derivations_v6.yaml` style), so it needs two new canonical
      concepts, `shares_issued` and `treasury_shares` (sign-normalised: CPB files
      treasury negative), and a `derivations_v7`. One new version per artifact
      (us-gaap v21, ifrs-full v6, derivations v7), none a second version of the same
      artifact, so no split trigger fires.
- [x] T2 Mapping bump (us-gaap v21, ifrs-full v6, derivations if needed) with the sources
      of AC 2; weighted fallback removed. Plus migration f71b60d4393a (decision 4).
- [x] T3 The AD-3 exception, narrow and tested (AC 5). `test_ops38_year_end_shares.py`.
- [x] T4 Literal tests (AC 3). Golden SHOP/BCE re-pinned (decision 6,
      `scripts/verify_ops38_golden.py`); the synthetic SHOP fixture gains a year-end
      count equal to its old weighted figures; OTEX tests re-aimed at the removed source.
      Backend suite 1481 passed, lint clean.
- [ ] T5 Dev re-canonicalise, rescore, reverse DCF; before/after per filer-year (AC 6).
- [ ] T6 Unavailable rendering for market value, Altman, reverse DCF (AC 4), browser on
      KO, SHOP, CPB, BCE (a missing year and a present one).
- [ ] T7 Records: findings entry, sprint status, architecture note.
- [ ] T8 Checks (AC 7); PR closing #242 with the production order.

## Review focus

- The AD-3 exception's boundary: one axis, named members, share counts only.
- Split basis: KO split 2:1 in 2012, SHOP 10:1 in 2022. As-originally-filed selection
  must keep each year on its own filing's basis (Ops 39a's topic; do not fix here).
- BCE's cover count: accepted only when its date equals the fiscal year end.

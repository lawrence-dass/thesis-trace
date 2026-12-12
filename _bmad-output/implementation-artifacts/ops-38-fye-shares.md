# Ops 38: market value uses the year-end share count, or none

Status: done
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
8. (T5, 2026-12-11) **The added sources count only from the year's own annual report.**
   T5's dev run found SHOP FY2021 at 1,258,971,590: the FY2024 10-K's opening equity
   balance, restated for the June 2022 10-for-1 split, paired with the unadjusted
   2021-12-31 close of $1,377.39 (market value ~$1.73T, Z 472.9). Stored split facts are
   incomplete (NVDA's 2024 split is absent), so a split-date check would fail open. The
   equity-component source and the issued/treasury operands are admitted only from a
   filing whose fiscal year end is the fact's period end. SHOP FY2021-23 become
   unavailable until Ops 39a (#243) can establish the basis.
   Reconfirmed after T5 (Lawrence): the rule also removes CPB FY2017-19, KO FY2008
   and QSR FY2013, all history (no latest year changes). Recovery goes to the
   backlog as #268. The split-before-filing case was added to #243.
9. (T5, same day) **concepts_v24**, not an amended v23: v23 is stamped in the dev store
   (Story 13.3 rule). A second version inside one story, kept whole because splitting
   would merge a wrong figure.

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
- [x] T5 Dev re-canonicalise, rescore, reverse DCF; before/after per filer-year (AC 6).
      `scripts/ops38_before_after.py` (save before migrate, diff after). The v23 run
      found SHOP FY2021 split-restated (decision 8), so the dev store now runs
      concepts_v24; v23 rows stay, frozen. Every issuer on concepts_v24, altman_v1,
      piotroski_v2, reverse_dcf_v2. **Share count gone vs concepts_v22** (Altman and
      the market value unavailable that year): NKE FY2009-26 (dev-only filer); SHOP
      FY2019-23; CPB FY2008-19; KO FY2007-08; BCE FY2016, FY2024-25; QSR FY2012-13;
      ZTS FY2011-12; AAPL FY2007; CP, NVDA, OTEX FY2008. Of these, decision 8 alone
      removed SHOP FY2021-23, CPB FY2017-19, KO FY2008 and QSR FY2013. **Changed
      counts**: KO FY2009-21 and FY2023-25, SHOP FY2024-25, CPB FY2021-23, BCE
      FY2017-23. KO FY2022 and CPB FY2020 and FY2024-25 switched from the average
      to the year-end source with the same numerical count.
      No Altman band changes, the largest Z moves are SHOP
      FY2025 74.998 to 75.277 and FY2024 36.292 to 36.421 (golden), the rest under
      0.03. **Piotroski dilution flips**: KO
      FY2018 pass to fail (score 7 to 6), BCE FY2018 fail to pass (4 to 5), CPB
      FY2021 fail to pass. **Piotroski dilution pairs that became unavailable**:
      AAPL FY2008, BCE FY2017 and FY2024-25, CP FY2009, CPB FY2009-20, KO FY2008-09,
      NKE FY2010-26, NVDA and OTEX FY2009, QSR FY2013-14, SHOP FY2020-24, and ZTS
      FY2012-13. Reverse DCF: KO 0.4331872 to 0.4331238, SHOP FY2024
      0.5277620 to 0.5289514 (golden), BCE FY2023 0.1643311 to 0.1643433, NKE now
      "no shares outstanding"; others unchanged.
      Decision-8 mutations (each restored; suite 1484 passed after the last edit):
      selection filter disabled -> SHOP-restated, KO-operand and golden tests fail;
      equity-component path not own-report -> SHOP-restated and golden fail; loader
      ignores the declared flag -> KO-operand and live-spec pin fail; constraint not
      passed to SOURCE_CONSTRAINTS -> KO-operand fails.
- [x] T6 Unavailable rendering for market value, Altman, reverse DCF (AC 4), browser on
      KO, SHOP, CPB, BCE (a missing year and a present one).
      Rendered 2026-12-11 on concepts_v24 (make api / make web, worktree). No API or
      frontend change for the reasons; they already existed (see T8 for the one change
      the checks did force: labels and the read for a derived count). BCE FY2025: market
      value "No shares outstanding on file for this fiscal year"; Altman falls back to
      FY2023, year table FY2024-25 "Insufficient data: missing Market Value of
      Equity"; Piotroski "6-7, 1 test unavailable: No Share Dilution". NKE: reverse
      DCF "no market capitalisation for this fiscal year; no shares outstanding".
      SHOP: Altman 75.28 / 36.42 Safe, FY2019-23 gaps with the reason. CPB: market
      value 9.63B (298M x $32.33, golden), FY2017-19 Altman reason shown. KO: market
      value 300.75B (4,302M x $69.91; was 300.82B). Pre-existing, not this story:
      TrajectoryChip's tooltip says "No immediately preceding fiscal year" on a year
      that itself has no score.
- [x] T7 Records: findings entry (`shares_outstanding_year_end_count_or_none`, curated),
      sprint status (`ops-38-fye-shares: review`), AD-3 rule 0's exception in the
      architecture spine with its limits and the own-report requirement.
- [x] T8 Checks (AC 7); PR closing #242 with the production order.
      **Production, 2026-12-12** (merged as #269, `60c1885`; run from a clean checkout of
      `main`, each write on Lawrence's yes):
      - prod-migrate: `e5b9a3c7d214` to `f71b60d4393a`; the old backend kept serving.
      - prod-recanonicalize: 13 issuers on concepts_v25. The 162 member rows were identical
        to v22, so brand and segment rows were unaffected.
      - prod-brands and prod-segments: nothing removed or unresolved; every segment kind
        unchanged.
      - Backend deploy: dep-dcen9at9fdbs73fltoj0, live about 16:24Z.
      - prod-rescore: 794 runs (the 801 of earlier runs included seven one-time Beneish
        repairs).
      - prod-reverse-dcf: 13 on reverse_dcf_v2.

      Production API afterwards:
      - BCE FY2025 market value: "No shares outstanding on file for this fiscal year";
        Altman FY2024-25 unavailable.
      - KO: 4,302,000,000 x $69.91 = 300,752,820,000, implied growth 0.4331238.
      - SHOP: Altman 75.276743 / 36.420608; 1,294,580,140 x $106.33 = 137,652,706,286.20,
        implied growth 0.5289514 (golden).
      - CPB FY2025 DCF lists 323,000,000 issued and 25,000,000 treasury: 298,000,000 x
        $32.33 = 9,634,340,000.

      Between prod-rescore and prod-reverse-dcf, the DCF cards showed new share counts
      beside stored old market caps, so run the two steps back to back. The live pages lagged
      the API: KO for about two loads, CPB for several minutes. That is Ops 47 (#255).
      `make web-test` first failed 2 tests: the new rule shares_issued_minus_treasury and
      its operands had no frontend labels. Rendering CPB then showed the reverse DCF said
      "computed from shares issued and treasury shares" while listing neither:
      DCF_CONCEPTS did not read them. Fixed (871a591): labels, the read, and a test that
      derives the required leaves from the spec. CPB renders 13 inputs, 323.0M - 25.0M =
      298.0M, each part with its FY2025 chip. M5 (treasury_shares dropped from the read)
      fails both DCF_CONCEPTS tests. After the last edit: `make test` 1485 passed, `make
      lint` clean, `make web-test` 444 passed, `make web-lint` clean, `make web-types` clean.

## Review focus

- The AD-3 exception's boundary: one axis, named members, share counts only.
- Split basis (decision 8): a share count reads only its year's own report. The
  `own_report_only` filter compares calendar years of two dates, the filing's derived
  period end (`_filing_period_ends`) and the count's own date. It drops a count only if
  those differ in year. Checked on the dev store for the years decision 8 alone removed
  (SHOP FY2021-23, CPB FY2017-19, KO FY2008, QSR FY2013): none has a complete count in its
  own annual report. CPB's own 10-Ks carry shares issued (323M) but CPB first tags
  treasury shares in its FY2020 10-K, so FY2017-19 treasury exists only as later
  comparatives: a knowing cost of decision 8, recoverable under #268, not a filter error.
- BCE's cover count: accepted only when its date equals the fiscal year end.

### Independent review

- `concepts_v25` corrects source selection and preserves the stamped v24 rows.
  New share sources use the exact close of their report. A legacy comparative
  can use the full-year statement period in its own filing when the original
  filing is absent. This preserves AAPL FY2008 and NVDA FY2009.
- Issued and treasury counts must have the same closing date and be compatible
  quantities in shares. A valid subtraction takes precedence over the 40-F
  cover count. A newly found plain count supersedes an equally valued
  equity-component count so the citation reflects the preferred source.
- The isolated replay used 2,416 stored filing facts across 14 issuers. All 171
  v24 counts matched v25 on value, date and source, with no additional writes
  on the second v25 pass. The production command order is unchanged and uses
  v25. Dev still holds the v24 snapshot described in T5.

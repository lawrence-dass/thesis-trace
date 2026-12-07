# Ops 35: year-end prices are taken on the true fiscal year end

Status: backlog (starts after Ops 32 merges; Lawrence, 2026-12-07)
Date: 2026-12-07
Issue: #234 (M3). Wrong figure, found by Ops 32 T1.

## Intent

The Altman Z market-value term uses the last close on or before the fiscal year end
(`get_fye_close`). Five filings carry a wrong stored year end, 1-6 weeks late, and the
price was fetched on that wrong date. Take every year-end price (and FX rate) on the true
fiscal year end: the filing's own statement period, the same derivation Ops 32 builds.

## Evidence (Ops 32 T1, dev store)

| Filer, year | Stored year end | True year end | Price used |
|---|---|---|---|
| BCE FY2019 | 2020-02-05 | 2019-12-31 | 2020-02-05 close |
| OTEX FY2011 | 2011-07-07 | 2011-06-30 | 2011-07-07 close |
| SU FY2022 | 2023-02-03 | 2022-12-31 | 2023-02-03 close |
| SU FY2023 | 2024-02-12 | 2023-12-31 | 2024-02-12 close |
| SU FY2018 | 2019-01-01 | 2018-12-31 | same close as 2018-12-31: harmless |

## Acceptance criteria

1. The cause is established: why ingestion stored these year ends when the current
   parser prefers full-year statement periods (stale rows from before that fix, the
   Inline XBRL path, or a parser gap). Measured, not assumed.
2. Every stored year end equals the filing's statement period (all 202 filings with
   statements; Ops 32 T1's table is the check).
3. Year-end closes, and FX rates for the CAD reporters, exist at the true year end for
   the affected years. Fetched after naming every ticker and series in one message.
4. Altman Z is recomputed for the affected years. Every changed input and score (old,
   new, source and date) is listed in the PR and verified (same bar as Ops 32 AC 4-5).
5. No other filer-year's price date changes; any that does is explained or stops the
   story.
6. Literal-value tests; mutations; browser check of the BCE, OTEX and SU score history;
   finding recorded; production updated one confirmed step at a time.

## Tasks

- [ ] T1 Establish the cause (AC 1).
- [ ] T2 Failing tests; fix the stored year ends at the source.
- [ ] T3 One message naming every fetch; fetch the prices and rates; re-score; diff.
- [ ] T4 Verify, browser check, mutations, PR.
- [ ] T5 Production, step by step, after merge.

## Verification

(filled in by T1-T5)

## Review focus

- That stale prices at the wrong dates can no longer win `get_fye_close` (they stay in
  the table: the latest row on or before the TRUE year end must be the right one).
- The FX rate is looked up the same way and must move with the price.

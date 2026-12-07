# Ops 35: year-end prices are taken on the true fiscal year end

Status: backlog (starts after Ops 32 merges; Lawrence, 2026-12-07)
Date: 2026-12-07
Issue: #234 (M3). Missing figures, found by Ops 32 T1 (first reported as wrong
figures; corrected the same day, see Evidence).

## Intent

Five filings carry a wrong stored year end, 1-6 weeks late, and the pipeline fetched
their year-end price on that wrong date. Scoring resolves the price at the true period
end with a 7-day age limit, so it correctly refuses those rows, and the Altman market
term for those years is missing. Store the true year end (the filing's own statement
period, as Ops 32 derives it) and fetch prices and FX rates on it, so the scores exist.

## Evidence (Ops 32 T1, dev store)

| Filer, year | Stored year end | True year end | Price stored | Altman today |
|---|---|---|---|---|
| BCE FY2019 | 2020-02-05 | 2019-12-31 | 2020-02-05 only | no value (refused) |
| OTEX FY2011 | 2011-07-07 | 2011-06-30 | 2011-07-07 only | no value (refused) |
| SU FY2022 | 2023-02-03 | 2022-12-31 | 2023-02-03 only | no price input |
| SU FY2023 | 2024-02-12 | 2023-12-31 | 2024-02-12 only | no price input |
| SU FY2018 | 2019-01-01 | 2018-12-31 | 2018-12-31 close | correct |

SU's Altman value is empty in every year, priced or not: a separate existing gap, out of
scope here (record what causes it in T1, do not fix it).

**Second cause, same symptom (found during Ops 32, 2026-12-07).** `pipeline/run.py`'s
`_primary_filing_per_year` keeps ONE filing per EDGAR `fy` label, and the price and FX
fetches (`_fetch_fye_prices`, `_fetch_fx_rates`) and the store step take their year
ends from it. Two annual filings share a label on dev, so one of each pair never had
its year-end price fetched:

| Filer, year | Shares EDGAR label with | Altman today |
|---|---|---|
| NVDA FY2011 | NVDA FY2010 (label 2010) | no value |
| SHOP FY2023 | SHOP FY2022 (label 2022) | no value |

Key the picker on the filing's statement-period year (Ops 32's `_filing_period_years`
logic, or the corrected stored year end once AC 2 holds), not on EDGAR's label.

## Acceptance criteria

1. The cause is established: why ingestion stored these year ends when the current
   parser prefers full-year statement periods (stale rows from before that fix, the
   Inline XBRL path, or a parser gap). Measured, not assumed.
2. Every stored year end equals the filing's statement period (all 202 filings with
   statements; Ops 32 T1's table is the check).
3. Year-end closes, and FX rates for the CAD reporters, exist at the true year end for
   the affected years. Fetched after naming every ticker and series in one message.
4. Altman Z is recomputed for the affected years: BCE FY2019, OTEX FY2011, NVDA
   FY2011 and SHOP FY2023 gain a value; SU FY2022-23 gain a price input. No two
   annual filings of one filer resolve to the same year in the price picker. Every new or changed input and score (old,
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

- The stale wrong-date price rows stay in the table (append-only): the 7-day limit must
  keep refusing them, and the new true-date rows must be what scoring picks.
- The FX rate is looked up the same way and must move with the price.

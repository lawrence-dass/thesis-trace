# Ops 35: year-end prices are fetched for every fiscal year

Status: in-progress
Date: 2026-12-07 (re-scoped the same day by T1's evidence, see below)
Issue: #234 (M3). Missing figures, found by Ops 32.

## Intent

Two Altman values are missing on production, NVDA FY2011 and SHOP FY2023, because no
year-end price was ever fetched for those years. `pipeline/run.py`'s
`_primary_filing_per_year` keeps one filing per EDGAR `fy` label, and the label is wrong
on some filings (Ops 32), so two annual filings share one label and the second gets no
price. Key the picker on the year of the filing's year end, the measure every canonical
figure's year already uses (`period_end.year`), so each fiscal year gets its price.

## Re-scope (T1, 2026-12-07)

The plan was written from the DEV store. Production differs:

| Filer, year | Dev | Production (public API, read-only) |
|---|---|---|
| BCE FY2019 | stored year end 2020-02-05, no Altman | year end 2019-12-31, **Altman 1.348343** |
| OTEX FY2011 | stored year end 2011-07-07, no Altman | year end 2011-06-30, **Altman 3.548525** |
| SU FY2018, FY2022, FY2023 | stored year ends 2019-01-01, 2023-02-03, 2024-02-12 | 2018-12-31, 2022-12-31, 2023-12-31 |
| NVDA FY2011 | no Altman | **no Altman** |
| SHOP FY2023 | no Altman | **no Altman** |

**Cause of the late year ends (AC 1 of the first plan): stale dev rows.** Each wrong
year end is the date of an instant fact disclosed after year end (BCE: a dividend
declared 2020-02-05; OTEX: a credit-line balance 2011-07-07; SU: shares outstanding
2023-02-03). The parser has preferred full-year statement periods since Story 12.2
(2026-09-01), and re-ingestion overwrites a filing's year end
(`raw_store/repository.py`). Dev's rows were ingested on 2026-07-29 and 2026-08-06,
before that fix, and never re-ingested; production's nightly run did re-ingest them.
So no ingestion code changes; dev is refreshed instead.

SU's Altman is empty in every year on both stores: a separate existing gap, out of scope.

## Acceptance criteria

1. `_primary_filing_per_year` keys each primary annual filing by the year of its
   fiscal year end, matching canonical facts' `fiscal_year`; amendments still supersede
   their original within a year. All four callers (scoring gate, price fetch, FX fetch,
   price store) use it unchanged.
2. Literal-value tests: an NVDA-shaped pair (two filings, one EDGAR label, year ends in
   consecutive years) yields two entries with the right year ends; a supersession test
   still holds. Mutating the key back to `fiscal_year` fails a named test.
3. `make pipeline` accepts tickers (`ARGS="NVDA SHOP"`) so a live run fetches only what
   was named.
4. Dev refreshed by re-ingesting BCE, OTEX and SU; their stored year ends then equal
   production's (table above).
5. On dev, NVDA FY2011 and SHOP FY2023 gain a year-end close at the true year end and an
   Altman value. A before/after diff of every price row and score on the re-run filers
   lists each change; any change the fix does not explain stops the story.
6. `make test`, `make lint` pass after the last edit; mutations; browser check of NVDA
   and SHOP score history; finding recorded.
7. Production: after merge, NVDA FY2011 and SHOP FY2023 Altman present, by the nightly
   run or a confirmed manual step.

## Tasks

- [x] T1 Establish the cause; compare dev with production; re-scope.
- [ ] T2 Failing tests; key the picker on the year-end year; ticker filter for the pipeline.
- [ ] T3 One message naming every fetch; refresh dev and fetch the prices; diff.
- [ ] T4 Verify, browser check, mutations, PR.
- [ ] T5 Production, step by step, after merge.

## Verification

(filled in by T2-T5)

## Review focus

- The picker now trusts the stored year end. Production's are correct; a future stale or
  wrong one would collide two filings into one year, which the supersession rule then
  settles silently.
- The scoring gate previously looked up the NEXT year's close for NVDA FY2011-14
  (label one year early); check no other filer-year's Altman gate changes.

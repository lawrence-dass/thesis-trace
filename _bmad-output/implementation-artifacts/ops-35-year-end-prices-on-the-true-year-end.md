# Ops 35: year-end prices are fetched for every fiscal year

Status: review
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
   fiscal year end, matching canonical facts' `fiscal_year`; an original still wins
   over its amendment. An amendment keeps its EDGAR label and only fills a year no
   original claims, because its stored year end can be its filing date. All four
   callers (scoring gate, price fetch, FX fetch, price store) use it unchanged.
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
- [x] T2 Failing tests; key the picker on the year-end year; ticker filter for the pipeline.
- [x] T3 One message naming every fetch; refresh dev and fetch the prices; diff.
- [x] T4 Verify, browser check, mutations, PR.
- [ ] T5 Production, step by step, after merge.

## Verification

### T2: the rule

Originals are keyed by the year of their fiscal year end. **Amendments keep EDGAR's
label** and only fill a year no original claims. Writing the supersession test showed
why: CP's 10-K/As store their own filing date as year end, so keying them by it would
move them into the next year. The docstring's "original wins over amendment" is
unchanged (an earlier draft of the test had it backwards; the test now pins it).

Two tests failed against the old code exactly as production's gap predicts (NVDA's
FY2011 filing dropped; SHOP's FY2023 filing filed under 2022).

**Code only, dev, no fetch** (`make rescore`): NVDA FY2014 Altman appeared, 4.144132.
NVDA's FY2014 10-K carries label 2013, so the scoring gate checked the wrong filing's
close. Three already-empty Altman rows (BCE FY2019, SU FY2018, FY2022) were no longer
rescored, because dev's stale year ends filed those filings under the next year: the
reason dev is refreshed in T3, and absent on production.

### T3: live refresh, dev

`make pipeline ARGS="BCE OTEX SU NVDA SHOP"`, after naming every request (SEC company
facts for the five CIKs; SEC XBRL documents for OTEX, NVDA, SHOP; Tiingo prices for the
five; Bank of Canada USD/CAD). All five `OK`; the Inline-XBRL warnings are filings from
before 2019, which have none. Full before/after diff
(`.mockups/ops35_snapshot.sql`: 43,861 figures, 211 filings, 197 prices, 19 FX rates,
902 scores):

| Change | Rows | Check |
|---|---|---|
| Filing year ends corrected | 5: BCE FY2019 → 2019-12-31, OTEX FY2011 → 2011-06-30, SU FY2018/22/23 → Dec 31 | equal production's |
| Year-end prices added | 6: NVDA 2011-01-28 23.76, SHOP 2023-12-29 77.90, BCE 2019-12-31 46.35, OTEX 2011-06-30 64.02, SU 2022-12-30 31.73, 2023-12-29 32.04 | last trading day on or before each year end |
| Altman filled | BCE FY2019 1.348343, OTEX FY2011 3.548525 | **equal production's to the last digit** |
| Altman filled | NVDA FY2011 8.641628, SHOP FY2023 27.558266 | the two production gaps; between their neighbours (7.78/6.33; 11.25/36.29) |
| Figures, FX rates, every other score | 0 | |

SU's Altman stays empty in every year (separate gap, out of scope).

### T4: checks

- `make test` 1,215 passed (1 existing warning); `make lint` clean. No frontend change.
- Mutations (`.mockups/ops35_mutations.py`), 5 of 5 caught:

| Mutation | Caught by |
|---|---|
| Originals keyed by EDGAR label again | `test_two_filings_sharing_an_edgar_label_each_keep_their_own_year`, `test_stored_filings_with_date_year_ends_are_keyed_the_same_way` |
| Amendments keyed by their year end | `test_an_amendment_alone_fills_its_labelled_year_not_its_filing_date_year`, `test_the_original_still_wins_over_an_amendment_of_its_year` |
| Amendments may displace an original | `test_the_original_still_wins_over_an_amendment_of_its_year` |
| Amendments dropped | `test_an_amendment_alone_fills_its_labelled_year_not_its_filing_date_year` |
| Unknown ticker silently skipped | `test_an_unknown_ticker_stops_the_run_before_any_fetch` |

- Browser (dev): NVDA "Altman Z-Score for FY2011 is 8.64", SHOP FY2023 27.56, BCE FY2019
  1.35, each with its components; no render errors.

### T5 plan (production)

No migration and no data script: the prices come from Tiingo through the pipeline. Once
this merges, the nightly pipeline (GitHub Actions, `main`'s code, whole universe)
fetches NVDA FY2011's and SHOP FY2023's year-end prices and scores them. Verify the next
morning via the public API; or, with Lawrence's yes, trigger that workflow by hand.

## Review focus

- The picker now trusts the stored year end. Production's are correct; a future stale or
  wrong one would collide two filings into one year, which the supersession rule then
  settles silently.
- The scoring gate previously looked up the NEXT year's close for NVDA FY2011-14
  (label one year early); check no other filer-year's Altman gate changes.

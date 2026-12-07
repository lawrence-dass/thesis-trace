# Ops 35: year-end prices are fetched for every fiscal year

Status: done (merged #236, 2026-12-07; production values arrive with the nightly run)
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

## Codex review (2026-12-07)

Reviewed PR #236 at 7938a66 against main 53e91ad in an isolated worktree.
All four review layers completed. The first story read included verification notes
before the diff; three independent reviewers received only executable/test changes,
and the acceptance layer checked the complete diff and story. Author evidence was
then verified independently as described below, rather than assumed.

### Findings and fixes

| ID | Severity | Where | Reproduction before fix | Fixed |
|---|---|---|---|---|
| F1 | Blocking | Makefile:56 | The new ARGS interpolation lacked the existing safe macro. `make test-one T=tests/test_pipeline_command.py` exited 2 at `test_pipeline_rejects_shell_metacharacters_before_running_any_command`: the isolated recipe exited 0 and printed `OPS35_UNSAFE_ARG` from `ARGS=NVDA; echo OPS35_UNSAFE_ARG`. The test uses an empty project/.env and inert uv, so no credentials, Python pipeline, database or network is reachable. | 760c7b7: apply the existing guard before interpolation; add the offline regression. |
| F2 | Should-fix | backend/tests/test_pipeline_command.py:45 | Independently discard sys.argv at the module boundary, or ARGS in the Make recipe. `make test-one T=tests/test_primary_filing_per_year.py` still exited 0, `6 passed` for each mutation: helper tests could not catch fetching the full universe. | 17d7f90: execute the real __main__/main loop with the first provider boundary blocked, assert literal fetched CIK lists for selected/default/unknown arguments, and execute Make with an inert uv to assert exact forwarding. |
| F3 | Should-fix | backend/tests/test_pipeline_market_years.py:33 | Re-key price/FX result dictionaries, the price-store map or scoring-gate map by EDGAR fy. The same existing test command exited 0, `6 passed`, for all four mutations. | 4960eef: real parser/picker plus mocked provider responses assert both year/date/value tuples; a guarded database integration test asserts two stored quotes, a current Altman run and the exact quote linked to X4. |
| F4 | Nit | This file, AC1 | AC1 said amendments supersede originals, contradicting the existing picker, the two-order precedence test and this story's T2 explanation. The original-first market-date policy is right; the sentence was backwards. | 92c61a2: correct the wording and name the label fallback. No precedence change. |

The only production change made during review is Make's argument guard. No Python
selection, price, FX, scoring or API logic was changed by the reviewer. Test results
and mutation failures are recorded after the final edit in the review reply.

### Acceptance criteria

| AC | Assessment | Evidence |
|---|---|---|
| 1 | Met, wording corrected | Original keys use FYE years; amendment label fallback and original precedence remain. All four callers are unchanged; caller-level regressions now exercise them. |
| 2 | Met | Literal picker regressions pass for ParsedFiling strings and stored Filing dates; reverting the original key fails the named collision tests. |
| 3 | Met | The actual module and Make boundary are tested offline; named/default CIK lists are literal, unknown arguments reach no provider call, and unsafe shell arguments stop before uv. |
| 4 | Met against the recorded production-date table | Saved before/after files show five date corrections; current READ ONLY inventory confirms all 202 statement-bearing filings match independently selected 350–380-day statement ends. The other nine filings contain no statements. No fresh production/provider check was made. |
| 5 | Met for price and aggregate-score changes | Full saved diff independently reproduced and current store matches the after snapshot exactly; every changed price and total is listed below. No other snapshot values change. NVDA FY2014's separate code-only addition is also verified. |
| 6 | Final test gate plus completed browser/evidence checks | Run make test, make lint and the expanded mutation audit after this record's last edit; exact final counts in the review reply. Four repaired histories render correctly in 16 phone/desktop/theme combinations, no console errors or page overflow. Existing engineering finding updated. |
| 7 | Not performed; post-merge | No migration, production write or manual pipeline trigger by the reviewer. The next nightly main run can fetch the two production gaps after merge; verify afterward as T5 requires. |

### Independent data evidence

`make py F=backend/.venv/ops35_evidence.py` exits 0:
`PASS: 5 FYE corrections, 6 prices added, 4 Altman totals filled; code-only NVDA FY2014 filled; 0 other snapshot changes; 211 filings checked; no writes`.

The helper compares every saved snapshot line as a multiset (duplicates cannot vanish
in a set), then executes the saved snapshot SELECT under SET TRANSACTION READ ONLY
and compares it with the after file. It imports no picker or score implementation.
Sources: /private/tmp/claude-501/s/205451395234/scratchpad/ops35_full_before.txt and
ops35_full_after.txt, respectively 45,190 and 45,196 rows. The code-only comparison
uses ops35_before.txt and ops35_code_only.txt.

| Filer / item | Before | After |
|---|---|---|
| BCE 0001193125-20-069763 year end | 2020-02-05 | 2019-12-31 |
| OTEX 0001193125-11-222831 year end | 2011-07-07 | 2011-06-30 |
| SU 0001047469-19-000800 year end | 2019-01-01 | 2018-12-31 |
| SU 0001558370-23-002962 year end | 2023-02-03 | 2022-12-31 |
| SU 0001558370-24-003724 year end | 2024-02-12 | 2023-12-31 |
| BCE close 2019-12-31 | absent | 46.350000 |
| NVDA close 2011-01-28 | absent | 23.760000 |
| OTEX close 2011-06-30 | absent | 64.020000 |
| SHOP close 2023-12-29 | absent | 77.900000 |
| SU close 2022-12-30 | absent | 31.730000 |
| SU close 2023-12-29 | absent | 32.040000 |
| BCE FY2019 Altman | null | 1.348343 |
| NVDA FY2011 Altman | null | 8.641628 |
| OTEX FY2011 Altman | null | 3.548525 |
| SHOP FY2023 Altman | null | 27.558266 |
| NVDA FY2014 Altman, separate code-only step | absent run | 4.144132 |

SHA256 before: ecd4a1c853b6cee4731f4c591636bfc276f1a30f6e7db275c3673425de08b73c.
SHA256 after: d874ec1b37601ab3a375b1c0ae63a63d7620dedc02937cc9a5353f78e5c738b0.

The snapshots cover canonical fact values/accessions, filing year ends, price closes,
FX rates and score applicability/totals. Totals are stored NUMERIC(28,6), so SQL's
round(...,6) loses no stored precision. Member stores, component rows and fetch-time
metadata were not independently compared; no broader unchanged-fields claim is made.

### Browser and mutation evidence

Local production build: 19/19 pages. `node /private/tmp/ops35-browser.cjs` exits 0,
`SUMMARY {"renders":16,"errors":0}`: NVDA FY2011 8.64, SHOP FY2023 27.56,
BCE FY2019 1.35, OTEX FY2011 3.55; each raw total, five populated arithmetic
components and rendered year-row title are checked. Widths 375/1280, light/dark.
The SHOP FY2023 phone screenshot was inspected. Owned ports 8045/3045 and browser
session were closed afterward; unrelated port 8000 was not touched.

Expanded audit: `make py F=backend/.venv/ops35_review_mutations.py` (temporary local
review helper). It replays the author's five mutations against this review worktree,
plus seven additional cases. Each source is restored in finally; a named failed
assertion is required, including pytest's explicit DID NOT RAISE verdict where
applicable. Before mutations, the unmodified targeted suites must pass. Python
bytecode cache reads/writes are isolated/disabled: a rapid preliminary run exposed
stale pyc reuse attributing the FX mutation to a price failure, and was discarded.

| Mutation | Intended failing test |
|---|---|
| original keyed by label | test_two_filings_sharing_an_edgar_label_each_keep_their_own_year |
| amendment keyed by year end | test_the_original_still_wins_over_an_amendment_of_its_year |
| amendment replaces original | test_the_original_still_wins_over_an_amendment_of_its_year |
| amendments dropped | test_an_amendment_alone_fills_its_labelled_year_not_its_filing_date_year |
| unknown ticker silently skipped | test_pipeline_module_applies_ticker_arguments_before_fetching |
| Make guard removed | test_pipeline_rejects_shell_metacharacters_before_running_any_command |
| module ignores argv | test_pipeline_module_applies_ticker_arguments_before_fetching |
| Make ignores ARGS | test_make_pipeline_forwards_both_named_tickers |
| price result uses label | test_price_fetch_returns_both_canonical_years_and_observed_dates |
| FX result uses label | test_fx_fetch_returns_both_canonical_years_and_observed_dates |
| scoring gate map uses label | test_colliding_labels_keep_market_rows_and_the_altman_scoring_gate |
| price store map uses label | test_colliding_labels_keep_market_rows_and_the_altman_scoring_gate |

### Deliberately left / rejected concern

The picker still trusts stored FYE dates. A synthetic stale date can produce a wrong
key, but AC4 refreshes the known stale rows, and all 202 current statement-bearing
filings now match their independent statement ends. Fresh ingestion already chooses
the annual period. No current affected filing remains; adding a second derivation
mechanism to the picker would reopen the story's re-scope. Keep this documented
precondition and the existing Review focus; no new resolver or fallback policy added.

The older global PHASE1_UNIVERSE ordering assertion derives from input data, not from
select_entries output; it is not circular. The new small-universe CLI tests provide
literal ordered lists and full/default coverage without pinning today's universe.

SU's existing Altman insufficiency, frontend dependency advisories and Ops 33/34 work
are outside this story and were not expanded. No provider requests, dev/production
writes, production trigger, cache purge, deploy or merge performed. Story stays review.

## Review round 2 (Claude, at Lawrence's request, 2026-12-07)

Codex's round 2 found that round 1's guard fix was incomplete, then its probing was
cut short by OpenAI's security filter, so it could not finish. Claude completed it.

**Finding (blocking, fixed):** every user value in the Makefile could run as code, not
only `pipeline`'s `ARGS`. See `engineering-findings.yaml#make_user_values_ran_as_shell_code`.
Three holes: Make expanded `$(shell ...)` in a value; recipes pasted values into their
command text (with no guard on `rescore`, `psql`, `migration` and the production `YES`
gate, and before the guard on `test-one` and `dq-dispositions`); and the guard itself
pasted the value into its own quoting and message.

**Fix:** the nine user values are kept as literal text (`$(value ...)`), exported, and
read by recipes as `$$NAME`, so the shell only ever sees them as data. The guard reads
the environment and never prints the value.

**Verification:** `tests/test_make_user_values.py`, 109 probes (7 attacks x 15
target/value pairs, plus 4 behaviour tests), all harmless: each tries to create a marker
file in an empty temporary project whose programs are inert stand-ins. The pre-fix
Makefile fails 59; four single-hole mutations fail 15, 1, 3 and 9. Real targets still
work: `psql` with quotes, `dq-dispositions`, `prod-check`, the production gate,
`test-one`. `make test` 1,332 passed; `make lint` clean.

**CI caught a Make-version difference.** The first push failed on CI: GNU Make 4 (Linux)
still ran `$(shell ...)` from a value, while Make 3.81 (macOS) did not. A guessed fix
(`MAKEOVERRIDES :=`) did not help and was removed. With GNU Make 4.4.1 installed
locally as `gmake` (Lawrence's yes), the cause reproduced at parse time: since Make 4.4
a `$(shell ...)` call expands every exported variable into its environment, and
`ROOT := $(shell pwd)` ran before the literal-value block. The block now sits above
every `$(shell ...)`, with the port defaults above it (`?=` skips a defined variable).
`tests/test_make_user_values.py` (116 tests, incl. port defaults) passes under both Make
3.81 and 4.4.1; six mutations, including moving the block below `$(shell pwd)`, are each
caught under Make 4.4.

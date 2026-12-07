# Ops 32: a filing's year comes from the period it reports

Status: review
Date: 2026-12-07
Issue: #230 (M3). First of three data-quality stories; Ops 33 and Ops 34 follow, in order.

## Intent

AD-3's first rule prefers the figure "as originally filed": the value from the filing
whose year is the figure's year. The two sides of that comparison are measured
differently. A figure's year is `period_end.year` (`canonicalize.py`, the grouping), but
a filing's year is `filings.fiscal_year`, which is **EDGAR's own `fy` label**
(`ingestion/company_facts.py`, from the entry with the latest statement period). EDGAR's
`fy` is wrong on some filings, which the live-data DoD (rule 4) already warns about. When
it is wrong, the original filing is not recognised as the original, and a later filing
can be mistaken for it.

Make both sides use the same measure: the period the filing actually reports.

## Evidence (dev store, concepts_v21, measured 2026-12-07)

- 74 open `ambiguous_selection` warnings on 9 filers. 31 of them come from this defect:
  - **NVDA FY2014, 12 warnings.** The original 10-K (filed 2014-03-13, year ending
    2014-01-26) is stored as fiscal year 2013, so it is not seen as FY2014's original. Two
    later comparatives (exact and rounded) then tie.
  - **SHOP FY2022, 19 warnings.** The FY2023 40-F (filed 2024-02-13, year ending
    2023-12-31) is stored as fiscal year 2022, so it ties with the real FY2022 40-F as an
    "original". Ops dispositions_v1 explained these 19 as a rounding pair; the cause was
    this mislabel.
- 16 annual filings have a stored `fiscal_year` that differs from their `fiscal_year_end`
  year: NVDA ×4 (FY2010-2013 10-Ks), SHOP ×1, CP ×7 (10-K/As filed in April), BCE ×1
  (40-F 2020-03-11, year end stored as 2020-02-05), SU ×3 (year ends 2019-01-01,
  2023-02-03, 2024-02-12). **The BCE and SU year ends are themselves suspect.**
- **141 figures already shown, with no warning, come from these filings**: NVDA 65, SU 55,
  BCE 21. SHOP FY2023's shown figures come from the FY2024 10-K's comparatives, because
  its own 40-F is mislabelled. Some of these may change.

## Decisions (Lawrence, 2026-12-07)

- D-32-1: three stories, in order. This one goes first because it decides which
  candidates count as "the original"; Ops 33 and 34 act on what is left.
- D-32-2: if the fix changes a figure already shown, change it, provided every changed
  figure (old value, new value, filing) is verified against live `data.sec.gov` and
  listed in the PR together with every score that moves. Lawrence sees the full list
  before merging.
- D-32-3 (to settle in T2, recorded here): fix the comparison in canonicalization, not by
  rewriting `filings.fiscal_year`. The stored label is EDGAR's and stays what EDGAR said;
  the selection rule stops depending on it. Check that `fiscal_year_end` itself is
  trustworthy first (the SU and BCE values above).
- D-32-4: a warning the rules now decide closes itself. Canonicalization marks an open
  `ambiguous_selection` row `resolved` (never deleted) when it selects a figure for that
  concept-year, writes a plain-language `resolution`, and keeps any hand-written
  disposition under `previous_disposition`. No per-row YAML for any company. The
  hand-written file stays for cases no rule decides. Replaces AC 7's "update the
  dispositions": SHOP's 19 entries are removed, not rewritten.

## Boundaries

- Only the "originally filed" and "amends this year" tests in `canonicalize.py` (both
  call sites, lines ~325 and ~829) and whatever the filing period is derived from.
- No new selection rules: rounding and restatement are Ops 33 and Ops 34.
- `fiscal_year_end` is also read by `raw_store/market_prices.py`. If T1 finds a wrong
  year end that moved a **price date**, that is a wrong figure: record it, tell Lawrence
  the same day, and give it its own story (frozen-list rule). Not fixed here.
- The 7 `source_conflict` rows (MSFT par value) are out of scope.

## Acceptance criteria

1. Every annual filing of all 14 filers has a derived reporting period, listed with
   EDGAR's `fy`, the stored year end and the derivation, and every disagreement is
   explained (T1 table in this file).
2. "Originally filed" compares the figure's year with the filing's derived period year.
   A filing whose EDGAR `fy` is wrong is recognised as the original for its real year,
   and only for that year.
3. Re-canonicalized on dev, NVDA FY2014's 12 and SHOP FY2022's 19 warnings resolve to the
   value from the original filing (NVDA 10-K 2014-03-13; SHOP 40-F 2023-02-16), each
   checked against live company facts.
4. A full before/after diff of **every** current canonical fact on all 14 filers (not
   only the warned ones) lists every figure that changed, with old value, new value and
   source filing. Each change is verified against live `data.sec.gov` (DoD 1) and is
   explained by AD-3 rule 1. Every score that moved is listed the same way.
5. No figure changes that the fix does not explain; any that does stops the story.
6. Tests use literal expected values (NVDA-shaped and SHOP-shaped fixtures); mutating the
   new comparison back to `filing.fiscal_year` fails a named test.
7. The dispositions for the resolved rows are updated (SHOP's cause text was wrong).
   `make dq-dispositions` reports them resolved.
8. Rendered in a browser: NVDA and SHOP company pages show the figures and no longer
   show those warnings; SU and BCE pages render (DoD 5).
9. `make test`, `make lint`, `make web-test` pass after the last edit; findings recorded
   in `engineering-findings.yaml`.
10. Production is updated one confirmed step at a time (`make prod-*`), then verified
    with `make prod-check` and the same per-filer warning counts.

## Tasks

- [x] T1 Inventory every annual filing's reporting period (all 14 filers). Explain the 16
      disagreements, especially SU and BCE's year ends.
- [x] T2 Choose the derived period (D-32-3); write the failing tests first.
- [x] T3 Change both call sites. Check whether AD-3's prose in the architecture spine
      needs a clarifying line ("year = the period the filing reports").
- [x] T4 Snapshot all current canonical facts and scores, re-canonicalize and re-score on
      dev, diff. Name every CIK to be fetched in ONE message, then verify each changed
      figure against live company facts.
- [x] T5 Update dispositions and golden entries (confirm each fixture can exercise the
      case first, DoD 6).
- [x] T6 Browser check; record findings; mutations; PR with the full change list.
- [ ] T7 Production, step by step, after merge.

## Verification

### T1: every annual filing's reporting period (dev store, 2026-12-07)

`.mockups/ops32_t1_filing_periods.sql` (gitignored). "Statement period" = the latest end
of a ~one-year (350-380 day) financial-taxonomy fact ending on or before the filing date.
211 annual filings on 14 filers:

| Result | Filings | Detail |
|---|---|---|
| ok: EDGAR `fy`, stored year end and statement period agree | 192 | |
| EDGAR `fy` label wrong, stored year end right | 5 | NVDA 10-Ks filed 2011-03-16, 2012-03-13, 2013-03-12, 2014-03-13 (label one year early); SHOP 40-F 2024-02-13 (labelled 2022, covers 2023) |
| Stored year end wrong, `fy` label right | 5 | BCE 40-F 2020-03-11 (2020-02-05, true 2019-12-31); OTEX 10-K 2011-08-15 (2011-07-07, true 2011-06-30); SU 40-Fs 2019-03-01, 2023-03-07, 2024-03-22 (2019-01-01, 2023-02-03, 2024-02-12; true Dec 31) |
| No financial statements | 9 | CP ×7 and SHOP ×2 10-K/As amending Part III only: zero financial facts, no effect on selection |

A first pass without the "ends on or before the filing date" bound also flagged CPB
FY2021/22 and NVDA FY2023; those were forward-dated facts, which ingestion already
excludes. With the bound they agree.

**D-32-3 settled by this table:** neither stored field works alone. `fiscal_year` is
wrong for 5 filings, and `fiscal_year_end.year` would be wrong for BCE FY2019 and SU
FY2018 and FY2022 (it falls in the next calendar year). The statement period is right
for all 202 filings that have statements, so "originally filed" compares against it.

**Missing figures found (outside this story's ACs; Ops 35, #234).** The year-end prices
for these filings were FETCHED at the wrong stored date (`.mockups/ops32_t1_price_dates.sql`):
BCE FY2019 at 2020-02-05, OTEX FY2011 at 2011-07-07, SU FY2022 at 2023-02-03, SU FY2023
at 2024-02-12. No price exists near the true year end. **No score used them:** Altman
resolves its price at the canonical fact's own `period_end` with a 7-day age limit
(`scoring/runner.py`, `MAX_FYE_INPUT_AGE`), so it refused the stale rows
(`.mockups/ops32_t1_altman_prices.sql`). BCE FY2019 and OTEX FY2011 have no Altman value,
and SU FY2022-23 have no price input. A first reading of the stored rows reported these
as wrong-date prices in use; the score inputs show they were refused. SU's Altman value
is empty in every year, priced or not, which is a separate existing gap. SU FY2018's
2019-01-01 row carries the 2018-12-31 close and is used correctly.

### T2-T3: the rule as shipped

`canonicalize.py`'s `_filing_period_years`: a filing's year is its **stored year end,
corrected to the latest full-year (>= 300 day) statement period ending within 180 days
before it**. Both "originally filed" sites (core and member facts) use it.

The first version used "the latest full-year statement period ending on or before the
filing date". The full suite caught it: a filing carrying only a comparative year (a
narrow amendment, `test_the_original_filing_wins_even_against_a_more_precise_comparative`)
was taken as that year's original. Anchoring on the stored year end fixes that, and the
180-day window separates the two real cases with a wide margin: wrong year ends were
5-43 days late, a comparative ends ~365 days earlier. Checked on dev with
`.mockups/ops32_rule_vs_t1.sql`: the rule matches the true statement period on **all
202 filings with statements, date for date**, corrects exactly the 5 late year ends,
and the full-year filter changes no dev result (it is kept for QSR-shaped one-day
facts, and pinned by a test).

**AD-3 spine:** one clarifying line added (year = the filing's own reporting period;
a resolved ambiguity is marked, never deleted).

### T4: before/after diff, dev (concepts_v21, `make rescore`, 862 runs)

Every current canonical fact and score on all 14 filers (`.mockups/ops32_snapshot.py`):

| Change | Count | Detail |
|---|---|---|
| Shown figure changed value | **0** | |
| Shown figure removed | **0** | |
| Figures filled | 34 | NVDA FY2014: 13, from the 10-K of 2014-03-13 (0001045810-14-000030). SHOP FY2022: 21, from the 40-F of 2023-02-16 (0001594805-23-000011) |
| Provenance only | 1 | SHOP FY2023 revenue 7,060M now cites its own 40-F (0001594805-24-000007); same value |
| Warnings closed | 31 | NVDA 12, SHOP 19; nothing else disappeared |

Scores (old → new): NVDA Piotroski FY2014 1 → 6, FY2015 4 → 8; NVDA Sloan FY2014
none → -0.057843; SHOP Altman FY2022 none → 11.251825; SHOP Beneish FY2022 none →
-3.611734, FY2023 none → -2.717952; SHOP Piotroski FY2022 0 → 2, FY2023 3 → 7; SHOP
Sloan FY2022 none → -0.275879, FY2023 none → -0.073630. Every change follows from the
filled figures (the old Piotroski values counted missing inputs as unmet signals).

**Live check** (`data.sec.gov` company facts, NVDA CIK 0001045810 and SHOP CIK
0001594805, named before fetching): 40 figures match, 0 mismatch; 3 derived figures
(NVDA total liabilities; SHOP total liabilities and SG&A) checked by arithmetic.
The reviewer independently checked those three stored identities below. Live data also shows EDGAR's `fy` 2013 on
NVDA's FY2014 10-K, so the label is EDGAR's, not a parser fault.

### T5: dispositions and golden entries

- D-32-4 implemented. The re-run closed all 31 (`ambiguities_resolved`: NVDA 12, SHOP
  19). SHOP's 19 `dispositions_v1.yaml` entries removed (34 → 15 entries);
  `make dq-dispositions` matches all 15 remaining open rows, 0 would change.
- Golden entries: none added. The SHOP golden fixture holds only the FY2024 and FY2025
  filings, so it cannot reproduce the FY2022/23 label case, and NVDA has no fixture
  (`pending_fixture`). DoD 6: an entry the fixture cannot exercise asserts nothing. The
  four tests in `test_canonicalization_filing_period.py` and the member test cover it.

### T6: browser, mutations, checks

**Browser** (dev, `make api` + `make web`, Chrome): NVDA and SHOP show **0**
"Ambiguous source selection" warnings, NVDA's FY2014 Piotroski reads 6 and SHOP's
FY2022 Altman 11.25 with their components; SU renders with 0; BCE renders with its 2
remaining warnings (Ops 33's). No render errors on any of the four.

**Mutations** (`.mockups/ops32_mutations.py`, each restored): 9 of 9 caught.

| Mutation | Caught by |
|---|---|
| Core site back to EDGAR `fy` | `test_original_filing_mislabelled_one_year_early_is_still_the_original`, `test_later_filing_mislabelled_as_this_year_does_not_tie_with_the_original` |
| Member site back to EDGAR `fy` | `test_member_original_filing_mislabelled_one_year_early_is_still_the_original` |
| Window upper bound removed | `test_original_filing_mislabelled_one_year_early_is_still_the_original` |
| Window lower bound removed | `test_the_original_filing_wins_even_against_a_more_precise_comparative` |
| Stored year-end fallback removed | `test_a_restated_member_value_supersedes_rather_than_mutates`, amendment tests |
| Full-year filter removed | `test_a_late_stored_year_end_is_corrected_to_the_statement_period` |
| Late year-end correction disabled | `test_a_late_stored_year_end_is_corrected_to_the_statement_period` |
| Auto-close removed | `test_an_open_warning_the_rules_now_decide_closes_itself` |
| Auto-close moved after the same-winner shortcut | `test_an_open_warning_the_rules_now_decide_closes_itself`, `test_amendment_restating_an_identical_figure_does_not_rewrite_history` |

**Checks after the last edit:** `make test` 1,200 passed (1 existing golden-coverage
warning); `make lint` clean; `make web-test` 403 passed (39 files; no frontend file
changed).

**Production path (T7):** `make prod-recanonicalize YES=1` is new (stored raw facts
only, no EDGAR request; pinned by `test_prod_db.py`), then `make prod-rescore YES=1`,
then `make prod-check`. No migration. Note: the nightly pipeline re-canonicalizes every
issuer it ingests with `main`'s code, so once this merges the next nightly run applies
it to production even without these steps; running them first means the change lands
when we are watching it.

**Found, moved to Ops 35 (#234):** `pipeline/run.py`'s `_primary_filing_per_year` still
keys on the label, so NVDA FY2011 and SHOP FY2023 never had a year-end price fetched
and have no Altman value (missing, not wrong). `api/citations.py` serves the label, but
no page renders it.

## Review focus

- `_filing_period_years`' 180-day window: the only thing separating a late stored year
  end from a comparative year. Measured on dev's 202 filings; production holds the same
  filers, but was not measured.
- Auto-close runs before the same-winner shortcut on purpose; check nothing else in the
  loop between ambiguity and that shortcut can `continue` past it.
- Production (T7) uses the new `prod-recanonicalize` target, then `prod-rescore` and
  `prod-check`; none has been run by the reviewer. Per-filer counts still need checking.
- Not verified: production data, and filers outside the 14.

## Complete reviewer evidence (AC 1 and AC 4)

### Complete filing inventory (reviewer read-only verification, 2026-12-07)

211 annual filings across 14 issuers. The published >=300-day/180-day rule is
computed in SQL; the independent check uses only financial-taxonomy 350–380-day
periods ending on/before the filing date. All 202 statement-bearing filings match
date for date. Nine filings have no financial statements; their listed period is
the stored fallback, not an independently established statement date.

<details><summary>All 211 filings: label, stored date, derived date and basis</summary>

| Filer | Accession | Form / filed | EDGAR fy | Stored end | Derived end | Derivation / disagreement |
|---|---|---|---|---|---|---|
| AAPL | 0001193125-09-214859 | 10-K 2009-10-27 | 2009 | 2009-09-26 | 2009-09-26 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-10-012091 | 10-K/A 2010-01-25 | 2009 | 2009-09-26 | 2009-09-26 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-10-238044 | 10-K 2010-10-27 | 2010 | 2010-09-25 | 2010-09-25 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-11-282113 | 10-K 2011-10-26 | 2011 | 2011-09-24 | 2011-09-24 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-12-444068 | 10-K 2012-10-31 | 2012 | 2012-09-29 | 2012-09-29 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-13-416534 | 10-K 2013-10-30 | 2013 | 2013-09-28 | 2013-09-28 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-14-383437 | 10-K 2014-10-27 | 2014 | 2014-09-27 | 2014-09-27 | Full-year statements agree with stored end and label |
| AAPL | 0001193125-15-356351 | 10-K 2015-10-28 | 2015 | 2015-09-26 | 2015-09-26 | Full-year statements agree with stored end and label |
| AAPL | 0001628280-16-020309 | 10-K 2016-10-26 | 2016 | 2016-09-24 | 2016-09-24 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-17-000070 | 10-K 2017-11-03 | 2017 | 2017-09-30 | 2017-09-30 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-18-000145 | 10-K 2018-11-05 | 2018 | 2018-09-29 | 2018-09-29 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-19-000119 | 10-K 2019-10-31 | 2019 | 2019-09-28 | 2019-09-28 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-20-000096 | 10-K 2020-10-30 | 2020 | 2020-09-26 | 2020-09-26 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-21-000105 | 10-K 2021-10-29 | 2021 | 2021-09-25 | 2021-09-25 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-22-000108 | 10-K 2022-10-28 | 2022 | 2022-09-24 | 2022-09-24 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-23-000106 | 10-K 2023-11-03 | 2023 | 2023-09-30 | 2023-09-30 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-24-000123 | 10-K 2024-11-01 | 2024 | 2024-09-28 | 2024-09-28 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-25-000079 | 10-K 2025-10-31 | 2025 | 2025-09-27 | 2025-09-27 | Full-year statements agree with stored end and label |
| AAPL | 0000320193-26-000026 | 10-K 2026-11-03 | 2026 | 2026-09-26 | 2026-09-26 | Full-year statements agree with stored end and label |
| BCE | 0000718940-18-000012 | 40-F 2018-03-14 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| BCE | 0000718940-19-000015 | 40-F 2019-03-13 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-20-069763 | 40-F 2020-03-11 | 2019 | 2020-02-05 | 2019-12-31 | Full-year statements correct stored end 36 days late |
| BCE | 0001193125-21-077183 | 40-F 2021-03-11 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-22-065246 | 40-F 2022-03-04 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-23-059140 | 40-F 2023-03-03 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-24-063019 | 40-F 2024-03-08 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-25-049950 | 40-F 2025-03-07 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| BCE | 0001193125-26-095004 | 40-F 2026-03-06 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-18-099445 | 40-F 2018-03-28 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-19-092356 | 40-F 2019-03-29 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-20-088317 | 40-F 2020-03-27 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-21-087174 | 40-F 2021-03-19 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-22-081448 | 40-F 2022-03-22 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-23-083565 | 40-F 2023-03-29 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-24-075464 | 40-F 2024-03-22 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-25-060350 | 40-F 2025-03-21 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| CCJ | 0001193125-26-116229 | 40-F 2026-03-19 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| CP | 0000950123-11-032464 | 40-F/A 2011-04-04 | 2010 | 2010-12-31 | 2010-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-12-116784 | 40-F 2012-03-15 | 2011 | 2011-12-31 | 2011-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-13-102672 | 40-F 2013-03-12 | 2012 | 2012-12-31 | 2012-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-14-083870 | 40-F 2014-03-05 | 2013 | 2013-12-31 | 2013-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-15-057655 | 40-F 2015-02-23 | 2014 | 2014-12-31 | 2014-12-31 | Full-year statements agree with stored end and label |
| CP | 0001628280-16-011920 | 10-K 2016-02-29 | 2015 | 2015-12-31 | 2015-12-31 | Full-year statements agree with stored end and label |
| CP | 0000016875-17-000015 | 10-K 2017-02-16 | 2016 | 2016-12-31 | 2016-12-31 | Full-year statements agree with stored end and label |
| CP | 0000016875-18-000029 | 10-K 2018-02-16 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| CP | 0000016875-19-000017 | 10-K 2019-02-15 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| CP | 0000016875-20-000007 | 10-K 2020-02-20 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-20-124561 | 10-K/A 2020-04-29 | 2019 | 2020-04-20 | 2020-04-20 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-21-000008 | 10-K 2021-02-18 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-21-145610 | 10-K/A 2021-04-30 | 2020 | 2021-04-28 | 2021-04-28 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-22-000010 | 10-K 2022-02-23 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-22-134075 | 10-K/A 2022-04-29 | 2021 | 2022-04-15 | 2022-04-15 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-23-000008 | 10-K 2023-02-24 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-23-078048 | 10-K/A 2023-03-23 | 2022 | 2023-03-17 | 2023-03-17 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-24-000009 | 10-K 2024-02-27 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-24-122184 | 10-K/A 2024-04-29 | 2023 | 2024-02-06 | 2024-02-06 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-25-000008 | 10-K 2025-02-27 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-25-100554 | 10-K/A 2025-04-28 | 2024 | 2025-02-26 | 2025-02-26 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CP | 0000016875-26-000008 | 10-K 2026-02-26 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| CP | 0001193125-26-173665 | 10-K/A 2026-04-23 | 2025 | 2026-02-25 | 2026-02-25 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| CPB | 0000950123-10-090083 | 10-K 2010-09-29 | 2010 | 2010-08-01 | 2010-08-01 | Full-year statements agree with stored end and label |
| CPB | 0000950123-11-087197 | 10-K 2011-09-28 | 2011 | 2011-07-31 | 2011-07-31 | Full-year statements agree with stored end and label |
| CPB | 0000016732-12-000024 | 10-K 2012-09-27 | 2012 | 2012-07-29 | 2012-07-29 | Full-year statements agree with stored end and label |
| CPB | 0000016732-13-000023 | 10-K 2013-09-26 | 2013 | 2013-07-28 | 2013-07-28 | Full-year statements agree with stored end and label |
| CPB | 0000016732-14-000023 | 10-K 2014-09-24 | 2014 | 2014-08-03 | 2014-08-03 | Full-year statements agree with stored end and label |
| CPB | 0000016732-15-000034 | 10-K 2015-09-29 | 2015 | 2015-08-02 | 2015-08-02 | Full-year statements agree with stored end and label |
| CPB | 0000016732-16-000146 | 10-K 2016-09-22 | 2016 | 2016-07-31 | 2016-07-31 | Full-year statements agree with stored end and label |
| CPB | 0000016732-17-000058 | 10-K 2017-09-27 | 2017 | 2017-07-30 | 2017-07-30 | Full-year statements agree with stored end and label |
| CPB | 0000016732-18-000062 | 10-K 2018-09-27 | 2018 | 2018-07-29 | 2018-07-29 | Full-year statements agree with stored end and label |
| CPB | 0000016732-19-000070 | 10-K 2019-09-26 | 2019 | 2019-07-28 | 2019-07-28 | Full-year statements agree with stored end and label |
| CPB | 0000016732-20-000111 | 10-K 2020-09-24 | 2020 | 2020-08-02 | 2020-08-02 | Full-year statements agree with stored end and label |
| CPB | 0000016732-21-000103 | 10-K 2021-09-23 | 2021 | 2021-08-01 | 2021-08-01 | Full-year statements agree with stored end and label |
| CPB | 0000016732-22-000093 | 10-K 2022-09-22 | 2022 | 2022-07-31 | 2022-07-31 | Full-year statements agree with stored end and label |
| CPB | 0000016732-23-000109 | 10-K 2023-09-21 | 2023 | 2023-07-30 | 2023-07-30 | Full-year statements agree with stored end and label |
| CPB | 0000016732-24-000130 | 10-K 2024-09-19 | 2024 | 2024-07-28 | 2024-07-28 | Full-year statements agree with stored end and label |
| CPB | 0000016732-25-000112 | 10-K 2025-09-18 | 2025 | 2025-08-03 | 2025-08-03 | Full-year statements agree with stored end and label |
| KO | 0001047469-10-001476 | 10-K 2010-02-26 | 2009 | 2009-12-31 | 2009-12-31 | Full-year statements agree with stored end and label |
| KO | 0001047469-11-001506 | 10-K 2011-02-28 | 2010 | 2010-12-31 | 2010-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-12-000007 | 10-K 2012-02-23 | 2011 | 2011-12-31 | 2011-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-13-000007 | 10-K 2013-02-27 | 2012 | 2012-12-31 | 2012-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-14-000008 | 10-K 2014-02-27 | 2013 | 2013-12-31 | 2013-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-15-000005 | 10-K 2015-02-25 | 2014 | 2014-12-31 | 2014-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-16-000050 | 10-K 2016-02-25 | 2015 | 2015-12-31 | 2015-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-17-000009 | 10-K 2017-02-24 | 2016 | 2016-12-31 | 2016-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-18-000008 | 10-K 2018-02-23 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-19-000014 | 10-K 2019-02-21 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-20-000006 | 10-K 2020-02-24 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-21-000008 | 10-K 2021-02-25 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-22-000009 | 10-K 2022-02-22 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-23-000011 | 10-K 2023-02-21 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-24-000009 | 10-K 2024-02-20 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| KO | 0000021344-25-000011 | 10-K 2025-02-20 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| KO | 0001628280-26-010047 | 10-K 2026-02-20 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-10-171791 | 10-K 2010-07-30 | 2010 | 2010-06-30 | 2010-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-11-200680 | 10-K 2011-07-28 | 2011 | 2011-06-30 | 2011-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-12-316848 | 10-K 2012-07-26 | 2012 | 2012-06-30 | 2012-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-13-310206 | 10-K 2013-07-30 | 2013 | 2013-06-30 | 2013-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-14-289961 | 10-K 2014-07-31 | 2014 | 2014-06-30 | 2014-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-15-272806 | 10-K 2015-07-31 | 2015 | 2015-06-30 | 2015-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-16-662209 | 10-K 2016-07-28 | 2016 | 2016-06-30 | 2016-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-17-014900 | 10-K 2017-08-02 | 2017 | 2017-06-30 | 2017-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-18-019062 | 10-K 2018-08-03 | 2018 | 2018-06-30 | 2018-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-19-027952 | 10-K 2019-08-01 | 2019 | 2019-06-30 | 2019-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-20-034944 | 10-K 2020-07-30 | 2020 | 2020-06-30 | 2020-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-21-039151 | 10-K 2021-07-29 | 2021 | 2021-06-30 | 2021-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001564590-22-026876 | 10-K 2022-07-28 | 2022 | 2022-06-30 | 2022-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0000950170-23-035122 | 10-K 2023-07-27 | 2023 | 2023-06-30 | 2023-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0000950170-24-087843 | 10-K 2024-07-30 | 2024 | 2024-06-30 | 2024-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0000950170-25-100235 | 10-K 2025-07-30 | 2025 | 2025-06-30 | 2025-06-30 | Full-year statements agree with stored end and label |
| MSFT | 0001193125-26-323660 | 10-K 2026-07-29 | 2026 | 2026-06-30 | 2026-06-30 | Full-year statements agree with stored end and label |
| NKE | 0001193125-10-161874 | 10-K 2010-07-20 | 2010 | 2010-05-31 | 2010-05-31 | Full-year statements agree with stored end and label |
| NKE | 0001193125-11-194791 | 10-K 2011-07-22 | 2011 | 2011-05-31 | 2011-05-31 | Full-year statements agree with stored end and label |
| NKE | 0001193125-12-312306 | 10-K 2012-07-24 | 2012 | 2012-05-31 | 2012-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-13-000092 | 10-K 2013-07-23 | 2013 | 2013-05-31 | 2013-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-14-000097 | 10-K 2014-07-25 | 2014 | 2014-05-31 | 2014-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-15-000113 | 10-K 2015-07-23 | 2015 | 2015-05-31 | 2015-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-16-000336 | 10-K 2016-07-21 | 2016 | 2016-05-31 | 2016-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-17-000090 | 10-K 2017-07-20 | 2017 | 2017-05-31 | 2017-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-18-000142 | 10-K 2018-07-25 | 2018 | 2018-05-31 | 2018-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-19-000051 | 10-K 2019-07-23 | 2019 | 2019-05-31 | 2019-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-20-000047 | 10-K 2020-07-24 | 2020 | 2020-05-31 | 2020-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-21-000028 | 10-K 2021-07-20 | 2021 | 2021-05-31 | 2021-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-22-000038 | 10-K 2022-07-21 | 2022 | 2022-05-31 | 2022-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-23-000039 | 10-K 2023-07-20 | 2023 | 2023-05-31 | 2023-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-24-000044 | 10-K 2024-07-25 | 2024 | 2024-05-31 | 2024-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-25-000047 | 10-K 2025-07-17 | 2025 | 2025-05-31 | 2025-05-31 | Full-year statements agree with stored end and label |
| NKE | 0000320187-26-000088 | 10-K 2026-07-15 | 2026 | 2026-05-31 | 2026-05-31 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-10-000006 | 10-K 2010-03-18 | 2010 | 2010-01-31 | 2010-01-31 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-11-000015 | 10-K 2011-03-16 | 2010 | 2011-01-30 | 2011-01-30 | Full-year statement period; EDGAR fy label differs |
| NVDA | 0001045810-12-000013 | 10-K 2012-03-13 | 2011 | 2012-01-29 | 2012-01-29 | Full-year statement period; EDGAR fy label differs |
| NVDA | 0001045810-13-000008 | 10-K 2013-03-12 | 2012 | 2013-01-27 | 2013-01-27 | Full-year statement period; EDGAR fy label differs |
| NVDA | 0001045810-14-000030 | 10-K 2014-03-13 | 2013 | 2014-01-26 | 2014-01-26 | Full-year statement period; EDGAR fy label differs |
| NVDA | 0001045810-15-000036 | 10-K 2015-03-12 | 2015 | 2015-01-25 | 2015-01-25 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-16-000205 | 10-K 2016-03-17 | 2016 | 2016-01-31 | 2016-01-31 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-17-000027 | 10-K 2017-03-01 | 2017 | 2017-01-29 | 2017-01-29 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-18-000010 | 10-K 2018-02-28 | 2018 | 2018-01-28 | 2018-01-28 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-19-000023 | 10-K 2019-02-21 | 2019 | 2019-01-27 | 2019-01-27 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-20-000010 | 10-K 2020-02-20 | 2020 | 2020-01-26 | 2020-01-26 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-21-000010 | 10-K 2021-02-26 | 2021 | 2021-01-31 | 2021-01-31 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-22-000036 | 10-K 2022-03-18 | 2022 | 2022-01-30 | 2022-01-30 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-23-000017 | 10-K 2023-02-24 | 2023 | 2023-01-29 | 2023-01-29 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-24-000029 | 10-K 2024-02-21 | 2024 | 2024-01-28 | 2024-01-28 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-25-000023 | 10-K 2025-02-26 | 2025 | 2025-01-26 | 2025-01-26 | Full-year statements agree with stored end and label |
| NVDA | 0001045810-26-000021 | 10-K 2026-02-25 | 2026 | 2026-01-25 | 2026-01-25 | Full-year statements agree with stored end and label |
| OTEX | 0001193125-09-179839 | 10-K 2009-08-21 | 2009 | 2009-06-30 | 2009-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001193125-10-193608 | 10-K 2010-08-20 | 2010 | 2010-06-30 | 2010-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001193125-11-222831 | 10-K 2011-08-15 | 2011 | 2011-07-07 | 2011-06-30 | Full-year statements correct stored end 7 days late |
| OTEX | 0001002638-12-000011 | 10-K 2012-08-10 | 2012 | 2012-06-30 | 2012-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-13-000010 | 10-K/A 2013-01-25 | 2012 | 2012-06-30 | 2012-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-13-000022 | 10-K 2013-08-01 | 2013 | 2013-06-30 | 2013-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-14-000019 | 10-K/A 2014-02-12 | 2013 | 2013-06-30 | 2013-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-14-000038 | 10-K 2014-07-31 | 2014 | 2014-06-30 | 2014-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-15-000026 | 10-K 2015-07-29 | 2015 | 2015-06-30 | 2015-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-15-000028 | 10-K/A 2015-07-31 | 2015 | 2015-06-30 | 2015-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-16-000080 | 10-K 2016-07-27 | 2016 | 2016-06-30 | 2016-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-17-000032 | 10-K 2017-08-03 | 2017 | 2017-06-30 | 2017-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-18-000022 | 10-K 2018-08-02 | 2018 | 2018-06-30 | 2018-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-19-000014 | 10-K 2019-08-01 | 2019 | 2019-06-30 | 2019-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-20-000026 | 10-K 2020-08-06 | 2020 | 2020-06-30 | 2020-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-21-000029 | 10-K 2021-08-05 | 2021 | 2021-06-30 | 2021-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-22-000029 | 10-K 2022-08-05 | 2022 | 2022-06-30 | 2022-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-23-000022 | 10-K 2023-08-03 | 2023 | 2023-06-30 | 2023-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-24-000052 | 10-K 2024-08-01 | 2024 | 2024-06-30 | 2024-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-25-000053 | 10-K 2025-08-07 | 2025 | 2025-06-30 | 2025-06-30 | Full-year statements agree with stored end and label |
| OTEX | 0001002638-26-000068 | 10-K 2026-08-06 | 2026 | 2026-06-30 | 2026-06-30 | Full-year statements agree with stored end and label |
| QSR | 0001193125-15-072217 | 10-K 2015-03-02 | 2014 | 2014-12-31 | 2014-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001193125-16-481509 | 10-K 2016-02-26 | 2015 | 2015-12-31 | 2015-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001193125-17-048122 | 10-K 2017-02-17 | 2016 | 2016-12-31 | 2016-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-18-000007 | 10-K 2018-02-23 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-19-000005 | 10-K 2019-02-22 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-20-000004 | 10-K 2020-02-21 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-21-000007 | 10-K 2021-02-23 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-22-000018 | 10-K 2022-02-23 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-23-000013 | 10-K 2023-02-22 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-24-000020 | 10-K 2024-02-22 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-25-000087 | 10-K 2025-02-21 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| QSR | 0001618756-26-000017 | 10-K 2026-02-20 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-17-000007 | 40-F 2017-02-15 | 2016 | 2016-12-31 | 2016-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-18-000009 | 40-F 2018-02-15 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-19-000010 | 40-F 2019-02-12 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-20-000010 | 40-F 2020-02-12 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-21-000008 | 40-F 2021-02-17 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-22-000011 | 40-F 2022-02-16 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-23-000011 | 40-F 2023-02-16 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-24-000007 | 40-F 2024-02-13 | 2022 | 2023-12-31 | 2023-12-31 | Full-year statement period; EDGAR fy label differs |
| SHOP | 0001594805-25-000012 | 10-K 2025-02-11 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-25-000039 | 10-K/A 2025-04-29 | 2024 | 2024-06-28 | 2024-06-28 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| SHOP | 0001594805-26-000007 | 10-K 2026-02-11 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| SHOP | 0001594805-26-000011 | 10-K/A 2026-04-29 | 2025 | 2025-06-30 | 2025-06-30 | Stored fallback; no financial facts (Part III amendment); no statement date verified |
| SU | 0001047469-18-001219 | 40-F 2018-03-02 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| SU | 0001047469-19-000800 | 40-F 2019-03-01 | 2018 | 2019-01-01 | 2018-12-31 | Full-year statements correct stored end 1 days late |
| SU | 0001047469-20-001091 | 40-F 2020-02-28 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| SU | 0001047469-21-000459 | 40-F 2021-02-26 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| SU | 0001558370-22-002013 | 40-F 2022-02-25 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| SU | 0001558370-23-002962 | 40-F 2023-03-07 | 2022 | 2023-02-03 | 2022-12-31 | Full-year statements correct stored end 34 days late |
| SU | 0001558370-24-003724 | 40-F 2024-03-22 | 2023 | 2024-02-12 | 2023-12-31 | Full-year statements correct stored end 43 days late |
| SU | 0001558370-25-001644 | 40-F 2025-02-27 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| SU | 0001104659-26-020411 | 40-F 2026-02-26 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-14-000164 | 10-K 2014-03-26 | 2013 | 2013-12-31 | 2013-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-15-000057 | 10-K 2015-02-27 | 2014 | 2014-12-31 | 2014-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-16-000344 | 10-K 2016-02-24 | 2015 | 2015-12-31 | 2015-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-17-000044 | 10-K 2017-02-16 | 2016 | 2016-12-31 | 2016-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-18-000053 | 10-K 2018-02-15 | 2017 | 2017-12-31 | 2017-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-19-000041 | 10-K 2019-02-14 | 2018 | 2018-12-31 | 2018-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-20-000054 | 10-K 2020-02-13 | 2019 | 2019-12-31 | 2019-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-21-000098 | 10-K 2021-02-16 | 2020 | 2020-12-31 | 2020-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-22-000078 | 10-K 2022-02-15 | 2021 | 2021-12-31 | 2021-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-23-000074 | 10-K 2023-02-14 | 2022 | 2022-12-31 | 2022-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-24-000143 | 10-K 2024-02-13 | 2023 | 2023-12-31 | 2023-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-25-000102 | 10-K 2025-02-13 | 2024 | 2024-12-31 | 2024-12-31 | Full-year statements agree with stored end and label |
| ZTS | 0001555280-26-000011 | 10-K 2026-02-12 | 2025 | 2025-12-31 | 2025-12-31 | Full-year statements agree with stored end and label |

</details>

### Every changed canonical figure

Historical author snapshots are compared as stored decimal strings, including
provenance. No selector is run here and no database rows are written. All 14
filers and every captured current key are compared, not just warned concepts.

| Snapshot | Keys | SHA-256 |
|---|---|---|
| Before | 6680 | `bc3a3105f87419c7923af56363d0749ec0c343e359c84b58906a17edddac3438` |
| After | 6683 | `1e17d01dfcb5ddca579cee773ccff5792183f9ae45bdf6ac4337341889f14b65` |

| Filer / FY / concept | Old value | New value | Old source | New source |
|---|---|---|---|---|
| NVDA / 2014 / cash_and_equivalents | missing | 1151587000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / cash_from_operations | missing | 835146000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / cogs | missing | 1862399000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / depreciation | missing | 239148000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / ebit | missing | 496227000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / gross_profit | missing | 2267763000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / interest_expense | missing | 10443000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / net_income | missing | 439990000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / revenue | missing | 4130162000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / sga | missing | 435702000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / shares_outstanding | missing | 567996734.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / stockholders_equity | missing | 4456398000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| NVDA / 2014 / total_liabilities | missing | 2794496000.000000 | — | 0001045810-14-000030 (10-K 2014-03-13) |
| SHOP / 2022 / capex | missing | 50018000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / cash_and_equivalents | missing | 1649328000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / cash_from_operations | missing | -136448000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / cogs | missing | 2845745000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / current_assets | missing | 6050473000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / current_liabilities | missing | 856008000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / depreciation | missing | 90520000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / ebit | missing | -822299000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / general_and_administrative | missing | 707765000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / gross_profit | missing | 2754119000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / long_term_debt | missing | 913312000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / net_income | missing | -3460418000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / ppe_net | missing | 130821000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / receivables | missing | 273055000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / retained_earnings | missing | -522276000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / revenue | missing | 5599864000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2023 / revenue | 7060000000.000000 | 7060000000.000000 | 0001594805-25-000012 (10-K 2025-02-11) | 0001594805-24-000007 (40-F 2024-02-13) |
| SHOP / 2022 / selling_and_marketing | missing | 1230490000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / sga | missing | 1938255000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / stockholders_equity | missing | 8238889000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / total_assets | missing | 10757151000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |
| SHOP / 2022 / total_liabilities | missing | 2518262000.000000 | — | 0001594805-23-000011 (40-F 2023-02-16) |

The three newly available derived figures were independently checked with Decimal
arithmetic from the stored snapshot operands (no derivation implementation imported):

| Derived figure | Stored operands | Verified result |
|---|---|---|
| NVDA FY2014 total_liabilities | 7250894000.000000 - 4456398000.000000 | 2794496000.000000 |
| SHOP FY2022 total_liabilities | 10757151000.000000 - 8238889000.000000 | 2518262000.000000 |
| SHOP FY2022 sga | 707765000.000000 + 1230490000.000000 | 1938255000.000000 |

34 missing figures are filled; the 35th row changes only SHOP FY2023 revenue
provenance. No existing figure changes value or disappears; no member figure
changes. The 31 removed open-warning keys are NVDA 12 and SHOP 19.

### Every changed score

| Filer / FY / model | Old stored score | New stored score | Formula |
|---|---|---|---|
| NVDA / 2014 / piotroski | 1.000000 | 6.000000 | piotroski_v1 |
| NVDA / 2015 / piotroski | 4.000000 | 8.000000 | piotroski_v1 |
| NVDA / 2014 / sloan | null | -0.057843 | sloan_v1 |
| SHOP / 2022 / altman | null | 11.251825 | altman_v1 |
| SHOP / 2022 / beneish | null | -3.611734 | beneish_v1 |
| SHOP / 2023 / beneish | null | -2.717952 | beneish_v1 |
| SHOP / 2022 / piotroski | 0.000000 | 2.000000 | piotroski_v1 |
| SHOP / 2023 / piotroski | 3.000000 | 7.000000 | piotroski_v1 |
| SHOP / 2022 / sloan | null | -0.275879 | sloan_v1 |
| SHOP / 2023 / sloan | null | -0.073630 | sloan_v1 |

Source-verification limit: the author records a live SEC check for NVDA FY2014
and SHOP FY2022 (40 direct facts and three derived facts). The reviewer did
not repeat provider requests: `docs/CODE_REVIEW.md` forbids them. The saved
live-check script does not itself check the FY2023 provenance-only row.
A reviewer read-only source check confirms that row currently links to
us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax, value
7060000000.000000, in 40-F 0001594805-24-000007; it is not a fresh SEC check.
Production is not updated by this report.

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
(EBIT, gross profit) checked by arithmetic. Live data also shows EDGAR's `fy` 2013 on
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
- Production (T7) has no `prod-recanonicalize` target yet; how it runs there is open.
- Not verified: production data, and filers outside the 14.

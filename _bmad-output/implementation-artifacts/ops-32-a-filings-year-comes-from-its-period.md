# Ops 32: a filing's year comes from the period it reports

Status: ready-for-dev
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

- [ ] T1 Inventory every annual filing's reporting period (all 14 filers). Explain the 16
      disagreements, especially SU and BCE's year ends.
- [ ] T2 Choose the derived period (D-32-3); write the failing tests first.
- [ ] T3 Change both call sites. Check whether AD-3's prose in the architecture spine
      needs a clarifying line ("year = the period the filing reports").
- [ ] T4 Snapshot all current canonical facts and scores, re-canonicalize and re-score on
      dev, diff. Name every CIK to be fetched in ONE message, then verify each changed
      figure against live company facts.
- [ ] T5 Update dispositions and golden entries (confirm each fixture can exercise the
      case first, DoD 6).
- [ ] T6 Browser check; record findings; mutations; PR with the full change list.
- [ ] T7 Production, step by step, after merge.

## Verification

(filled in by T1-T7)

## Review focus

- Every figure in the before/after diff, not only the 31 warnings: the integrity risk is
  silent changes to the 141 figures already shown.
- Whether the derived period is trustworthy for SU and BCE (suspect year ends).
- Both call sites changed the same way (the second is the derivations path).

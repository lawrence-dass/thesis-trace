# Ops 33: restated earlier years follow a published rule

Status: review
Date: 2026-12-07
Issue: #231 (M3). Second of three data-quality stories.

## Intent

Some years are reported only as comparatives inside later annual reports, either because
the original predates XBRL or because the original tagged the figure under a concept the
mapping doesn't read. When the company restates those years in between, AD-3 has no rule
to choose between the reports, so the figure stays blank with a warning. Add two rules,
both chosen by Lawrence on 2026-12-07, and publish them on the methodology page.

## Decisions (Lawrence, 2026-12-07)

- **D-33-1: an amendment replaces the filing it amends**, for every year that filing
  carries, not only its own year (AD-3 rule 1a already does this for the current year). A
  10-K/A or 40-F/A amends the same filer's 10-K or 40-F for the same reporting period
  (Ops 32's derived period), filed earlier. Its values are used. The amended filing's
  values for the same concept and period are dropped, never the only candidate.
- **D-33-2: with no original, use the earliest annual report that shows the figure**:
  the prior-year column of the next annual report. That is the closest to "as originally
  filed", and the column the following year's figures sit beside under the same
  accounting, so year-over-year scores compare like with like. Applied after D-33-1.

## Evidence (dev store, measured 2026-12-07; re-measured after Ops 32 + Ops 35, unchanged)

| Filer | Warnings | Expected after this story |
|---|---|---|
| AAPL FY2007-08 | 17 | D-33-1: the 10-K/A of 2010-01-25 replaces the FY2009 10-K of 2009-10-27. FY2008 revenue 37,491M (the FY2010 10-K agrees) |
| KO FY2010, FY2017 | 3 | D-33-2. FY2017 revenue becomes 35,410M (FY2018 10-K), the same figure as the original, which tagged it `SalesRevenueGoodsNet` (unmapped) |
| BCE FY2016 | 2 | D-33-2: FY2017 40-F |
| MSFT FY2009 G&A | 1 | D-33-2: FY2010 10-K, 3,700M |
| NKE FY2008-09 | 11 | D-33-2: FY2010 10-K, the finer of each rounding pair |
| CP FY2008-09 | 9 | D-33-1, then D-33-2: the 40-F/A of 2011-04-04, the finer of each rounding pair |

NKE and CP are rounding pairs, but here they have no original. D-33-2 picks the earlier,
finer report, which is the same value the rounding rule would pick. After this story,
Ops 34 is needed only if any rounding pair is left.

## Acceptance criteria

1. D-33-1 and D-33-2 are implemented as AD-3 rule steps after the "originally filed"
   tier, and the architecture spine's AD-3 text and `canonicalize.py`'s docstring state
   them.
2. The tie used for the ambiguity flag includes the new steps, so a resolved year no
   longer raises a warning. Two DIFFERENT amendments of one filing, or two reports filed
   the same day with different values, still raise one.
3. Re-canonicalized on dev, each warning in the table resolves to the value shown, and
   each is verified against live company facts.
4. A full before/after diff of every canonical fact and score on all 14 filers; every
   change is explained by D-33-1 or D-33-2 and verified (same bar as Ops 32 AC 4-5).
5. The methodology page states both rules in plain language (Ops 4 rule: no story
   numbers), rendered and checked.
6. Literal-value tests (an AAPL-shaped amendment, a KO-shaped restatement, a same-day
   tie that stays flagged); mutating each rule fails a named test.
7. Dispositions updated; `make dq-dispositions` reports them resolved; browser check of
   AAPL, KO, BCE, MSFT, NKE, CP.
8. Checks pass after the last edit; findings recorded; production updated step by step.

## Tasks

- [x] T1 Re-measure the open warnings after Ops 32; update the table.
- [x] T2 Failing tests first; implement D-33-1, then D-33-2.
- [x] T3 Spine + docstring + methodology page text.
- [x] T4 Snapshot, re-canonicalize, re-score, diff; one message naming every CIK; verify.
- [x] T5 Dispositions, golden entries (fixture check first), browser, mutations, PR.
- [ ] T6 Production, step by step, after merge.

## Verification

**T1 (2026-12-07, dev store at aa4cbd4, after Ops 32 + Ops 35).** 43 `ambiguous_selection`
rows `needs_review` (plus 32 resolved, 3 dismissed). By filer: AAPL 17 (FY2007 6, FY2008
11), NKE 11, CP 9, KO 3, BCE 2, MSFT 1 — every one is a row of the table above, and no
other filer has one open. Each expected value is one of the row's recorded candidates
(AAPL FY2008 revenue 37,491M; KO FY2017 revenue 35,410M; MSFT FY2009 G&A 3,700M). Every
row is a two-value tie with no canonical fact written. BCE, CP and KO rows already carry a
13.8b `accepted` disposition; AAPL, MSFT and NKE carry none.

`scripts/ambiguity_candidates.py` (read-only) lists every candidate behind each open
warning. None of the 43 has an originally-filed candidate, so all are D-33-1/D-33-2
cases. Predicted winners match the table: AAPL's 10-K/A replaces the FY2009 10-K's
comparatives; NKE's FY2010 10-K and CP's 40-F/A are the earliest reports and carry the
finer value of every rounding pair; BCE FY2016 equity takes the FY2017 40-F's
`ifrs-full:Equity` 17,854M (priority 0; the same filing's p1 parent-only figure does not
contend). CP's 40-F/A has no original with candidates on file, so D-33-1 drops nothing
there and D-33-2 alone picks it.

**T2.** D-33-1 is a candidate filter (`_amended_originals` + `replaced`); D-33-2 is a
rank key after concept priority, `date.min` in the originally-filed tier, and part of
the tie test (`rank[:4]`). An amendment takes its original's filing date, so two
amendments of one filing still tie. Member facts keep their own selection unchanged: no
`ambiguous_member_selection` row has ever been raised. 7 tests in
`test_canonicalization_restated_years.py`. Mutations, each restored, each caught:

| Mutation | Caught by |
|---|---|
| D-33-1 filter removed | `..._an_amendment_replaces_the_comparatives...`, `..._two_different_amendments...` |
| Any amendment drops its original, with or without a figure | `test_a_part_iii_amendment_displaces_nothing` (+7 existing) |
| Amendment keeps its own date | `test_two_different_amendments_of_one_filing_stay_flagged` |
| Date left out of the tie test (`rank[:3]`) | `test_with_no_original_the_earliest_report_wins`, Part III test |
| Report date ranked before the originally-filed tier | `test_the_earliest_report_never_outranks_an_original` |
| Amendment matched to the first of two originals | `test_an_amendment_matching_two_originals_replaces_neither` |

Full suite after the last edit: 1341 passed; ruff clean.

**T3.** Spine AD-3 gains rules 1b and 2a (consolidated facts only, stated as such);
`canonicalize.py`'s docstring lists both in order. The methodology page had no
source-selection text at all, so every model's page gains "Which report a figure comes
from" (`SourceSelection.tsx`): four rules in plain language, no story numbers. Tested on
an academic model and the reverse DCF (`page.headings.test.tsx`); dropping the section
from one model fails it. Rendered on dev: altman and reverse_dcf at 1728 px, and both in
a 320 px frame with no page or section overflow. vitest 405 passed, eslint clean.

**T4, local half (dev, concepts_v21, `scripts/recanonicalize.py` then `make rescore`, 864
runs).** Every current canonical fact, member fact, score and open warning on all 14
filers, before and after (`.mockups/ops33_snapshot.py`, 6,684 → 6,686 keys):

| Change | Count | Detail |
|---|---|---|
| Shown figure changed value | **0** | |
| Shown figure removed | **0** | |
| Member facts changed | **0** | |
| Figures filled | 45 | the 43 warning keys, each at the table's expected value, plus 2 derived: MSFT FY2009 `sga` 16,579M, NKE FY2009 `total_liabilities` 4,556.5M |
| Warnings closed | 43 | AAPL 17, NKE 11, CP 9, KO 3, BCE 2, MSFT 1; none left open on dev |

Sources: AAPL all 17 from the 10-K/A of 2010-01-25 (0001193125-10-012091); CP all 9
from the 40-F/A of 2011-04-04 (0000950123-11-032464); NKE from the FY2010 10-K
(0001193125-10-161874); KO FY2017 from the FY2018 10-K, FY2010 from the FY2011 10-K;
BCE from the FY2017 40-F; MSFT from the FY2010 10-K.

Scores (old → new), each in a year that gained a figure or whose prior year did: AAPL
Piotroski FY2008 1 → 4, FY2009 3 → 6; AAPL Sloan FY2009 none → -0.045989; CP Piotroski
FY2009 1 → 2, FY2010 3 → 4; KO Altman FY2017 none → 3.435117; KO Beneish FY2017 none →
-2.818448, FY2018 none → -2.527021; KO Piotroski FY2017 5 → 6, FY2018 6 → 7; MSFT
Beneish FY2010 none → -2.612151; NKE Beneish FY2010 none → -3.004633; NKE Piotroski
FY2009 0 → 3, FY2010 5 → 7. The Piotroski rises are missing inputs that previously
counted as unmet signals.

**Live check** (`data.sec.gov` company facts for AAPL 0000320193, NKE 0000320187, CP
0000016875, KO 0000021344, BCE 0000718940, MSFT 0000789019, named before fetching; run
by Lawrence after auto mode refused the fetch): 43 figures match accession, concept,
period end and value, 0 mismatch. For each, the live list of annual reports showing
that year contains no filing made within 200 days of the period end, so no original
exists and D-33-2 applies. The live candidates are exactly the dev candidates, values
included. 2 derived figures checked by arithmetic: MSFT FY2009 SG&A 3,700M + 12,879M =
16,579M; NKE FY2009 total liabilities 13,249.6M - 8,693.1M = 4,556.5M. Recorded as
`engineering-findings.yaml#comparatives_without_an_original_had_no_rule`.

**T5.**
- Dispositions: BCE's 2, CP's 9 and KO's 3 `accepted` entries (14) removed from
  `dispositions_v1.yaml` (with the now-unused precision text), noted in the file as
  Ops 32 noted SHOP's. `make dq-dispositions`: 1 row matched (OTEX), 0 would change. On
  dev the 14 rows are `resolved` by canonicalization, their 13.8b text kept under
  `previous_disposition`; KO FY2017 revenue reads "…now choose 35,410,000,000 from the
  10-K filed 2019-02-21."
- Golden entries: none added. AAPL, KO and MSFT are `pending_fixture`, NKE is not in
  the golden universe, and CP's fixture holds neither of its disagreeing filings. BCE's
  holds both FY2016 40-Fs, but no BCE score moved, so a golden score entry would pin
  nothing. Instead `test_real_bce_fy2016_takes_the_fy2017_40f` runs selection over the
  real BCE fixture (22,346M PP&E, 17,854M equity, both from 0000718940-18-000012; the
  6-K's 18,916M never competes). Leaving the date out of the tie test fails it.
- Browser (dev, 1280 px, every `<details>` open, no page warmed before the rescore):
  all 14 moved scores render at their new values (AAPL Piotroski FY2008 4, FY2009 6,
  Sloan FY2009 -0.05; CP Piotroski FY2009 2, FY2010 4; KO Altman FY2017 3.44, Beneish
  FY2017 -2.82, FY2018 -2.53, Piotroski FY2017 6, FY2018 7; MSFT Beneish FY2010 -2.61;
  NKE Beneish FY2010 -3.00, Piotroski FY2009 3, FY2010 7). "Ambiguous source selection"
  appears on none of AAPL, BCE, CP, KO, MSFT, NKE; the same search finds MSFT's 7
  open "Conflicting sources" rows, so it can fail. The filled figures' filings are
  linked (AAPL's 10-K/A, CP's 40-F/A, KO's FY2018 10-K). No horizontal overflow.
- Ops 34 (#232): no rounding pair is left on dev. Close as not needed after merge,
  once production confirms (T6).
- Ops 35's story set to `done` (merged #236).
- The full suite caught two guards after the T5 edits, both fixed:
  `test_the_shipped_spec_holds_1_reader_facing_disposition` (15 → 1) and the new
  finding added to `CURATED_SECTIONS`. After the last edit: backend 1342 passed, ruff
  clean; vitest 405 passed, eslint clean.

## Review focus

- "The filing it amends" must match one filing exactly; a 10-K/A that amends only Part III
  (CP's April 10-K/As) carries no financial facts and must not displace anything.
- D-33-2 must apply only where no original exists; it must never outrank an original.

### Review Findings (Codex, 2026-12-07)

- [x] [Review][Patch][Blocking] Match the complete derived reporting-period end, not
  just its calendar year (`canonicalize.py`, `_amended_originals`). Reproduced with a
  June original and December amendment in 2009: FY2008 revenue incorrectly became
  37,491M instead of 32,479M. The regression now requires the June original to remain.
- [x] [Review][Patch][Blocking] Limit replacement to the same filed concept and
  period (`canonicalize.py`, `replaced`). Reproduced with 100M closing shares in an
  original and 90M weighted-average shares in its amendment: selection silently
  dropped the preferred 100M measurement and stored 90M. Replacement now matches
  source taxonomy/concept, unit, period start and period end; the regression requires
  100M closing shares from the original.
- [x] [Review][Patch][Should-fix] Make the published report-selection description
  accurate (`SourceSelection.tsx`): source-concept priority precedes report date;
  amendments inherit a uniquely matched original's date; an existing selection stays
  visible if later candidates conflict; these rules cover company-wide figures.
  Checked against `rank`, `report_date`, the ambiguity branch and the separate member
  selector. The existing incremental ambiguity tests preserve the earlier selection.
- [x] [Review][Defer][Should-fix] The diagnostic's claim to apply canonicalization's
  filters is inaccurate (`scripts/ambiguity_candidates.py:68`): it omits issuer and
  accession exclusions and amendment replacement. For example it admits the explicitly
  excluded OTEX FY2009 weighted-average shares source. Left because this diagnostic
  discrepancy is outside the acceptance criteria and does not store or show a figure.

Rejected: an additional real amendment fixture is optional coverage, not an unmet
criterion; AC 6 requires literal amendment tests, which are present. The edge-case
reviewer's period-match and diagnostic findings duplicate the findings above. The
verification-gap and acceptance reviewers found no further code defects; the latter
did not independently repeat the recorded live verification.

Review corrections: `ca4f0c2` fixes period matching; `2dd0b05` fixes measurement
replacement. A read-only comparison on all 14 stored issuers and 5,347 eligible
concept-years found **0 selection changes** from these corrections (one issuer's
amendment matching changed, with no effect on a selected figure). This preserves the
author's recorded 45 filled figures and 14 changed scores. `make dq-dispositions`:
1 matched, 0 would change. No dev/production writes or external-data requests were
made in this review.

Final review checks: `make test` 1,344 passed (one existing golden-fixture warning);
`make lint` clean; `make web-test` 405 passed (39 files); `make web-lint` and
`make web-types` clean. `make web-build` could not complete: after allowing the
configured Google font download, Turbopack's CSS worker still could not bind its
local socket (`Operation not permitted`), including on the escalated retry. All seven
named mutations were repeated, plus the two review regressions: **9/9 caught** and
restored. Row-unpacking failures in the two original tests enforce their exact-one-row
expectation when a mutation suppresses the figure; the other mutations fail named
assertions. The frontend render tests cover the amended wording on both model paths.
GitHub Actions run `47975883797` subsequently passed the frontend lint, 405 tests and
production build on `732287a`; the local build failure is an environment restriction.

Not independently verified: live company facts (the review guide forbids those
requests), the author's original before/after database run and six-company browser
sweep, or production T6. The stored-candidate comparison was read-only. Browser access
was unavailable, so the revised methodology text could not be visually rechecked.
Status stays `review`; production remains after merge. The sprint ledger has no
OPS-33 key and was left unchanged.

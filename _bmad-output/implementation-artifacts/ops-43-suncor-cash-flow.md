# Ops 43: Suncor's cash-flow messages name the actual evidence

Status: done
Date: 2026-12-10
Issue: #248 (M3, blocks #194). Accuracy audit finding 9.

## Intent

Two messages on Suncor's report describe a condition the filing does not have.

1. **The operating-cash-flow warning.** `ifrs-full_v4.yaml` flags the fallback source
   `CashFlowsFromUsedInOperations` `like_for_like: false`, with the reason "reported before
   interest and taxes paid ... it flatters cash flow". Suncor is the only filer that reaches
   that fallback (dev DB, FY2016-2025), and its runs carry the caveat. But Suncor uses the
   tag for its FINAL operating line: FY2025's C$12.781B equals "cash flow provided by
   operating activities" in the filed statement (audit), Suncor separately tags the subtotal
   before working capital (`CashFlowsFromUsedInOperationsBeforeChangesInWorkingCapital`,
   FY2016-2025), and it never tags `CashFlowsFromUsedInOperatingActivities`. The warning is
   the IFRS definition of the tag, not what this filer reports.
2. **The reverse-DCF absence.** Suncor tags no PP&E purchase flow (`capex` note), so
   `valuation/overview.py` leaves `free_cash_flow` None and `reverse_dcf.py` reports "no free
   cash flow for this fiscal year". That reads as a statement about Suncor's cash flow;
   the missing thing is a mapped capex figure (Suncor's statement shows C$5.856B).

**Decisions (Lawrence, 2026-12-10):**
- Drop the warning: after verifying more years against the filed statements, mark the
  fallback like-for-like in a new mapping version, with the evidence in its note.
- Fetch Suncor's (CIK 0000311337) FY2017 and FY2021 statements from www.sec.gov, read-only,
  to confirm the tagged figure equals the final operating line beyond FY2025.

## Boundaries

- New `ifrs-full_v5.yaml` and registry `concepts_v22` (us-gaap_v20 + ifrs-full_v5 +
  derivations_v6). The ONLY change is the `cash_from_operations` fallback's flag, reason
  and note. Re-canonicalizing must reproduce every concepts_v21 figure exactly.
- Mapping Suncor's capex is backlog, not this story. No figure is added or changed.
- Scores do not change; only Suncor's caveats that came from this source go away.
- The reverse-DCF zero-or-negative and other existing reasons keep their wording.
- Ops 45's simplified-proxy label is a separate story.

## Acceptance criteria

1. **Evidence.** For FY2017, FY2021 and FY2025, Suncor's stored
   `CashFlowsFromUsedInOperations` (C$8.966B, C$11.764B, C$12.781B) equals the "cash flow
   provided by operating activities" line of the filed statement. Recorded with document
   links in `engineering-findings.yaml`. If any year does NOT match, stop and ask before
   changing the mapping.
2. **Mapping.** `ifrs-full_v5.yaml` keeps the fallback source with no `like_for_like: false`.
   Its note records the evidence and the rule: a future filer reaching this fallback must be
   checked the same way (the IFRS definition is before interest and taxes). `concepts_v22`
   is registered, and the version history comment says it changes no figure.
3. **No figure moves.** Re-canonicalizing on dev changes no canonical value for any filer
   (row-for-row comparison of concepts_v21 against concepts_v22).
4. **Caveat gone, scores unchanged.** After rescoring on dev, no Suncor run carries the
   operating-cash-flow mismatch reason. Every Suncor aggregate is unchanged, and a run
   whose only caveat was this one becomes `computed`. Every changed run is listed.
5. **Reverse-DCF reason names the missing input.** When free cash flow cannot be formed,
   the reason names which input is unmapped:
   - capex missing: "ThesisTrace has no mapped capital-expenditure figure for this year,
     so it cannot calculate free cash flow";
   - operating cash flow missing: the same shape, naming operating cash flow;
   - both missing: one sentence naming both.
   Other missing operands (market cap, debt, cash) keep the current message. A known
   zero-or-negative free cash flow keeps "free cash flow is zero or negative ...".
6. **Tests with literal expectations** for AC 5's three cases plus the unchanged
   zero-or-negative and other-operand cases, and for AC 2 (the v5 source is not flagged;
   v4 still is, so stored v21 provenance reads as before).
7. **Rendered.** Dev API and browser: /company/SU shows the new reverse-DCF sentence
   ("There is no answer for FY2025: ThesisTrace has no mapped capital-expenditure
   figure ...") and no operating-cash-flow caveat on Sloan. Cameco and BCE (primary tag,
   capex mapped) are unchanged.
8. **Checks after the last edit**: backend suite, ruff, web tests and eslint; mutations of
   the key lines; results in the PR body (`Closes #248`).

## Tasks

- [x] T1 Fetch Suncor FY2017 and FY2021 statements (www.sec.gov, CIK 0000311337); compare
      with the stored values; record the finding (AC 1). Stop if any year disagrees.
      Done 2026-12-10: all agree (FY2016, 2017, 2020, 2021 here; FY2025 by the audit).
      `scripts/verify_operating_cash_flow_line.py`; finding
      `suncor_operating_cash_flow_flagged_by_tag_definition`.
- [x] T2 `ifrs-full_v5.yaml` + `concepts_v22` registry entry; loader/version tests (AC 2, 6).
      `SOURCE_MISMATCH` is built from the CURRENT spec only, so the test compares the v4
      and v5 rule sets directly: v5 = v4 minus exactly the CFO fallback.
- [x] T3 Reverse-DCF reason names the unmapped input; tests with literal strings (AC 5, 6).
      The reason is STORED (`reverse_dcf_runs`), so the store test pins it through the
      real materialize path, and `make prod-reverse-dcf` is added for T8.
- [x] T4 Dev re-canonicalize; row-for-row no-change comparison (AC 3).
- [x] T5 Dev rescore and `make reverse-dcf`; list every Suncor run whose applicability or
      caveat changed; confirm aggregates unchanged (AC 4).
- [x] T6 Dev API and browser check of SU, CCJ and BCE (AC 7); golden page check.
- [x] T7 Checks after the last edit, mutations, PR closing #248, Codex one-liner (AC 8).
- [x] T7b Review round 1 fixes (see "Review round 1"): `make prod-brands` and
      `make prod-segments`, rebuilt and compared on dev; stored-row tests for every
      missing input; the filing-check script compares only a figure from the same filing.
- [x] T8 After merge, with a yes for each step: production deploy, `make prod-recanonicalize`,
      `make prod-brands`, `make prod-segments`, `make prod-rescore`, `make prod-reverse-dcf`,
      then verify on the production API and page (wake the API first, then load twice; see
      the 2026-12-10 learning): SU's valuation reason and Sloan caveat, and Acquired Brands
      still populated on QSR (4 brands), CPB (10) and ZTS (1). Done 2026-12-10, data steps
      BEFORE the deploy; see "Production".

## Production

2026-12-10, merge 6863ed8 (#256). **Order changed from the plan: the three data steps ran
before the deploy.** The new code reads every canonical figure under concepts_v22, so
deploying first would have left all 13 pages without fundamentals and citations until
recanonicalize. The data steps only ADD v22 rows (both supersede lookups are scoped to one
mapping version, `canonicalize.py`), so the live Ops 42 code kept serving v21 throughout,
and Ops 43 has no migration. Each step had its own yes.

1. `make prod-recanonicalize`: v22 rows for all 13 filers; member facts v21 vs v22
   IDENTICAL (162 = 162).
2. `make prod-brands`: CPB, QSR, ZTS written, 0 removed, 0 unresolved. CPB has more rows
   than dev (57 carrying value vs 48): production holds its FY2026 10-K (Kettle Brand
   written down $60.0M), which dev does not.
3. `make prod-segments`: CPB 54 payloads, 0 removed; every segment kind unchanged.
4. Snapshot of all 13 production overviews (read-only), then deploy
   `dep-dcddvqmq1p3s73ehh120`, live 17:23:54Z. Before vs after: **2 differences per filer,
   `footer.mapping_version` v21 -> v22 and the `generation` id**; no figure, band or
   brand changed.
5. `make prod-rescore`: 794 runs (Ops 42's 801 included 7 first-year repairs). After-deploy
   vs after-rescore: SU 20 runs `computed_with_caveat` -> `computed` (Sloan and Piotroski
   FY2016-2025), Beneish drops the cash-flow sentence, the rewards text drops "(with a
   caveat)"; AAPL 11, NVDA 171 and SHOP 54 provenance links now cite the year's own filing
   for the same value (T4's provenance-only rows); every footer's last run. No aggregate or
   band moved for any filer.
6. `make prod-reverse-dcf`: 13 filers on reverse_dcf_v2. After-rescore vs after: **one
   difference, SU's reason**, now "ThesisTrace has no mapped capital-expenditure figure for
   this year, so it cannot calculate free cash flow".

Pages (thesis-trace.vercel.app, each loaded twice after the API was awake): /company/SU
shows the new valuation sentence, Sloan -0.08 with no caveat, Beneish with only the
cost-of-sales and depreciation caveats, versions list concepts_v22 and a 17:40 UTC run;
/company/QSR and /company/CPB render Acquired Brands in full (CPB with the FY2026 write-down).

## Verification

Dev, 2026-12-10:

- **T4 re-canonicalize (concepts_v22).** Member facts: 144 = 144, IDENTICAL. Canonical
  facts: 5,619 = 5,619 rows and **no value differs**. 93 rows cite a different source
  filing for the SAME value: AAPL FY2006-08, NVDA FY2011-13, OTEX FY2010-11, SHOP FY2023,
  all us-gaap, none Suncor. Cause: within one mapping version "an equal re-filed figure
  does not rewrite history" (`canonicalize.py`, retain_current), so concepts_v21 kept its
  2026-11-24 provenance after Ops 32/33 changed the selection rule on 2026-12-07; a new
  version writes every row fresh under the current rule. Not caused by ifrs-full_v5; the
  visible effect is that those years' citation chips point at the rule's filing.
- **T5 rescore + reverse DCF.** `score_snapshot.py compare`: 902 runs before and after,
  30 differences, all Suncor, no aggregate or band changed. Sloan FY2016-2025 and
  Piotroski FY2016-2025 lose the caveat and become `computed`; Beneish FY2016-2025 drops
  the cash-flow sentence and keeps its cost-of-sales and depreciation caveats. No other
  filer changed. Stored reverse DCF (reverse_dcf_v2, the served version): SU FY2025
  "ThesisTrace has no mapped capital-expenditure figure for this year, so it cannot
  calculate free cash flow"; CCJ and BCE still resolve. The superseded reverse_dcf_v1
  row keeps the old wording and is not served (`load_reverse_dcf` filters on the spec).
- **T6 rendered.** API :8001 and browser :3001 from this worktree. /company/SU: the
  valuation card reads "There is no answer for FY2025: ThesisTrace has no mapped
  capital-expenditure figure for this year, so it cannot calculate free cash flow."; the
  Sloan card (-0.08, Low accruals) shows no caveat; the Beneish card keeps only the
  cost-of-sales and depreciation caveats; versions list concepts_v22. /company/CCJ
  (x1.9, 14.1%/yr) and /company/BCE still solve the reverse DCF with the 35-setting
  grid. Golden page check against the dev API: 188 scores read, 0 failed.
- **T7 checks after the last edit.** Backend 1395 passed, ruff clean; web 426 passed,
  eslint clean, tsc clean. `test_ifrs_degradation`'s Suncor test pinned the old caveat on
  Sloan; it now pins the new truth both ways (Sloan not caveated, Beneish still caveated
  for inventories and impairment, no run cites "before interest and taxes").
- **Mutations, all caught:**
  1. v5 flag restored on the CFO fallback -> `test_suncor_operating_cash_flow_fallback_is_like_for_like_from_v5`,
     `test_suncor_runs_are_caveated_only_for_non_comparable_inputs`.
  2. overview passes no missing inputs -> `test_a_filer_whose_model_does_not_apply_still_stores_a_row`.
  3. overview swaps the two labels' operands -> the same store test.
  4. solver keeps "free cash flow" among the other operands -> 4 parametrized
     `test_missing_free_cash_flow_names_the_unmapped_input` cases + the store test.
  5. " or " join becomes " and " -> the both-missing case.
  6. prod `reverse-dcf` runs `scoring.rescore` -> `test_reverse_dcf_materializes_from_stored_facts_on_production`.
  7. `reverse-dcf` dropped from WRITES -> `test_a_write_refuses_without_yes_before_reading_any_credential[reverse-dcf]`.

## Review round 1

Codex (Astra model), 2026-12-10, at e28a975: two blocking findings and one gap. All three
were confirmed against the code and fixed on the branch.

1. **Blocking: brands and segments vanish after the mapping bump.** `brand_figures` and
   `segment_payloads` are stamped with the mapping version and served only for the current
   one (`api/acquired_brands.py`, `segments/store.py`); nothing rebuilt them on production.
   Reproduced on dev before the fix: no concepts_v22 rows, and the QSR overview's Acquired
   Brands read `insufficient_data` / `not_reviewed`, "Nobody has reviewed this company's
   filings for brand-level figures yet", which is false. T6 missed it because SU, CCJ and
   BCE have no brands. Every other version-filtered read is on `canonical_facts`, which
   prod-recanonicalize already rebuilds (grep of `mapping_version ==` across backend).
   Fix: `make prod-brands` / `make prod-segments` (`prod_db.py`, YES=1 guard), in T8.
   Dev after `make brands` + `make segments`: brand_figures v22 178 rows, segment_payloads
   v22 48; v21 vs v22 on every key: 0 only-v21, 0 only-v22, **0 differ**, 178 and 48 matched
   (value, status, reason, period end, unit, caveats, axis; segments also accession and
   member as filed). v21's other 88 brand rows are the superseded `brand_impairment_v1`.
   API: QSR ok/4 brands, CPB ok/10, ZTS ok/1 (KO is genuinely not_reviewed in every
   version). Browser: /company/QSR and /company/CPB render Acquired Brands in full.
2. **Should-fix: caller-level tests for every missing input.** The stored-row test covered
   only missing capex; it is now parametrized over capex, operating cash flow, and both,
   with literal expected reasons.
3. **Gap: the filing-check script matched by year, not filing.** It now reads the stored
   figure's accession and refuses to compare one selected from another filing; a missing
   figure no longer crashes the format string. `__main__` guard added so it can be tested.
   Dev: SU FY2017, FY2021 and FY2025 figures come from their own year's filing, so T1's
   evidence stands.

Checks after the last edit: backend **1404 passed** (+9), ruff clean; frontend unchanged.
Mutations, all caught:

- A. overview mislabels only the cash-flow input -> store test `[operating-cash-flow]` and
  `[both]` (the old capex-only case passed, which is the gap).
- B. prod `brands`/`segments` run `valuation` -> `test_brands_and_segments_materialize_from_stored_facts_on_production[brands, segments]`.
- C. `brands`/`segments` dropped from WRITES -> `test_a_write_refuses_without_yes_before_reading_any_credential[brands, segments]`.
- D. script compares a figure from another filing -> `test_a_statement_is_compared_only_with_a_figure_from_the_same_filing[later-filing]`.

## Review focus

- The mapping change rests on Suncor's statements (T1), not on the tag. Check the
  evidence in the finding and that ifrs-full_v5 differs from v4 only in the CFO fallback.
- T4's 93 provenance-only differences: values identical, explained by Ops 32/33 rules
  meeting rows concepts_v21 retained. Confirm the explanation, not just the count.
- The reverse-DCF reason is stored; production needs `make prod-reverse-dcf` (new) after
  the rescore, or the old sentence stays until the nightly pipeline.
- Round 1's brands/segments fix: check that no OTHER table is stamped with the mapping
  version and served only for the current one, beyond brand_figures and segment_payloads.
- Not verified: any IFRS filer other than Suncor reaching the CFO fallback (none today).

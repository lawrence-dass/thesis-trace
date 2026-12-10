# Ops 42: Beneish's gross-margin index compares like with like

Status: done
Date: 2026-12-09
Issue: closes #247 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

GMI = GM(t-1) / GM(t). `scoring/beneish.py` always rebuilds both margins as
(revenue - cogs) / revenue. Cameco's FY2016 and FY2017 `CostOfSales` leaves out the
depreciation and amortization that its statement deducts separately above gross profit
(FY2017: C$330.345M, filed gross profit **C$436.274M** against a rebuilt C$766.619M). From
FY2018 the two agree to the dollar. So the FY2018 GMI compares an inflated FY2017 margin
with a true FY2018 one: published GMI **2.513784**, M **-1.781360**, a hair below the
-1.78 flag (accuracy audit, Ops 42).

The filer-level guard has a second gap. It accepts a gross-profit fact from ANY year, so
QSR, which filed `GrossProfit` only in FY2012-2014 (its Burger King years), is treated as
validated: its FY2017-2020 Beneish runs show `computed` with no gross-margin caveat,
although `beneish_v1.yaml` names QSR as the case the caveat exists for.

Dev DB, 2026-12-09 (revenue, cogs, gross_profit, every filer and year): revenue - cogs
differs from a filed gross profit only for CCJ FY2016-2017, plus rounding-only
differences at KO FY2017 (C$1M of 22.2B) and SHOP FY2022 (0.1M). The only adjacent pair
with gross profit in one year and not the other is QSR FY2014/2015, and QSR FY2015 has
no cogs, so that pair is unavailable either way.

**Rule (Lawrence, 2026-12-09, "per pair of years"):** for each Beneish year t,
- gross profit known in both t and t-1 (filed, or validly derived): GM = gross_profit / revenue in both;
- gross profit known in neither: GM = (revenue - cogs) / revenue in both, and the run
  carries the gross-margin caveat;
- known in only one: GMI is unavailable (insufficient data), so M is too.

## Boundaries

- New spec `beneish_v2.yaml`; coefficients, threshold, bands and the calibration guard
  are unchanged. `beneish_v1.yaml` stays for stored v1 runs.
- The caveat is decided per pair (the rule above), replacing the any-year filer test.
- No mapping or derivation change. No EDGAR fetch: stored facts and the audit's statement
  figures suffice.
- Other Beneish indices are untouched. The Ops 41 flagged-cost caveat path is unchanged.
- Years that become computable because gross profit was filed while cogs is unmapped
  (NKE FY2012-2017, QSR FY2014) are kept (Lawrence, 2026-12-09). QSR FY2014's flag is
  acquisition-driven; an acquisition-year caveat is backlog, not this story.

## Acceptance criteria

1. **Spec.** `beneish_v2.yaml` states the per-pair rule and the caveat text. The runner,
   the methodology page and anything else naming the current Beneish spec use v2.
2. **Filed margins.** When both years have gross profit, GMI reads `gross_profit` and
   `revenue` for both years, and its recorded inputs say so. CCJ FY2018: GMI **1.430563**,
   M **-2.353301** (band unchanged, "No manipulation flag").
3. **Rebuilt margins.** When neither year has gross profit, GMI is computed as before
   from revenue and cogs and the run is `computed_with_caveat` with the gross-margin
   reason, which stacks with any other reason. QSR FY2017-2020 gain the caveat; their M
   values do not change.
4. **Mixed pair.** Gross profit in exactly one year: GMI is insufficient data and M is
   not computed. Zero denominators and missing operands stay insufficient data.
5. **Unaffected filers.** A filer whose gross profit equals revenue - cogs keeps the same
   GMI (literal regression value). The KO and SHOP rounding cases are reported with their
   before/after values.
6. **Rescore on dev.** Every current Beneish run is on beneish_v2 afterwards (including
   first years a normal rescore skips, if any); every changed M and caveat is listed in
   the finding with its before/after values.
7. **Golden and page checks.** The golden page check passes against the dev API, and
   CCJ FY2017 and FY2018 are pinned to the statement figures in unit tests (literals
   from independent arithmetic). A `render_checks` entry needs all four models'
   independently derived values, which is more than this story's figure; none of the
   existing golden years changes.
8. **Live verification.** Dev API and browser: CCJ FY2018 and QSR FY2019 show the new
   score and caveat. Recorded in `engineering-findings.yaml`.
9. **Checks after the last edit** (`make test`, `make lint`, `make web-test`), with each
   key line mutated and the catching test named in the PR body.

## Tasks

- [x] T1 `beneish_v2.yaml` (rule, caveat text, version); runner and methodology on v2 (AC 1).
- [x] T2 Engine: per-pair GMI basis and per-pair caveat (AC 2-4).
- [x] T3 Unit tests with literal values: CCJ FY2018 filed pair, QSR-shaped rebuilt pair,
      mixed pair, zero denominator, unchanged control (AC 2-5).
- [x] T4 Dev rescore; confirm no beneish_v1 run is still current; list every changed
      run (AC 6).
- [x] T5 Golden data and the page check (AC 7).
- [x] T6 Dev API and browser check of CCJ and QSR; record the finding (AC 8).
- [x] T7 Checks after the last edit, mutations, PR closing #247, Codex one-liner (AC 9).
- [x] T8 After merge, with a yes for each step: production deploy, `make prod-rescore`,
      verify CCJ FY2018 and QSR FY2019 on the production API and page.
      Done 2026-12-10: merged main 3c5798a re-checked first (backend 1386 passed, ruff
      clean). Render deploy dep-dcd1nbp42hec738p7n9g live 03:26:48Z. `make prod-rescore
      YES=1`: 801 runs; stale beneish re-scored for exactly BCE/CCJ/SU 2015, CP 2007,
      OTEX 2006, QSR 2011, SHOP 2014. Production API: CCJ FY2018 -2.353301 and FY2017
      -2.308201; QSR FY2019 -2.403422, computed_with_caveat with the gross-margin reason;
      all 233 Beneish rows across the 13 filers on beneish_v2. Page /company/CCJ: FY2018
      -2.35, FY2017 -2.31, versions list beneish_v2, last pipeline run 03:32Z, with no
      purge, but only on the fourth load (see the 2026-12-10 learning in
      project-context.md).

## Verification

Dev, 2026-12-09 (full list in `engineering-findings.yaml`,
`beneish_gmi_mixed_gross_margin_bases`):

- `make rescore` twice; the second after the stale-run repair. 229/229 current Beneish
  runs on beneish_v2 (7 first years had stayed on v1 after the first pass).
- CCJ FY2018 -1.781360 -> **-2.353301** (GMI 2.513784 -> 1.430563); FY2017 -2.295528 ->
  -2.308201. Both reproduced by independent arithmetic on the stored statement figures,
  which also reproduces the stored v1 values exactly.
- QSR FY2017-2020: M unchanged, now `computed_with_caveat`. CPB and ZTS: M unchanged,
  caveat reworded. KO FY2017/2018: rounding-only changes (+0.000024 / -0.000024).
  SHOP FY2022 GMI 1.093884 and M -3.611734 are unchanged at six places despite
  its 0.1M gross-profit rounding gap; FY2023 GMI 0.987836 and M -2.717952 also stay
  unchanged. Independently checked against stored v1/v2 runs and arithmetic.
- Newly scored, kept: NKE FY2012-2017; QSR FY2014 at -1.054485 (flagged; acquisition).
- Golden page check (CPB, QSR, ZTS): 188 scores read, 0 failed.
- API :8001 and browser :3001: CCJ FY2018 -2.35 / FY2017 -2.31 with GMI sources "Gross
  profit"; QSR's Beneish card shows the caveat.

## Review focus

- `beneish.py`: `rebuilt_margin` and the per-pair caveat. A mixed pair relies on the
  filed path reading the missing gross profit (no explicit raise; M2 covers it).
- `rescore.py`: the Ops 37 repair generalized per model; only the named old version.
- Not verified: production (T8), and a mixed pair on live data (none exists today).
- QSR FY2014's new flag is accepted as model output; check the wording you would want.

### Review findings — 2026-12-09

- [x] **Blocking, AC 1:** `docs/diagrams/03-data-pipeline.md:65` named
  `beneish_v1` as the active scorer spec. `/architecture` renders this source;
  corrected to `beneish_v2`.
- [x] **Should-fix:** `backend/formulas/specs/beneish_v2.yaml:21` published two
  possible margin bases without the neither-year fallback condition, the mixed-pair
  withholding rule or its caveat. The full policy block is not returned by the
  methodology API, so the public explanation was incomplete. Its public description
  now states all three cases and explains the fallback caveat, without changing
  the rule, coefficients or v1. A literal publication test failed before and passes
  after this correction.
- [x] **Should-fix:** `backend/scoring/rescore.py:89` had no command-level regression
  for its new stale-Beneish repair call. The direct helper test remains green when
  that call is deleted, and the existing command test seeds no stale run. Confirmed:
  both old tests pass with that mutation. The new command test seeds only FY2015
  facts; it passes normally and fails `0 == 1` when the repair call is disconnected.
  It also checks the second invocation adds nothing and another issuer/model stays
  untouched. No production calculation or repair logic needed changing.
- [x] **Blocking, AC 5:** the verification identified SHOP FY2022's rounding gap
  without reporting its before/after result; the story also describes both KO
  changes as negative although FY2017 increases by 0.000024. The exact before/after
  GMI and M values for SHOP FY2022/FY2023 and KO FY2017/FY2018 are now recorded
  in the finding, and the KO direction is corrected above.
- [x] **Blocking, AC 8:** the recorded QSR browser check used FY2020, while the
  criterion requires FY2019. Read-only API and expanded browser checks now confirm
  FY2019 M -2.403422 (display -2.40), GMI 0.976654, `computed_with_caveat`, the full
  rebuilt-margin explanation and the cost/revenue citations for FY2019/FY2018.
  The finding records the exact requested year and the isolated review ports.

### Independent review verification

Five separate fixes: `fd07853` (public version reference), `1cdbc41` (published
three-way rule), `d9d5b01` (rescore command regression), `3385e39` (rounding-case
evidence) and `00abda0` (QSR FY2019 verification). No scoring calculation, repair
logic, mapping, migration, coefficient or threshold was changed by review.

A read-only dev transaction confirmed 229 unique current issuer/year Beneish
runs, all on v2. Independent Decimal arithmetic on stored facts matches every
current M, including unavailable results. The full before/after change matrix
matches the finding: CCJ 2017/2018, KO 2017/2018, NKE 2012-2017, QSR 2014 and
2017-2020, CPB 2018-2025 and ZTS 2013-2025. SHOP's rounding cases are explicitly
unchanged at six places. The golden API check read **188 scores, 0 failed**.

Browser checks on the isolated review checkout confirmed the architecture's
Beneish v2 node, the public methodology's three cases, CCJ FY2017/FY2018 score
titles and gross-profit source chips, and QSR FY2019's score, caveat and sources.
Mixed pairs remain fixture-tested because no computable live pair has that shape.

Final post-edit checks: `make test` **1,386 passed**, one existing pending-golden
warning; `make lint` clean; `make web-test` **426 passed in 40 files**;
`make web-lint`, `make web-types` and the production frontend build passed.
All eleven mutations were caught and restored. M6 was removed by the author;
the original eight labels are retained here:

| Mutation | Catching test |
|---|---|
| M1: always rebuild margins | `test_ccj_fy2018_uses_filed_gross_margins_in_both_years` |
| M2: mixed pair rebuilt (`and` to `or`) | `test_gross_profit_in_only_one_year_makes_gmi_unavailable` |
| M3: filed path reads cogs | `test_ccj_fy2017_uses_filed_gross_margins_in_both_years` |
| M4: no rebuilt-margin caveat | `test_no_gross_profit_in_either_year_rebuilds_and_annotates` |
| M5: any year's gross profit validates pair | `test_gross_profit_in_an_unrelated_year_does_not_validate_this_pair` |
| M7: runner uses v1 | `test_zts_beneish_is_flagged_for_a_rebuilt_gross_margin` |
| M8: stale repair matches all versions | `test_rescore_brings_a_stale_first_year_beneish_run_onto_v2` |
| M9: stale Beneish helper skips repair | `test_rescore_brings_a_stale_first_year_beneish_run_onto_v2` |
| R1: disconnect repair from command | `test_rescore_command_repairs_a_genuinely_unscoreable_beneish_year` |
| R2: omit public mixed-pair rule | `test_beneish_publishes_all_three_gross_margin_cases` |
| R3: methodology selects v1 | `test_beneish_publishes_all_three_gross_margin_cases` |

Rejected candidates: v1 reproducibility, zero/missing operands, mixed-pair handling,
input citations and calibration/caveat accumulation conform to the code and tests;
no arithmetic defect was found. The generic declared-input caveat can theoretically
inspect unused cogs, but that path is deliberately unchanged by this story and no
affected live filer was identified. Historical v1 references remain historical.

Status stays `review`; Ops 42 has no sprint-ledger key. Production T8 and the
carried Ops 41 production record were not independently verified during review.
No dev/production writes or external financial-data requests were made.

# Ops 42: Beneish's gross-margin index compares like with like

Status: in-progress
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
7. **Golden and page checks.** Golden entries affected by the change are updated to
   literals reproduced from the statements, and the page check passes. CCJ FY2017 and
   FY2018 are pinned to the statements.
8. **Live verification.** Dev API and browser: CCJ FY2018 and QSR FY2019 show the new
   score and caveat. Recorded in `engineering-findings.yaml`.
9. **Checks after the last edit** (`make test`, `make lint`, `make web-test`), with each
   key line mutated and the catching test named in the PR body.

## Tasks

- [ ] T1 `beneish_v2.yaml` (rule, caveat text, version); runner and methodology on v2 (AC 1).
- [ ] T2 Engine: per-pair GMI basis and per-pair caveat (AC 2-4).
- [ ] T3 Unit tests with literal values: CCJ FY2018 filed pair, QSR-shaped rebuilt pair,
      mixed pair, zero denominator, unchanged control (AC 2-5).
- [ ] T4 Dev rescore; confirm no beneish_v1 run is still current; list every changed
      run (AC 6).
- [ ] T5 Golden data and the page check (AC 7).
- [ ] T6 Dev API and browser check of CCJ and QSR; record the finding (AC 8).
- [ ] T7 Checks after the last edit, mutations, PR closing #247, Codex one-liner (AC 9).
- [ ] T8 After merge, with a yes for each step: production deploy, `make prod-rescore`,
      verify CCJ FY2018 and QSR FY2019 on the production API and page.

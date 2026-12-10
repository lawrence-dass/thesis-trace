# Ops 41: a cost the mapping flags as incomplete never becomes gross profit

Status: done
Date: 2026-12-09
Issue: closes #246 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

Suncor files no gross profit and no cost of sales. Its only `cogs` source is
`ifrs-full:CostOfInventoriesRecognisedAsExpenseDuringPeriod`, which `ifrs-full_v4.yaml`
marks `like_for_like: false`: inventories only, no labour or services. The fundamentals
engine never reads that flag. `_cost_and_gross_profit` (`fundamentals/engine.py:141`)
subtracts it from revenue, and the report shows **C$16.277B "gross profit"** for FY2025
and **68.9¢ "Cost of making what it sold"** (accuracy audit, Ops 41). The scoring runner
already resolves the flag (`scoring/facts.py::load_facts`); the fundamentals read path
does not.

Dev DB, 2026-12-09: SU is the only filer whose `cogs` comes from a flagged source (all
10 years, FY2016-2025). Every other filer's cost is `CostOfSales`,
`CostOfGoodsAndServicesSold` or `CostOfRevenue`.

**Rule (Lawrence, 2026-12-09, option "hide, with reason"):** a cost figure selected from
a source the mapping marks `like_for_like: false` is never shown as cost of revenue and
never used to derive gross profit. Both rows show "not available" with a reason that
says what was filed and why it is not a full cost of sales. The per-dollar card then
splits revenue the way CP's already does (everything else, earnings).

## Boundaries

- No mapping or spec version change: the flag already exists and stays as written.
- Scoring is untouched. Suncor's Piotroski/Beneish margin signals already carry the
  comparability caveat through `load_facts`. Ops 42 owns Cameco's GMI.
- No new "Inventories expensed" row or stage (option B was declined; backlog only).
- A filer with a FILED gross profit keeps it. Only the cost row is withheld then.
  No live filer has that shape.
- The stale docstring line "CP/QSR carry neither cogs" may be corrected in passing. No
  other cleanup.

## Acceptance criteria

1. **One lookup.** The "selected from a flagged source" resolution is one shared helper
   used by both `scoring/facts.py::load_facts` and the overview read path, so the two
   cannot disagree about which facts are flagged.
2. **Engine.** When the year's `cogs` is flagged: the cost bar is absent with
   `NON_COMPARABLE_COST_REASON`, and gross profit is the filed fact if present, else absent
   with the same reason. It is never derived. The rule lives in `_cost_and_gross_profit`,
   so the waterfall, the per-dollar card and both years of the full breakdown follow it.
3. **Per-dollar.** For Suncor's shape the parts are "other" (derived from revenue) and
   earnings, reconciling to exactly 100¢. With a filed gross profit plus a flagged cost,
   `per_dollar` returns None (parts do not sum to revenue) rather than a wrong split.
4. **Unflagged filers unchanged.** Literal regression values for a derived-gross-profit
   filer (CPB's shape), a filed-gross-profit filer, and CP's no-cost shape.
5. **Regression test replaced.** `test_a_filer_with_cogs_but_no_filed_gross_profit_derives_it`
   no longer blesses 52,377 − 36,100. The Suncor-shaped case asserts the new outcome.
6. **API.** `/companies/SU` overview: cost and gross-profit figures carry no value and
   the new reason; the breakdown has no gross-profit row or "Cost of making what it sold"
   step for FY2025 or FY2024.
7. **Live verification.** Dev, in a browser: SU's per-dollar card and full breakdown match
   the filing (C$52.377B gross revenue; no gross-profit or cost-of-sales figure), and
   CPB, BCE and CP render as before. No EDGAR fetch: stored data and the audit's filing
   figures suffice. Recorded in `engineering-findings.yaml`.
8. **Checks after the last edit** (`make test`, `make lint`, `make web-test`), with each
   key line mutated and the catching test named in the PR body.

## Tasks

- [x] T1 Extract the flagged-source lookup from `load_facts` into a shared helper; `load_facts`
      uses it (AC 1). Existing scoring tests stay green.
- [x] T2 Engine rule + reason constant; thread the flagged set through
      `fundamentals_for_facts` and `breakdown_for_facts` (AC 2, 3).
- [x] T3 Unit tests with literal values: Suncor shape, filed-GP-plus-flagged-cost,
      unflagged controls, breakdown prior year (AC 3-5).
- [x] T4 Repository passes the flagged set; API test on a seeded SU-shaped issuer (AC 6).
- [x] T5 Frontend: confirm the absent-cost reason renders and the CP path labels fit
      Suncor; a test only if a component changes.
- [x] T6 Dev browser check of SU, CPB, BCE, CP; record the finding (AC 7).
- [x] T7 Checks after the last edit, mutations, PR closing #246, Codex one-liner (AC 8).
- [x] T8 After merge, with a yes for each step: production deploy, then verify SU on the
      production API and page (read path only; no rescore needed).
      Done 2026-12-09: Render deploy dep-dccultrrjlhs73eotha0 (685e3d9) live 23:58:56Z, no
      migration. Production API: SU per-dollar 88.7 / 11.3 (was 68.9 / 19.8 / 11.3 before
      the deploy), the withheld-cost reason present, 16277000000 absent; BCE 31.6/41.8/26.6
      and CP 72.5/27.5 unchanged; CPB serves FY2026 (71.9/24.0/4.1, cost still shown).
      Production page /company/SU showed the old split from Next's 1 h cache, then the new
      split and reason at 00:04Z (2026-12-10), with no purge.

## Verification

Recorded in `engineering-findings.yaml` (`fundamentals_derived_gross_profit_from_a_flagged_cost`).
Two things found while implementing, both fixed here: the breakdown rebuilt the latest
year's totals itself, so fixing only the waterfall would have left the derived 16,277M
in the table; and `ABSENT_REASONS` was a fixed map, so Suncor's absent row would have
given CP's "functional expense categories" reason. T5: one wording change, the
"running the business (from revenue)" term no longer says the filer "reports no
cost-of-revenue line". Suite counts and mutations are in the PR body.

## Review focus

- The shared lookup (T1) changes `load_facts`, which every score run uses: a regression
  there would drop comparability caveats on every model.
- `_cost_and_gross_profit` is the single rule for three surfaces; a caller that reads
  `cogs` directly would bypass it (grep `COST_CONCEPT` and `"cogs"`).
- Not verified: the filed-GP-plus-flagged-cost shape on live data (no filer has it).

### Review findings — 2026-12-09

- [x] [Review][Patch] **Should-fix:** keep distinct absence reasons under their own
  years (`frontend/app/components/FundamentalsBreakdown.tsx:120`). With a flagged
  latest year and a no-cost prior year (and the reverse), both values are absent,
  but the renderer merges all five value columns and prints only the latest reason.
  Two new rendered cases reproduce the loss: expected column spans `[2, 2, 1]`,
  received `[5]`. Fixed by merging absent cells only when their reasons agree;
  otherwise each year keeps its own visible reason. Both new cases now pass.
- [x] [Review][Patch] **Blocking:** keep the withheld-cost explanation when there is
  no per-dollar split (`frontend/app/components/Fundamentals.tsx:311`). The supported
  filed-gross-profit-plus-flagged-cost shape correctly returns no split, but the
  explanation is inside `PerDollarView`, so the card loses it. A rendered fixture
  with filed gross profit 20,000M expects the reason once and receives none. The
  filed gross profit itself must remain available. Fixed by rendering the cost
  reason at card level in both split and no-split paths. The new rendered case
  passes and retains the filed 20,000M gross profit and its served 38.2% share.

Rejected candidates (checked independently):

- `false`: optional flag defaults permit misuse, but every production fundamentals
  and breakdown caller supplies the resolved set; no bypassing caller was found.
- `false`: iterator exhaustion in the shared helper is not a current path; both
  callers pass `.all()` lists.
- `false`: invalid flagged numbers could produce different reasons, but no stored
  invalid cost was established; the observed selected values are finite.
- `false`: a future non-inventory flagged cost would need different prose, but the
  current mapping has only the inventory variant flagged for `cogs`.
- `false`: the one-year API fixture does not demonstrate a prior-year resolution
  bug; the shared helper handles every row, and the two-year engine cases pass.
- `false`: a revenue-to-filed-gross-profit breakdown step uses the independently
  filed gross profit, not the withheld inventory cost, and is valid arithmetic.

### Independent review verification

The two fixes are separate commits: `02c38be` (year-specific reasons) and
`27e9b38` (reason without a split). Three new literal rendered cases failed on
the original frontend and pass with the fixes. No backend calculation changed
during review. Status stays `review`; Ops stories have no sprint-ledger key.

Read-only API and browser checks on the isolated review checkout (:8011/:3011):
SU revenue 52,377M, earnings 5,918M, other 46,459M; cost and gross profit absent
with the inventory explanation. The card shows 88.7 / 11.3 cents. The expanded
breakdown has absent gross profit in FY2025 and FY2024, no cost-of-making step,
and all-operating-costs -43,731M / -46,071M. Controls: CPB 69.6 / 24.5 / 5.9,
BCE 31.6 / 41.8 / 26.6, CP 72.5 / 27.5 with its functional-expense explanation.
All four pages were checked with the breakdown expanded. Two additional browser
fixtures render the actual components: distinct absence reasons under their own
years, and a filed 20,000M gross profit with a visible withheld-cost reason and no
per-dollar bar. No live filer has the latter shape.

Final post-edit checks: `make test` **1,373 passed**, one existing pending-golden
warning; `make lint` clean; `make web-test` **426 passed in 40 files**;
`make web-lint` clean; `make web-types` clean. Ten independent mutations were
caught and restored (the eight named in the PR plus two for the review fixes):

| Mutation | Catching test |
|---|---|
| M1: do not withhold flagged cost | `test_a_flagged_cost_is_withheld_and_never_becomes_gross_profit` |
| M2: latest breakdown ignores flag | `test_su_flagged_cost_gives_no_gross_profit_in_either_year` |
| M3: prior breakdown ignores flag | `test_su_flagged_cost_gives_no_gross_profit_in_either_year` |
| M4: remove per-year absent reason | `test_the_absent_reason_follows_each_years_own_cause` |
| M5: ignore flag's fiscal year | `test_the_flag_is_per_year` |
| M6: waterfall ignores flag | `test_a_flagged_cost_is_withheld_and_never_becomes_gross_profit` |
| M7: overview omits flag | `test_overview_withholds_a_cost_the_mapping_flags` |
| M8: shared lookup returns no flags | `test_overview_withholds_a_cost_the_mapping_flags` |
| R1: merge distinct absent reasons | `keeps different absence reasons under their own fiscal years` (both orders) |
| R2: omit card-level cost reasons | `explains a withheld cost even when a filed gross profit prevents a per-dollar split` |

No dev/production writes, external financial-data requests, migration, mapping,
spec, scoring or dependency change was made by the review. The production deploy
and production verification remain T8, after merge and separate approval.

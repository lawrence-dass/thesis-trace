# QSR FY2025 independent baseline evidence

Prepared 2026-12-04 for Story 13.8a, using the local dev store from the worktree
`/Users/lawrence/Documents/projects/ThesisTrace/.worktrees/pr13-8a-review`.

## Literal expectations and comparison

The expectations below were computed independently from stored raw input facts and
the persisted market price. They were calculated and printed **before querying
stored model aggregates or the reverse-DCF result**. All five subsequently matched
the stored results exactly.

| Measure | Independent expectation | Stored result | Comparison |
|---|---:|---:|---|
| Piotroski FY2025 | `6` | `6.000000` | Exact match |
| Altman FY2025 | `1.440319` | `1.440319` | Exact match |
| Sloan FY2025 | `-0.025434` | `-0.025434` | Exact match |
| Beneish FY2025 | `null` / insufficient data | `null` | Match |
| Reverse DCF FY2025 implied growth | `0.1702800542` | `0.1702800542` | Exact match at stored ten decimal places |

Formula versions: `piotroski_v1`, `altman_v1`, `sloan_v1`, `beneish_v1` and
`reverse_dcf_v2`. The linked canonical facts use `concepts_v21`.

## Method and read-only controls

Executed:

```text
make py F=.review_qsr_baseline.py
```

This was a review-only scratch script, removed after verification. Its independent
operands, equations, results and source limits are recorded below.

It creates its own SQLAlchemy async engine. Before connecting, it restricts
`URL.host` to `localhost`, `127.0.0.1` or `::1`. It sets
`connect_args={"server_settings": {"default_transaction_read_only": "on"}}` and
asserts `SHOW transaction_read_only` returns `on`. The executed run printed:

```text
GUARD local host permitted; transaction_read_only=on
```

The script reads only configuration and ORM model definitions from application
code. It does **not** import production scorers, the production formula engine,
the valuation solver, or the display formatter. Arithmetic was implemented in
the scratch script from the formula-spec definitions. The independent bisection
in `backend/tests/test_golden_dataset.py` was used as a reference for the
reverse-DCF equation and stopping rule, without importing that test module.

`ScoreInput` links identify the actual canonical facts used by the current
FY2025 model runs and their selected raw sources. Supplemental prior-year and
reverse-DCF operands come from current canonical rows in the same mapping version.
The script asserts that every linked canonical fact is among those source rows.
For every consumed direct operand it verifies the raw tag, unit, period,
accession, absence of dimensions, and equality between canonical and selected raw
value. Expectations use the **raw values**, not stored components, contributions,
or aggregate results. No `ScoreResult` rows are read.

All consumed QSR operands are directly filed inputs: no consumed canonical fact
has a `derivation`. Thus no derived numerical operand needed reconstruction. The
declared SG&A derivation was assessed independently for missing-input behavior,
as described below.

The script finishes deriving and printing all five expectations before executing
the query for `ScoreRun.aggregate_value` or reading `ReverseDcfRun`. No provider
requests or database writes occurred. No production database was accessed. No
golden or product file was edited.

## Full raw-source operand table

Both source filings are stored as 10-Ks:

| Fiscal year | Accession | Fiscal-year end |
|---|---|---|
| FY2024 | `0001618756-25-000087` | `2024-12-31` |
| FY2025 | `0001618756-26-000017` | `2025-12-31` |

Every row below has source `company_facts`, taxonomy `us-gaap`, and
`dimensions = null`. All monetary values are USD, and shares use unit `shares`.
An em dash in period start denotes an instant fact. Flow periods are January 1
through December 31, and their durations were checked as annual.

The table includes all source operands inspected for the four models and reverse
DCF, including available Beneish operands even though missing inputs prevent an
aggregate M-score.

| FY | Canonical operand | Raw `us-gaap` tag | Value | Unit | Period start | Period end | Accession |
|---|---|---|---:|---|---|---|---|
| 2024 | `net_income` | `ProfitLoss` | 1,445,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `net_income` | `ProfitLoss` | 1,075,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `total_assets` | `Assets` | 24,632,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `total_assets` | `Assets` | 25,615,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `cash_from_operations` | `NetCashProvidedByUsedInOperatingActivities` | 1,503,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `cash_from_operations` | `NetCashProvidedByUsedInOperatingActivities` | 1,714,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `current_assets` | `AssetsCurrent` | 2,282,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `current_assets` | `AssetsCurrent` | 2,830,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `current_liabilities` | `LiabilitiesCurrent` | 2,364,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `current_liabilities` | `LiabilitiesCurrent` | 2,891,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `shares_outstanding` | `CommonStockSharesOutstanding` | 324,426,589 | shares | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `shares_outstanding` | `CommonStockSharesOutstanding` | 346,323,165 | shares | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `long_term_debt` | `LongTermDebtNoncurrent` | 13,455,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `long_term_debt` | `LongTermDebtNoncurrent` | 13,250,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `revenue` | `Revenues` | 8,406,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `revenue` | `Revenues` | 9,434,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `retained_earnings` | `RetainedEarningsAccumulatedDeficit` | 1,860,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `retained_earnings` | `RetainedEarningsAccumulatedDeficit` | 1,795,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `ebit` | `OperatingIncomeLoss` | 2,419,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `ebit` | `OperatingIncomeLoss` | 2,202,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `total_liabilities` | `Liabilities` | 19,789,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `total_liabilities` | `Liabilities` | 20,456,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `capex` | `PaymentsToAcquirePropertyPlantAndEquipment` | 201,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `capex` | `PaymentsToAcquirePropertyPlantAndEquipment` | 265,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `cash_and_equivalents` | `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents` | 1,334,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `cash_and_equivalents` | `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents` | 1,163,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `total_debt` | `LongTermDebt` | 13,642,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `total_debt` | `LongTermDebt` | 13,282,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `receivables` | `AccountsNotesAndLoansReceivableNetCurrent` | 698,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `receivables` | `AccountsNotesAndLoansReceivableNetCurrent` | 794,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `ppe_net` | `PropertyPlantAndEquipmentNet` | 1,179,000,000 | USD | — | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `ppe_net` | `PropertyPlantAndEquipmentNet` | 1,219,000,000 | USD | — | 2025-12-31 | `0001618756-26-000017` |
| 2024 | `depreciation` | `DepreciationAndAmortization` | 264,000,000 | USD | 2024-01-01 | 2024-12-31 | `0001618756-25-000087` |
| 2025 | `depreciation` | `DepreciationAndAmortization` | 301,000,000 | USD | 2025-01-01 | 2025-12-31 | `0001618756-26-000017` |

## Piotroski derivation

Ratios were independently calculated with Decimal arithmetic, rounded to six
decimal places using `ROUND_HALF_EVEN`, as declared by `piotroski_v1.yaml`.

| Ratio | FY2024 | FY2025 |
|---|---:|---:|
| Net income / total assets | 0.058664 | 0.041968 |
| CFO / total assets | — | 0.066914 |
| Noncurrent debt / total assets | 0.546241 | 0.517275 |
| Current assets / current liabilities | 0.965313 | 0.978900 |
| Revenue / total assets | 0.341263 | 0.368300 |

| Signal | Independent result |
|---|---|
| `roa_positive` | Pass |
| `cfo_positive` | Pass |
| `roa_increasing` | Fail |
| `accruals` | Pass |
| `leverage_decreasing` | Pass |
| `current_ratio_increasing` | Pass |
| `shares_not_diluted` | Fail: 346,323,165 > 324,426,589 |
| `gross_margin_increasing` | Insufficient data: no gross-profit input |
| `asset_turnover_increasing` | Pass |

Six passes yield the independent F-score `6`. The missing margin input is not
treated as a filed zero or silently derived from a partial cost base.

## Altman derivation

The equation in `altman_v1.yaml` is:

```text
Z = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 1.0 X5
X1 = (current_assets - current_liabilities) / total_assets
X2 = retained_earnings / total_assets
X3 = ebit / total_assets
X4 = (shares_outstanding × fiscal-year-end close) / total_liabilities
X5 = revenue / total_assets
```

Each ratio and each weighted contribution is rounded to six decimal places with
`ROUND_HALF_EVEN`; the contributions are then summed.

| Component | Independent ratio | Coefficient | Independent contribution |
|---|---:|---:|---:|
| X1 | -0.002381 | 1.2 | -0.002857 |
| X2 | 0.070076 | 1.4 | 0.098106 |
| X3 | 0.085965 | 3.3 | 0.283684 |
| X4 | 1.155144 | 0.6 | 0.693086 |
| X5 | 0.368300 | 1.0 | 0.368300 |

The independent aggregate is `1.440319`.

## Sloan derivation

Per `sloan_v1.yaml`:

```text
average_total_assets = (25,615,000,000 + 24,632,000,000) / 2
                     = 25,123,500,000
accruals = 1,075,000,000 - 1,714,000,000
         = -639,000,000
ratio = -639,000,000 / 25,123,500,000
      = -0.025434  [six decimal places, ROUND_HALF_EVEN]
```

## Beneish insufficient-data derivation

`beneish_v1.yaml` requires all eight indices and declares
`missing_data_policy: insufficient_data`. The local current FY2024 and FY2025
canonical stores contain no `cogs`, `sga`, `gross_profit` or
`selling_and_marketing` facts.

An additional raw-source search inspected the FY2024 and FY2025 original 10-Ks
and the periods ending 2024-12-31 and 2025-12-31 for the mapped source tags:

```text
CostOfRevenue
CostOfGoodsAndServicesSold
SellingGeneralAndAdministrativeExpense
GrossProfit
SellingAndMarketingExpense
```

It found 57 candidate raw rows, all `CostOfGoodsAndServicesSold`, and **zero
undimensioned annual candidates**. The COGS candidates carry sales-channel and,
in many cases, additional segment/product/consolidation dimensions. They cannot
be substituted for a consolidated COGS input.

The declared `sga_general_plus_selling` rule in `derivations_v6.yaml` requires
`general_and_administrative + selling_and_marketing`. QSR has the G&A operand,
but lacks `selling_and_marketing`; the mapping deliberately does not use
`AdvertisingExpense` as its replacement. Therefore SGAI cannot be computed, and
GMI also lacks consolidated COGS. Under the declared missing-data policy, the
independent aggregate expectation is `null`, without needing to fabricate the
missing indices or sum a partial M-score.

## Tiingo market source and independent reverse DCF

The persisted market source is:

| Field | Value |
|---|---|
| Source | `tiingo` |
| Price date | `2025-12-31` |
| USD close | `68.230000` |
| Stored market-price row ID | `e73ee9ce-cc7e-4922-8fa3-f34b5e2b55a9` |

The script independently selects the most recent persisted Tiingo row on or
before the fiscal-year end, within seven days, and asserts that it is the same
row linked by Altman's `ScoreInput`. The selected row is dated on the fiscal-year
end itself. QSR's consumed monetary inputs are USD and no FX input link is
present, so no currency conversion is needed.

Derived reverse-DCF operands:

```text
free_cash_flow = cash_from_operations - capex
               = 1,714,000,000 - 265,000,000
               = 1,449,000,000

market_cap = shares_outstanding × close
           = 346,323,165 × 68.23
           = 23,629,629,547.95

enterprise_value = market_cap + total_debt - cash_and_equivalents
                 = 23,629,629,547.95 + 13,282,000,000 - 1,163,000,000
                 = 35,748,629,547.95
```

Assumptions from `reverse_dcf_v2.yaml`: five explicit forecast years; discount
rate `r = 0.10`; terminal growth `t = 0.025`; perpetuity-growth terminal value;
constant free-cash-flow margin, so free cash flow grows at the same rate `g` as
revenue. The independent equation solved for `g` is:

```text
EV = Σ[k=1..5] FCF0 × (1 + g)^k / (1 + r)^k
     + [FCF0 × (1 + g)^5 × (1 + t) / (r - t)] / (1 + r)^5

FCF0 = 1,449,000,000
EV   = 35,748,629,547.95
r    = 0.10
t    = 0.025
```

The independent bisection uses the declared search interval `[-0.50, 1.00]`,
checks that the root is inside those bounds, permits at most 200 iterations,
and stops once interval width is below `0.0000001`. Its midpoint, rounded to the
stored ten decimal places with `ROUND_HALF_EVEN`, is `0.1702800542`.

Only after computing that expectation did the script read the stored
`reverse_dcf_v2` row. It matched exactly and was confirmed to be FY2025, resolved,
with the same market date/source, discount rate, terminal growth and horizon.

## Final execution evidence and limits

The final run exited zero and printed:

```text
INDEPENDENT EXPECTATIONS BEFORE READING STORED SCORES {'piotroski': '6', 'altman': '1.440319', 'sloan': '-0.025434', 'beneish': None, 'reverse_dcf': '0.1702800542'}
COMPARE piotroski independent 6 stored 6.000000 MATCH True
COMPARE sloan independent -0.025434 stored -0.025434 MATCH True
COMPARE beneish independent None stored None MATCH True
COMPARE altman independent 1.440319 stored 1.440319 MATCH True
COMPARE reverse_dcf independent 0.1702800542 stored 0.1702800542 MATCH True year 2025 source_date 2025-12-31 source tiingo
PASS independent expectations all agree; transaction_read_only=on; no provider requests or writes
```

**This report makes no fresh-provider authenticity claim.** No SEC or Tiingo
request was made. It independently verifies arithmetic and source metadata
against the facts and market row already stored in the local database. It does
not establish that the local raw store is a complete or byte-faithful copy of
the current provider response, independently authenticate those source values
against a fresh filing or quote, or replace a trimmed fixture exercising the
full ingestion/canonicalization/scoring path. It does not verify browser display
formatting or production state.

This report is durable verification evidence separate from product code; it does
not change `phase1_golden.yaml` or claim that the existing FY2023 QSR golden entry
already covers FY2025.

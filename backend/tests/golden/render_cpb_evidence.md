# Independent CPB FY2022–FY2024 score baseline

SELECT-only local database connection with server-side default_transaction_read_only=on; SHOW transaction_read_only verified on. No network providers, scorer imports, formatter imports, stored contributions, or stored aggregate expectations.

Every expectation was derived before selecting stored aggregates. Formula definitions and weights came from the four model v1 YAML specs; arithmetic uses Decimal and ROUND_HALF_EVEN at six ratio places for intermediate divisions. Beneish M sums unrounded coefficient × index products and rounds only the final score; separately rounded display contributions are not operands. Altman rounds its weighted components. SG&A was independently reconstructed from general_and_administrative + selling_and_marketing per derivations_v6. F-score counts passing conditions; unavailable gross margin remains explicitly insufficient_data.

| FY | Piotroski | Altman | Beneish | Sloan |
|---|---:|---:|---:|---:|
| 2022 | 5 | 2.466500 | -2.700457 | -0.035893 |
| 2023 | 7 | 2.624182 | -2.589791 | -0.023800 |
| 2024 | 4 | 1.890526 | -2.498133 | -0.045286 |

Stored-score comparison after independent derivation: 12 of 12 exact matches.

Source validation: each direct source is undimensioned, matches the mapping's declared source tag and unit, and matches the canonical period end; every flow has an annual 350–380 day duration. All monetary operands are USD, all share counts shares. The complete stored GrossProfit inventory for period ends in 2021–2024 is empty; no annual gross-profit input is invented.

Each Piotroski run omits prior-year total_assets, current_assets, current_liabilities and revenue from its ScoreInput links. These necessary operands were obtained from the same concepts_v21 mapping version's raw-source links and are included in the table below; the known under-citation finding is unchanged.

Offline limits: these are independently calculated expectations from stored as-filed raw observations, not a new external SEC filing verification. Source selection follows the existing run links; source tags, annual periods, units and absence of dimensions are checked independently. No fresh provider access was performed.

| FY | Operand | Independent value | Unit | As-filed tag / derivation | Start | End | Accession | Filing date |
|---|---|---:|---|---|---|---|---|---|
| 2021 | cogs | 5665000000.000000 | USD | us-gaap:CostOfGoodsAndServicesSold | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | current_assets | 1695000000.000000 | USD | us-gaap:AssetsCurrent | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | current_liabilities | 1814000000.000000 | USD | us-gaap:LiabilitiesCurrent | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | depreciation | 317000000.000000 | USD | us-gaap:DepreciationDepletionAndAmortization | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | general_and_administrative | 598000000.000000 | USD | us-gaap:GeneralAndAdministrativeExpense | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | long_term_debt | 5010000000.000000 | USD | us-gaap:LongTermDebtAndCapitalLeaseObligations | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | net_income | 1002000000.000000 | USD | us-gaap:NetIncomeLoss | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | ppe_net | 2370000000.000000 | USD | us-gaap:PropertyPlantAndEquipmentNet | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | receivables | 544000000.000000 | USD | us-gaap:AccountsReceivableNetCurrent | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | revenue | 8476000000.000000 | USD | us-gaap:Revenues | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | selling_and_marketing | 817000000.000000 | USD | us-gaap:SellingAndMarketingExpense | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | sga | 1415000000.000000 | USD | sga_general_plus_selling | instant/derived | 2021-08-01 | 0000016732-21-000103 | see operands |
| 2021 | shares_outstanding | 303000000.000000 | shares | us-gaap:WeightedAverageNumberOfSharesOutstandingBasic | 2020-08-03 | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2021 | total_assets | 11734000000.000000 | USD | us-gaap:Assets | instant/derived | 2021-08-01 | 0000016732-21-000103 | 2021-09-23 |
| 2022 | cash_from_operations | 1181000000.000000 | USD | us-gaap:NetCashProvidedByUsedInOperatingActivities | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | cogs | 5935000000.000000 | USD | us-gaap:CostOfGoodsAndServicesSold | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | current_assets | 1963000000.000000 | USD | us-gaap:AssetsCurrent | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | current_liabilities | 2886000000.000000 | USD | us-gaap:LiabilitiesCurrent | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | depreciation | 337000000.000000 | USD | us-gaap:DepreciationDepletionAndAmortization | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | ebit | 1163000000.000000 | USD | us-gaap:OperatingIncomeLoss | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | general_and_administrative | 617000000.000000 | USD | us-gaap:GeneralAndAdministrativeExpense | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | long_term_debt | 3996000000.000000 | USD | us-gaap:LongTermDebtAndCapitalLeaseObligations | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | net_income | 757000000.000000 | USD | us-gaap:NetIncomeLoss | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | ppe_net | 2343000000.000000 | USD | us-gaap:PropertyPlantAndEquipmentNet | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | receivables | 490000000.000000 | USD | us-gaap:AccountsReceivableNetCurrent | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | retained_earnings | 4040000000.000000 | USD | us-gaap:RetainedEarningsAccumulatedDeficit | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | revenue | 8562000000.000000 | USD | us-gaap:Revenues | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | selling_and_marketing | 734000000.000000 | USD | us-gaap:SellingAndMarketingExpense | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | sga | 1351000000.000000 | USD | sga_general_plus_selling | instant/derived | 2022-07-31 | 0000016732-22-000093 | see operands |
| 2022 | shares_outstanding | 301000000.000000 | shares | us-gaap:WeightedAverageNumberOfSharesOutstandingBasic | 2021-08-02 | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | total_assets | 11892000000.000000 | USD | us-gaap:Assets | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2022 | total_liabilities | 8559000000.000000 | USD | us-gaap:Liabilities | instant/derived | 2022-07-31 | 0000016732-22-000093 | 2022-09-22 |
| 2023 | cash_from_operations | 1143000000.000000 | USD | us-gaap:NetCashProvidedByUsedInOperatingActivities | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | cogs | 6440000000.000000 | USD | us-gaap:CostOfGoodsAndServicesSold | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | current_assets | 2061000000.000000 | USD | us-gaap:AssetsCurrent | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | current_liabilities | 2222000000.000000 | USD | us-gaap:LiabilitiesCurrent | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | depreciation | 387000000.000000 | USD | us-gaap:DepreciationDepletionAndAmortization | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | ebit | 1312000000.000000 | USD | us-gaap:OperatingIncomeLoss | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | general_and_administrative | 654000000.000000 | USD | us-gaap:GeneralAndAdministrativeExpense | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | long_term_debt | 4498000000.000000 | USD | us-gaap:LongTermDebtAndCapitalLeaseObligations | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | net_income | 858000000.000000 | USD | us-gaap:NetIncomeLoss | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | ppe_net | 2398000000.000000 | USD | us-gaap:PropertyPlantAndEquipmentNet | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | receivables | 494000000.000000 | USD | us-gaap:AccountsReceivableNetCurrent | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | retained_earnings | 4451000000.000000 | USD | us-gaap:RetainedEarningsAccumulatedDeficit | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | revenue | 9357000000.000000 | USD | us-gaap:Revenues | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | selling_and_marketing | 811000000.000000 | USD | us-gaap:SellingAndMarketingExpense | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | sga | 1465000000.000000 | USD | sga_general_plus_selling | instant/derived | 2023-07-30 | 0000016732-23-000109 | see operands |
| 2023 | shares_outstanding | 299000000.000000 | shares | us-gaap:WeightedAverageNumberOfSharesOutstandingBasic | 2022-08-01 | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | total_assets | 12058000000.000000 | USD | us-gaap:Assets | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2023 | total_liabilities | 8395000000.000000 | USD | us-gaap:Liabilities | instant/derived | 2023-07-30 | 0000016732-23-000109 | 2023-09-21 |
| 2024 | cash_from_operations | 1185000000.000000 | USD | us-gaap:NetCashProvidedByUsedInOperatingActivities | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | cogs | 6665000000.000000 | USD | us-gaap:CostOfGoodsAndServicesSold | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | current_assets | 2190000000.000000 | USD | us-gaap:AssetsCurrent | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | current_liabilities | 3576000000.000000 | USD | us-gaap:LiabilitiesCurrent | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | depreciation | 411000000.000000 | USD | us-gaap:DepreciationDepletionAndAmortization | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | ebit | 1000000000.000000 | USD | us-gaap:OperatingIncomeLoss | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | general_and_administrative | 737000000.000000 | USD | us-gaap:GeneralAndAdministrativeExpense | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | long_term_debt | 5761000000.000000 | USD | us-gaap:LongTermDebtAndCapitalLeaseObligations | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | net_income | 567000000.000000 | USD | us-gaap:NetIncomeLoss | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | ppe_net | 2698000000.000000 | USD | us-gaap:PropertyPlantAndEquipmentNet | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | receivables | 587000000.000000 | USD | us-gaap:AccountsReceivableNetCurrent | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | retained_earnings | 4569000000.000000 | USD | us-gaap:RetainedEarningsAccumulatedDeficit | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | revenue | 9636000000.000000 | USD | us-gaap:Revenues | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | selling_and_marketing | 833000000.000000 | USD | us-gaap:SellingAndMarketingExpense | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | sga | 1570000000.000000 | USD | sga_general_plus_selling | instant/derived | 2024-07-28 | 0000016732-24-000130 | see operands |
| 2024 | shares_outstanding | 298000000.000000 | shares | us-gaap:WeightedAverageNumberOfSharesOutstandingBasic | 2023-07-31 | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | total_assets | 15235000000.000000 | USD | us-gaap:Assets | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |
| 2024 | total_liabilities | 11439000000.000000 | USD | us-gaap:Liabilities | instant/derived | 2024-07-28 | 0000016732-24-000130 | 2024-09-19 |

Market inputs (USD Tiingo close, no FX conversion): FY2022 2022-07-29 49.350000; FY2023 2023-07-28 46.250000; FY2024 2024-07-26 46.750000. Each is the Friday two days before the Sunday fiscal year end.

Full component values and per-model operand lists: cpb-baseline-evidence.json.

# ThesisTrace v1.0 release checklist

**Release recommendation, 8 December 2026. Hold the v1.0 tag until the 11 M3 stories below pass against the release candidate and the Campbell’s FY2026 comparison passes in #194.** The audit found nine major accuracy issues. Splitting the share-count correction from the Piotroski methodology disclosure, and exchangeable equity from short-term debt, gives 11 independently verifiable outcomes. Ops numbers below identify proposed stories. The checkboxes record work still to verify. [Release issue #194](https://github.com/lawrence-dass/thesis-trace/issues/194) · [README PR #240](https://github.com/lawrence-dass/thesis-trace/pull/240)

The BMAD release decision covers four forensic models, near-term debt and maturities, field-level evidence, and reverse DCF. The audit covered 13 production filers and 211 company-years. All 832 served model aggregates reproduced from the inputs selected by the application, including unavailable results. The filing comparisons below show where the selected input, its interpretation, or its label changes what the reader sees. Independent golden expectations covered 13 company-years. D13 identifies nine filers with primary fixtures and four demonstration filers with pending fixtures (AAPL, MSFT, NVDA and KO). NKE is development-only. [BMAD release decision D13](../_bmad-output/planning-artifacts/foundational-decisions.md#d13--what-v10-ships-re-times-d5-keeps-its-end-state-2026-12-07) · [Audit evidence and coverage](v1-release-accuracy-audit.md)

## The 11 release blockers

### Ops 37 — Withhold incomplete Piotroski scores

**Where and impact.** The scorer counts passing tests and the runner assigns the resulting band even when some of the nine inputs are unavailable. In production, 126 of 211 company-years had incomplete tests, and 48 could cross a band boundary depending on the missing results. Seven showed **0, Weak** with all nine tests unavailable: BCE FY2015, CCJ FY2015, CP FY2007, OTEX FY2006, QSR FY2011, SHOP FY2014 and SU FY2015. The number also enters score histories. [Piotroski scorer](../backend/scoring/piotroski.py) · [Score persistence](../backend/scoring/runner.py)

**Proposed fix.** Derive pass, fail and unavailable counts from the nine stored test outcomes. A partially known year shows the range from passes to passes plus unavailable, with a band only when every possible score shares it. A year with all nine tests unavailable shows insufficient data. This is the aggregation rule adopted for Ops 37.

- [ ] Verify all seven empty years show insufficient data on the API and report. For a partial year, trace the same status through history, comparisons, explanations and streaks. A complete year with nine actual failures must still show 0, Weak.

### Ops 38 — Use fiscal-year-end shares in market value

**Where and impact.** The share mappings allow an annual weighted-average EPS count to stand in for a point-in-time count. Shopify FY2025 uses 1,298,955,860 shares at US$160.97. The balance sheet gives 1,225,830,706 Class A plus 78,073,594 Class B shares at year end. At the same close that gives **US$209,889,475,171**, an increase of **US$796,550,386.80**. The input feeds the market-value tile, Altman’s market-equity-to-liabilities component (X4), and reverse DCF. BCE, CPB and KO also selected weighted-average shares in their latest audited years. [Shopify FY2025 balance sheet](https://shopifyinvestors.gcs-web.com/static-files/9e6d9585-2f53-4cff-8582-dfb6b2d9ba7a#page=74) · [US GAAP mapping](../backend/canonicalization/mappings/specs/us-gaap_v20.yaml) · [IFRS mapping](../backend/canonicalization/mappings/specs/ifrs-full_v4.yaml) · [Overview API](../backend/api/repository.py)

**Proposed fix.** Give closing shares and weighted-average shares separate definitions. Reconcile economic classes against the fiscal-year-end filing, match their basis to the price and preserve the source and date. When a supportable closing count is missing, show market value and dependent results as unavailable.

- [ ] Reproduce Shopify’s total from the two filed classes. Reconcile BCE, CPB and KO individually and check every affected consumer in its reporting currency. Use NKE as a development regression case only.

### Ops 39a — Compare dilution on the same split basis

**Where and impact.** The Piotroski dilution test compares raw share counts from successive years. Apple split seven for one in FY2014 and four for one in FY2020. In FY2020 the test compares 4,443,236,000 prior shares with 16,976,763,000 current shares and reports dilution. The comparable prior count is **17,772,944,000**. Shares outstanding fell. [Apple split history](https://investor.apple.com/dividend-history/) · [Dilution comparison](../backend/scoring/piotroski.py)

**Proposed fix.** Align both closing counts to one basis for this comparison using dated corporate-action evidence. Account for counts already restated in a filing. If the basis cannot be established, mark the test unavailable.

- [ ] Pin Apple FY2014 and FY2020 from filed counts and split factors. Check the rule across other covered split years and a year without a split. Verify separately that each historical market value still pairs its price with shares on the same date and basis.

### Ops 39b — Identify the Piotroski implementation as an adaptation

**Where and impact.** The scorer uses closing assets for return on assets (ROA), leverage and asset turnover. It also uses the net change in shares outstanding as a proxy for equity issuance. Repurchases can offset an issuance. Using beginning assets for ROA changes the direction of the **ROA trend test in 20 comparable company-years**. At Zoetis FY2025, closing-asset ROA falls from 17.46% to 17.28%, while beginning-asset ROA rises from 17.40% to 18.78%. [Scorer](../backend/scoring/piotroski.py) · [Versioned definition](../backend/formulas/specs/piotroski_v1.yaml) · [Piotroski’s variable definitions](https://oldschoolvalue.s3.amazonaws.com/email/piotroski-f-score-paper-2002.pdf#page=15)

**Proposed fix.** Call the score a “ThesisTrace adaptation of the Piotroski F-Score” at first mention on the report. Document the three closing-asset denominators and the net-share proxy on the methodology page. Defer a change to beginning assets until its effect on historical scores has been evaluated separately.

- [ ] A reader can identify the adaptation from the report and reproduce the Zoetis direction using the published method. This disclosure introduces no numerical score change. [Report](../frontend/app/company/%5Bticker%5D/CompanyReport.tsx) · [Methodology](../frontend/app/methodology/%5Bmodel%5D/page.tsx)

### Ops 40 — Include Restaurant Brands’ exchangeable units in enterprise value

**Where and impact.** QSR’s FY2025 reverse DCF values consolidated cash flows but counts only listed common equity. Its filing reports **109,356,545** partnership units exchangeable one for one. At US$68.23 they represent **US$7.461B**. Adding these units alone takes enterprise value from about US$35.749B to US$43.210B and implied growth from 17.03% to approximately 21.99%, holding the other audit inputs fixed. [Restaurant Brands FY2025 10-K](https://d18rn0p25nwr6d.cloudfront.net/CIK-0001618756/de75a42e-7e55-4953-9601-d9078e3ba760.html) · [Enterprise-value definition](../backend/formulas/specs/reverse_dcf_v2.yaml) · [Valuation calculation](../backend/valuation/reverse_dcf.py)

**Proposed fix.** Add the economically equivalent units once in the consolidated enterprise-value calculation. Identify common equity and exchangeable units separately so readers can reconcile the total and so the same ownership interest cannot enter again as minority interest.

- [ ] Tie the units, exchange ratio and price to FY2025 evidence. Reproduce their incremental value and the resulting sensitivity grid. Preserve the separate meaning of a common-only market capitalization wherever it is displayed.

### Ops 41 — Correct Suncor’s gross-profit breakdown

**Where and impact.** Suncor FY2025 reports C$52.377B of gross revenue and C$36.100B of inventories expensed. The fundamentals fallback subtracts the latter and calls **C$16.277B** gross profit. The per-dollar card therefore calls **68.9¢** the cost of making what Suncor sold. Inventory expense omits other costs, including labour and services. The IFRS mapping records this restriction, while the fundamentals calculation bypasses it. [Suncor FY2025 statements and Note 14](https://www.sec.gov/Archives/edgar/data/311337/000110465926020411/su-20251231xex99d2.htm) · [Fundamentals calculation](../backend/fundamentals/engine.py) · [Existing regression expectation](../backend/tests/test_fundamentals.py)

**Proposed fix.** Use filed gross profit or a derivation supported by a complete, comparable cost measure. Where neither exists, suppress gross profit and the unsupported cost split. Inventory expense can be displayed under its filed name.

- [ ] Replace the regression expectation that blesses C$16.277B. Check both the full breakdown and the per-dollar card against the filing. Any displayed allocation must reconcile to 100¢ with accurately named categories. [Full breakdown](../frontend/app/components/FundamentalsBreakdown.tsx) · [Per-dollar card](../frontend/app/components/Fundamentals.tsx)

### Ops 42 — Use comparable gross margins in Cameco’s Beneish score

**Where and impact.** The gross-margin index (GMI) reconstructs both margins from revenue less the selected cost tag. Cameco’s FY2017 statement separately deducts C$330.345M of depreciation and amortization above its **C$436.274M** filed gross profit. A guard accepts a gross-profit fact from any year in the company’s history. For FY2018 the published GMI is **2.513784** and M-Score **−1.781360**, close to the −1.78 threshold. Using filed gross margins for both years gives **1.430563** and **−2.353301**, holding other components fixed. The band stays the same. [Cameco FY2017 statement of earnings](https://www.cameco.com/sites/default/files/2024-03/cameco-2017-annual-report.pdf#page=87) · [GMI and validation](../backend/scoring/beneish.py) · [Beneish specification](../backend/formulas/specs/beneish_v1.yaml)

**Proposed fix.** Prefer comparable filed gross profit in both periods. Allow reconstruction only where the cost basis supports it in each period. Record the operands and their sources. Return an unavailable index when a required margin cannot be supported.

- [ ] Pin FY2017 and FY2018 to the statements. Reproduce the FY2018 GMI and isolated score correction at the specified precision. Review other company-years where the selected cost concept changes. Verify missing operands and zero denominators.

### Ops 43 — Make Suncor’s cash-flow messages name the actual evidence

**Where and impact.** Suncor’s FY2025 Sloan warning describes **C$12.781B** of operating cash flow as before interest and taxes. The amount matches the final operating cash-flow line on the statement. The reverse DCF also says there is “no free cash flow” when the missing model input is capex. Suncor filed **C$5.856B** of capital expenditures. On the application’s proxy definition, the filed figures imply **C$6.925B**. [Suncor FY2025 cash-flow statement](https://www.sec.gov/Archives/edgar/data/311337/000110465926020411/su-20251231xex99d2.htm) · [IFRS warning](../backend/canonicalization/mappings/specs/ifrs-full_v4.yaml) · [Reverse-DCF calculation](../backend/valuation/reverse_dcf.py) · [Valuation response](../backend/valuation/overview.py)

**Proposed fix.** Apply the warning only when the actual source subtotal supports it. When capex is unmapped, say “ThesisTrace has no mapped capital-expenditure figure for this year, so it cannot calculate free cash flow.” The C$6.925B figure is filing evidence for the wording correction. Mapping Suncor’s capex is separate backlog work.

- [ ] Check both FY2025 messages in the API and report. Exercise missing capex, missing operating cash flow and a known zero or negative cash-flow result. Each should describe its own condition.

### Ops 44 — Include short-term borrowings in valuation debt

**Where and impact.** Apple FY2026 valuation includes **US$78.114B** of term debt and omits **US$1.997B** of commercial paper. That omission is small against Apple’s equity value. The same mapping can materially understate enterprise value for an issuer financed by short-term borrowing. [Apple FY2026 10-K and debt note](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm) · [Debt mapping](../backend/canonicalization/mappings/specs/us-gaap_v20.yaml) · [Canonical derivations](../backend/canonicalization/mappings/specs/derivations_v6.yaml) · [Valuation operands](../backend/formulas/specs/reverse_dcf_v2.yaml)

**Proposed fix.** Define debt for enterprise value independently from the term-debt measure on the maturity card. Reconcile short-term borrowings, current maturities and long-term borrowings to the debt note. Deduplicate current maturities already included in a reported total, and exclude non-borrowing current liabilities.

- [ ] Tie Apple’s two cited components to US$80.111B. Independently reconcile a second filer for which short-term debt is material, then check the mapping across the release universe. Verify the narrower near-term debt ratio still uses its documented denominator.

### Ops 45 — Label the reverse DCF as a simplified proxy on the valuation card

**Where and impact.** The solver discounts operating cash flow less capex against enterprise value. When operating cash flow already includes interest paid, this cash stream has already paid lenders, while enterprise value includes their claim. The growth rate needed to support the fiscal-year-end price can consequently look higher. [Cash-flow definition and assumptions](../backend/formulas/specs/reverse_dcf_v2.yaml) · [Valuation card](../frontend/app/components/ReverseDcf.tsx)

**Proposed fix.** Put the qualification beside the growth result. Suggested copy: “Simplified estimate using operating cash flow less capital spending. If interest payments have already reduced operating cash flow, the growth needed to support the year-end price can look higher.” Carry the same definition into methodology and the sensitivity explanation. Defer a full free-cash-flow-to-the-firm calculation and its after-tax interest assumption.

- [ ] Check a leveraged US filer and an IFRS filer with a different interest classification. The reader can see the proxy, price date and direction of the limitation where the estimate is displayed. This disclosure alone introduces no change to the solver’s output.

### Ops 46 — Match consolidated earnings with consolidated operating cash flow

**Where and impact.** Coca-Cola FY2025 Sloan uses **US$13.107B** of income attributable to parent shareholders with **US$7.408B** of consolidated operating cash flow. The cash-flow statement starts from **US$13.137B** of consolidated net income. With the same average assets, Sloan changes from **0.055501 to 0.055793**, within the same band. A source priority that mixes the two definitions also impairs comparisons across issuers and years. [Coca-Cola FY2025 10-K](https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm) · [Income mapping](../backend/canonicalization/mappings/specs/us-gaap_v20.yaml) · [Sloan calculation](../backend/scoring/sloan.py)

**Proposed fix.** Keep consolidated income and income attributable to the parent as distinct concepts. Use matched consolidated inputs for accruals. Trace other consumers of the same concept, particularly the Beneish total-accruals component, and preserve explicitly labelled parent earnings where that is the intended measure.

- [ ] Make this the last numerical change. Reproduce Coca-Cola’s corrected Sloan ratio, check a filer with material non-controlling interests and a control where both earnings measures agree. Review every affected score and band before the final release comparison.

## Release acceptance in #194

- [ ] **Add the Campbell’s FY2026 baseline in #194.** The audit’s CPB/QSR/ZTS latest-year check read 192 scores and reported one failure because CPB FY2026 had no independent expectation. Derive the four aggregates, expected gaps and applicable valuation and debt references from the filing and dated market inputs. Record sources, fiscal year, units and rounding in the golden data. Keep the historical switch-year checks. Run the comparison against the candidate API and require zero failures. For the deployed API, use `backend/.venv/bin/python scripts/check_page_against_golden.py https://thesis-trace.onrender.com/api`. [Campbell’s FY2026 10-K](https://www.sec.gov/Archives/edgar/data/16732/000001673226000026/cpb-20260802.htm) · [Golden data](../backend/tests/golden/phase1_golden.yaml) · [Comparison script](../scripts/check_page_against_golden.py)
- [ ] **Correct two README claims in PR #240.** Describe the reverse DCF as a simplified estimate based on the fiscal-year-end close wherever the introduction or feature list says “today’s” or “current” price. Limit the decimal-precision claim to the model calculations and their specified rounding. Source values pass through float conversion and the raw store retains six decimal places. PR #240’s description currently includes `Closes #194`. If the README merges before release verification, change that to `Refs #194` and keep the checklist open through tagging and publication. [README PR](https://github.com/lawrence-dass/thesis-trace/pull/240) · [Ingestion parser](../backend/ingestion/company_facts.py) · [Storage definitions](../backend/app/models.py)
- [ ] **Verify the candidate readers will see.** Record the commit and formula/mapping versions, rebuild affected facts and scores for all affected years, and compare old and new values, bands, missing-data reasons and citations. Explain every changed band. Check the API, report, history, comparison and valuation grid against the same data generation. Include the issuer-year examples above and a sample whose inputs should be unaffected.
- [ ] **Record the release results before tagging.** Run `make test`, `make lint`, `make web-test` and `make web-build` against the intended environment. Repeat the production-universe arithmetic checks for all served scores, available debt shares, per-dollar splits and resolved DCF cells. The pre-fix audit reproduced 832 score rows, 158 debt shares, 13 splits and 420 DCF cells. Record the candidate’s actual counts and explain differences, together with the CPB check result and dated filing comparisons. Tag the verified commit after these checks pass. [Release issue](https://github.com/lawrence-dass/thesis-trace/issues/194) · [Build and test targets](../Makefile)

## Other observations from the audit

The original audit also logged eight evidence and presentation gaps. The table records their disposition so closing the 11 stories does not imply that every historical figure, citation or claim has been independently verified. The two release actions in this table belong to #194 and PR #240. The remaining work can be tracked separately from the agreed M3 stories. [Detailed evidence for findings 10–17](v1-release-accuracy-audit.md#evidence-and-release-quality-gaps)

| Audit finding | Where it occurred | Proposed resolution and disposition |
|---|---|---|
| 10. Incomplete Piotroski citations | All 182 computed current-ratio comparisons omitted the prior-year operands from their cited inputs. Several other two-year signals also omit operands. | Record every operand and year actually read, then verify each displayed comparison can be reproduced from its evidence. Follow-up to the score work. |
| 11. Missing market-value currency and provenance | CP’s tile showed 90.58B without identifying CAD or linking the supporting shares, USD close and FX rate. | Check currency as part of Ops 38. Carry the currency and all three source references into the tile in the evidence follow-up. |
| 12. Sloan methodology attribution | The methodology calls net income less operating cash flow a balance-sheet approach. The origin of the 10% threshold is inconsistent across the spec and public descriptions. | Name the implemented cash-flow variant and attribute the 10% cutoff to ThesisTrace across the card, methodology and spec. Methodology follow-up. |
| 13. Historical facts on current reports | OTEX FY2026 highlights a FY2019 Beneish result, QSR FY2025 highlights FY2020, and CPB FY2026 headlines a FY2016 maturity schedule. | Put the fiscal year and coverage gap beside the decision, move older signals to history, and label maturities with calendar years and the debt basis. CPB Note 14 gives US$533M due in 2027 on a basis including finance leases. Compare like with like. Presentation follow-up. |
| 14. Incomplete accounting validation | The validator can flag genuine financial distress as an identity failure, lacks independent gross-profit and consolidated balance-sheet tie-outs, and can suppress recurring findings. | Add same-period, same-unit, same-scope reconciliations where independent inputs exist. Test a discrepancy that resolves and later recurs. Validation follow-up. |
| 15. Golden coverage lags the live years | Only QSR and ZTS had their latest year in the 13 audited snapshot years. CPB’s advancement breaks the targeted release check. | Fix CPB FY2026 in #194. Retain the dated D13 disclosure for the overall verified and demonstration-filer coverage. |
| 16. Dates, methodology references and release copy | CP’s landing-page update date referred to the issuer record while its report showed the later scoring run. Academic methodology pages give canonical names and plain-text paper references. | Handle the release copy in PR #240. Label the date by its event and link mapped tags and papers from the versioned methodology in a follow-up. |
| 17. Source precision can be lost before scoring | Source parsing and six-decimal raw storage cannot preserve a value such as 0.00000625. The audit found no aggregate mismatch attributable to this. | Narrow the README claim in PR #240. Track lossless source-number ingestion separately and test sub-micro-unit values and adjacent large integers. |

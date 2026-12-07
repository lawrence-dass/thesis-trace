import { expect, it } from "vitest";
import { citationCard, indexCitations, type CitationMap } from "./citations";

it("an earlier derived citation never lists a different filing's current operands", () => {
  const map: CitationMap = {
    facts: [
      { canonical_concept: "total_liabilities", fiscal_year: 2025, accession_number: "new",
        value: 70, unit: "USD", derivation: "assets_minus_equity", source_tag: null, restated: false },
      { canonical_concept: "total_assets", fiscal_year: 2025, accession_number: "new",
        value: 110, unit: "USD", derivation: null, source_tag: "us-gaap:Assets", restated: false },
      { canonical_concept: "stockholders_equity", fiscal_year: 2025, accession_number: "new",
        value: 40, unit: "USD", derivation: null, source_tag: "us-gaap:StockholdersEquity", restated: false },
    ], filings: {}, rules: { assets_minus_equity: { operation: "subtract", operands: ["total_assets", "stockholders_equity"] } },
  };
  const card = citationCard(indexCitations(map), { cik: "21344", accessionNumber: "old",
    canonicalConcept: "total_liabilities", fiscalYear: 2025, derivation: "assets_minus_equity" });
  expect(card.value).toBeNull();
  expect(card.inputs).toEqual([]);
  expect(card.notes.some(n => n.kind === "not_in_map")).toBe(true);
});

it("an API-only rule lists only inputs from the chip's own filing", () => {
  const rule = "fundamentals_v1.gross_profit_from_revenue_minus_cogs";
  const map: CitationMap = {
    facts: [
      { canonical_concept: "revenue", fiscal_year: 2025, accession_number: "new",
        value: "100", unit: "USD", derivation: null, source_tag: "us-gaap:Revenues", restated: false },
      { canonical_concept: "cogs", fiscal_year: 2025, accession_number: "old",
        value: "30", unit: "USD", derivation: null, source_tag: "us-gaap:CostOfRevenue", restated: false },
    ], filings: {}, rules: { [rule]: { operation: "subtract", operands: ["revenue", "cogs"] } },
  };
  const card = citationCard(indexCitations(map), { cik: "21344", accessionNumber: "old",
    canonicalConcept: "gross_profit", fiscalYear: 2025, derivation: rule });
  expect(card.inputs.map((i) => [i.concept, i.value, i.missing])).toEqual([
    ["revenue", null, true],
    ["cogs", "30 USD", false],
  ]);
});

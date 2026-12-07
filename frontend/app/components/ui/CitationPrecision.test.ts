import { describe, expect, it } from "vitest";
import { citationCard, formatFiledValue, indexCitations, type CitationMap } from "./citations";

const accession = "0001628280-26-010047";

function filedCardValue(wireValue: string): string | null {
  // Decimal values from Numeric(28,6), represented as exact JSON strings by the map.
  const fact = JSON.parse(`{
    "canonical_concept":"revenue","fiscal_year":2025,
    "accession_number":"${accession}","value":"${wireValue}","unit":"USD",
    "derivation":null,"source_tag":"us-gaap:Revenues","restated":false
  }`);
  const map: CitationMap = { facts: [fact], filings: {}, rules: {} };
  return citationCard(indexCitations(map), {
    cik: "0000021344", accessionNumber: accession,
    canonicalConcept: "revenue", fiscalYear: 2025,
  }).value;
}

describe("citation map decimal precision", () => {
  it("preserves all six stored decimal digits for a large filed amount", () => {
    expect(filedCardValue("47941000000.123456")).toBe("47,941,000,000.123456 USD");
  });

  it("preserves a stored whole amount above the safe integer limit", () => {
    expect(filedCardValue("9007199254740993.000000")).toBe("9,007,199,254,740,993 USD");
  });

  it("preserves negative fractional amounts and strips only trailing zeroes", () => {
    expect(formatFiledValue("-1234567.001230", "USD")).toBe("-1,234,567.00123 USD");
    expect(formatFiledValue("0.000001", null)).toBe("0.000001");
    expect(formatFiledValue("0.000000", "USD")).toBe("0 USD");
  });
});

/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { FundamentalsBreakdown, type Breakdown } from "./FundamentalsBreakdown";
import { CitationProvider } from "./ui/CitationContext";
import type { CitationMap } from "./ui/citations";

afterEach(cleanup);

const ACC = "0001193125-26-095004";
const data: Breakdown = {
  years: [2025], ebit_derived: true, rows: [{
    kind: "total", key: "ebit", label: "Earnings before interest and tax", from_key: null, to_key: null,
    cells: [{ value: 9482000000, pct_of_revenue: "38.8", reason: null, figure: {
      value: 9482000000, reason: null, as_of: null, source: null,
      provenance: { accession_number: ACC, canonical_concept: "ebit", fiscal_year: 2025,
        derivation: "ebit_pbt_plus_interest" },
    } }], change: null, change_reason: null,
  }],
};
const restated: CitationMap = { filings: {}, rules: {}, facts: [{
  canonical_concept: "ebit", fiscal_year: 2025, accession_number: ACC, value: "9482000000.000000",
  unit: "CAD", derivation: "ebit_pbt_plus_interest", source_tag: null, restated: true,
}] };

it.each([null, restated])("the served canonical rule stays derived when the map cannot supply it: %j", (map) => {
  render(<CitationProvider map={map}><FundamentalsBreakdown data={data} cik="0000718940" /></CitationProvider>);
  const chips = screen.queryAllByRole("button", { name: /ebit.*FY2025.*derived/ , hidden: true });
  expect(chips).toHaveLength(1);
  fireEvent.click(chips[0]);
  const card = screen.getByRole("dialog");
  expect(card.textContent).toContain("Computed by ThesisTrace, not a line in the filing");
  expect(card.textContent).toContain("pre-tax profit + interest expense");
});

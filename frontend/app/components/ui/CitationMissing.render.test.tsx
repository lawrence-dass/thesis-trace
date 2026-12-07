// @vitest-environment jsdom
import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { CitationChip } from "./CitationChip";
import { CitationProvider } from "./CitationContext";

afterEach(cleanup);

it("a missing operand states only that it is absent from current facts", () => {
  render(<CitationProvider map={{ facts: [{ canonical_concept: "total_liabilities", fiscal_year: 2025,
    accession_number: "a", value: 60, unit: "USD", derivation: "assets_minus_equity", source_tag: null, restated: false }],
    filings: {}, rules: { assets_minus_equity: { operation: "subtract", operands: ["total_assets", "stockholders_equity"] } } }}>
    <CitationChip cik="21344" accessionNumber="a" canonicalConcept="total_liabilities" fiscalYear={2025} />
  </CitationProvider>);
  fireEvent.click(screen.getByRole("button", { name: /total_liabilities/ }));
  expect(screen.queryAllByText("not in the current facts")).toHaveLength(2);
  expect(screen.queryByText("not a filed figure this year")).toBeNull();
});

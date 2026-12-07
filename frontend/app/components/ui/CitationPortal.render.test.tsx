// @vitest-environment jsdom
import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { CitationChip } from "./CitationChip";

afterEach(cleanup);

it("the citation dialog escapes an overflow-hidden report card", () => {
  render(<div data-testid="clipping-card" style={{ overflow: "hidden", height: 100 }}>
    <CitationChip cik="21344" accessionNumber="0001628280-26-010047" canonicalConcept="revenue" fiscalYear={2025} />
  </div>);
  fireEvent.click(screen.getByRole("button", { name: /revenue/ }));
  expect(screen.getByTestId("clipping-card").contains(screen.getByRole("dialog"))).toBe(false);
});


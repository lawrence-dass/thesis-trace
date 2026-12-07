// @vitest-environment jsdom
//
// Ops 18b: the citation chip opens a card, and the card closes the three ways the
// approved mockup does (Esc, ✕, a click outside), returning focus to the chip.
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { CitationChip } from "./CitationChip";
import { CitationProvider } from "./CitationContext";
import type { CitationMap } from "./citations";

afterEach(cleanup);

const KO = "0000021344";
const ACC = "0001628280-26-010047";
const MAP: CitationMap = {
  facts: [
    { canonical_concept: "revenue", fiscal_year: 2025, accession_number: ACC, value: 47941000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:Revenues", restated: false },
    { canonical_concept: "net_income", fiscal_year: 2025, accession_number: ACC, value: 13108000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:NetIncomeLoss", restated: false },
  ],
  filings: {
    [ACC]: { form_type: "10-K", filing_date: "2026-02-20", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
             primary_document: "ko-20251231.htm", is_inline_xbrl: true },
  },
  rules: {},
};

function renderTwo() {
  render(
    <CitationProvider map={MAP}>
      <p>
        <CitationChip cik={KO} accessionNumber={ACC} canonicalConcept="revenue" fiscalYear={2025} label="Revenue" />
        <CitationChip cik={KO} accessionNumber={ACC} canonicalConcept="net_income" fiscalYear={2025} label="Net income" />
      </p>
      <span data-testid="outside">elsewhere</span>
    </CitationProvider>,
  );
  return {
    revenue: screen.getByRole("button", { name: /Revenue/ }),
    earnings: screen.getByRole("button", { name: /Net income/ }),
  };
}

describe("CitationChip card", () => {
  it("opens on click with the map's figure, tag and both links", () => {
    const { revenue } = renderTwo();
    expect(revenue.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(revenue);
    expect(revenue.getAttribute("aria-expanded")).toBe("true");
    const card = screen.getByRole("dialog", { name: "Citation: Revenue · FY2025" });
    expect(card.id).toBe(revenue.getAttribute("aria-controls"));
    expect(card.textContent).toContain("47,941,000,000 USD");
    expect(card.textContent).toContain("us-gaap:Revenues");
    expect([...card.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("rel")])).toEqual([
      ["Open the 10-K", "https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm", "noopener noreferrer"],
      ["All files in this filing ↗", "https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/", "noopener noreferrer"],
    ]);
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Close");
  });

  it("Esc closes it and returns focus to the chip", () => {
    const { revenue } = renderTwo();
    fireEvent.click(revenue);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(revenue.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(revenue);
  });

  it("✕ closes it and returns focus to the chip", () => {
    const { revenue } = renderTwo();
    fireEvent.click(revenue);
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(revenue);
  });

  it("a click outside closes it; a click inside does not", () => {
    const { revenue } = renderTwo();
    fireEvent.click(revenue);
    fireEvent.mouseDown(screen.getByRole("dialog"));
    expect(screen.queryByRole("dialog")).not.toBeNull();
    fireEvent.mouseDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opening a second card closes the first", () => {
    const { revenue, earnings } = renderTwo();
    fireEvent.click(revenue);
    fireEvent.click(earnings);
    const open = screen.getAllByRole("dialog");
    expect(open.map((d) => d.getAttribute("aria-label"))).toEqual(["Citation: Net income · FY2025"]);
    expect(revenue.getAttribute("aria-expanded")).toBe("false");
  });
});

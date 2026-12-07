// @vitest-environment jsdom
//
// Ops 24: on a 375 px phone the repayment schedule's citation chip did not fit beside
// label, bar and figure, and the non-wrapping row pushed the whole page sideways
// (AAPL, CP, CPB, KO, MSFT, QSR, ZTS). jsdom has no layout, so these tests pin the
// classes that make the row wrap; the layout itself was checked in a browser
// (story file, Verification).
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MaturityProfileCard, type MaturityProfile } from "./MaturityProfile";

afterEach(cleanup);

const PROFILE: MaturityProfile = {
  fiscal_year: 2026,
  buckets: [
    { canonical_concept: "debt_maturity_year_1", label: "Within 1 year", value: 9990000000,
      accession_number: "0000320193-26-000001", fiscal_year: 2026 },
    { canonical_concept: "debt_maturity_thereafter", label: "After year 5", value: 45510000000,
      accession_number: "0000320193-26-000001", fiscal_year: 2026 },
  ],
  truncated: false,
  truncation_message: null,
  unit: "USD",
  attribution: "As published by the company",
  spec_version: "maturity_profile_v2",
};

function classes(el: HTMLElement): string[] {
  return el.className.split(/\s+/);
}

describe("Repayment schedule rows on a narrow screen", () => {
  it("each row wraps instead of overflowing its card", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const rows = screen.getAllByTestId("maturity-row");
    expect(rows).toHaveLength(2);
    for (const row of rows) {
      expect(classes(row)).toContain("flex-wrap");
    }
  });

  it("the chip sits in a right-aligned wrapper, so a wrapped chip lines up under the figure", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const chips = screen.getAllByTestId("maturity-chip");
    expect(chips).toHaveLength(2);
    for (const chip of chips) {
      expect(classes(chip)).toContain("ml-auto");
      expect(chip.querySelector("button")?.textContent).toContain("FY2026");
    }
  });

  it("the bar keeps a minimum width, so the chip cannot stay on the line by squeezing it to nothing", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    for (const bar of screen.getAllByTestId("maturity-bar")) {
      expect(classes(bar)).toContain("min-w-12");
      expect(classes(bar)).toContain("flex-1");
    }
  });

  it("without a CIK there is no chip and no empty wrapper", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} />);
    expect(screen.queryAllByTestId("maturity-chip")).toHaveLength(0);
    expect(screen.getAllByTestId("maturity-row")).toHaveLength(2);
  });
});

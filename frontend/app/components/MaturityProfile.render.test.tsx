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
  it("every row shares the same columns, so a wrapped chip cannot change one bar's scale", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const rows = screen.getAllByTestId("maturity-row");
    expect(rows).toHaveLength(2);
    const list = rows[0].parentElement!;
    expect(classes(list)).toContain("grid");
    expect(classes(list)).toContain("grid-cols-[6rem_minmax(3rem,1fr)_5rem]");
    expect(classes(list)).toContain("sm:grid-cols-[6rem_minmax(3rem,1fr)_5rem_max-content]");
    for (const row of rows) {
      expect(classes(row)).toContain("grid");
      expect(classes(row)).toContain("grid-cols-subgrid");
      expect(classes(row)).toContain("col-span-full");
    }
  });

  it("the chip sits in a right-aligned wrapper, so a wrapped chip lines up under the figure", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const chips = screen.getAllByTestId("maturity-chip");
    expect(chips).toHaveLength(2);
    for (const chip of chips) {
      expect(classes(chip)).toContain("justify-self-end");
      expect(classes(chip)).toContain("col-span-full");
      expect(classes(chip)).toContain("sm:col-span-1");
      expect(chip.querySelector("button")?.textContent).toContain("FY2026");
    }
  });

  it("the bar's floor comes from the shared column, and no item width class can contradict it", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const rows = screen.getAllByTestId("maturity-row");
    expect(rows).toHaveLength(2);
    // The second column is the bar: at least 3rem, then the remaining space,
    // at both breakpoints.
    const list = classes(rows[0].parentElement!);
    const templates = list.filter((c) => c.includes("grid-cols-["));
    expect(templates).toHaveLength(2);
    for (const t of templates) expect(t).toContain("[6rem_minmax(3rem,1fr)_5rem");
    // A width or flex class on a grid item does nothing here; one left behind
    // would read as if it sized the cell (Ops 24 review).
    for (const row of rows) {
      for (const cell of [...row.children] as HTMLElement[]) {
        expect(classes(cell).filter((c) => /^(w-|min-w-|flex-1|flex-shrink)/.test(c))).toEqual([]);
      }
    }
  });

  it("keeps both filed labels, figures and citation concepts beside their rows", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} cik="0000320193" />);
    const rows = screen.getAllByTestId("maturity-row");
    expect(rows).toHaveLength(2);
    expect(rows[0].children[0].textContent).toBe("Within 1 year");
    expect(rows[0].children[2].textContent).toBe("9.99B");
    expect(rows[0].querySelector("button")?.textContent).toContain("debt_maturity_year_1");
    expect(rows[1].children[0].textContent).toBe("After year 5");
    expect(rows[1].children[2].textContent).toBe("45.51B");
    expect(rows[1].querySelector("button")?.textContent).toContain("debt_maturity_thereafter");
  });

  it("without a CIK there is no chip and no empty wrapper", () => {
    render(<MaturityProfileCard profiles={[PROFILE]} />);
    expect(screen.queryAllByTestId("maturity-chip")).toHaveLength(0);
    expect(screen.getAllByTestId("maturity-row")).toHaveLength(2);
  });
});

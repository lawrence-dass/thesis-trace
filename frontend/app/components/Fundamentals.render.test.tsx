/** @vitest-environment jsdom */

// Ops 19 (#204): the Fundamentals block reads as "out of every $1 of revenue".
// Every expectation is a literal. The cents strings are what the API serves for
// KO FY2025 and CP FY2025 (prod, 2026-12-06); the page must print and size from
// them without computing anything.

import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FundamentalsCard, type Fundamentals, type FundamentalsFigure } from "./Fundamentals";
import { chipButtons } from "./ui/citationChipTestUtils";

afterEach(cleanup);

const CIK = "0000021344";
const ACC = "0001628280-26-010047";

function filed(value: number, concept: string): FundamentalsFigure {
  return {
    value,
    provenance: { accession_number: ACC, canonical_concept: concept, fiscal_year: 2025, derivation: null },
    reason: null,
    as_of: null,
    source: null,
  };
}

function derived(value: number, concept: string, derivation: string): FundamentalsFigure {
  return { ...filed(value, concept), provenance: { ...filed(value, concept).provenance!, derivation } };
}

function absent(reason: string): FundamentalsFigure {
  return { value: null, provenance: null, reason, as_of: null, source: null };
}

const MARKET: FundamentalsFigure = {
  value: 300820000000,
  provenance: null,
  reason: null,
  as_of: "2025-12-31",
  source: "tiingo",
};

const NO_COST = "Not disclosed — this filer reports functional expense categories rather than a cost-of-revenue or gross-profit line.";

function ko(): Fundamentals {
  const cost = filed(18397000000, "cogs");
  const other = derived(16437000000, "other", "fundamentals_v1.other_from_gross_profit_minus_earnings");
  const earnings = filed(13107000000, "net_income");
  return {
    fiscal_year: 2025,
    revenue: filed(47941000000, "revenue"),
    earnings,
    market_value: MARKET,
    waterfall: [],
    per_dollar: {
      parts: [
        { stage: "cost_of_revenue", cents: "38.4", figure: cost },
        { stage: "other", cents: "34.3", figure: other },
        { stage: "earnings", cents: "27.3", figure: earnings },
      ],
      bar: true,
      bar_reason: null,
    },
  };
}

function cp(): Fundamentals {
  const other = derived(10937000000, "other", "fundamentals_v1.other_from_revenue_minus_earnings");
  const earnings = filed(4141000000, "net_income");
  return {
    fiscal_year: 2025,
    revenue: filed(15078000000, "revenue"),
    earnings,
    market_value: MARKET,
    waterfall: [{ stage: "cost_of_revenue", bar_type: "decrease", figure: absent(NO_COST) }],
    per_dollar: {
      parts: [
        { stage: "other", cents: "72.5", figure: other },
        { stage: "earnings", cents: "27.5", figure: earnings },
      ],
      bar: true,
      bar_reason: null,
    },
  };
}

function lossYear(): Fundamentals {
  const earnings = filed(-10, "net_income");
  return {
    fiscal_year: 2025,
    revenue: filed(100, "revenue"),
    earnings,
    market_value: MARKET,
    waterfall: [],
    per_dollar: {
      parts: [
        { stage: "cost_of_revenue", cents: "70.0", figure: filed(70, "cogs") },
        { stage: "other", cents: "40.0", figure: derived(40, "other", "fundamentals_v1.other_from_gross_profit_minus_earnings") },
        { stage: "earnings", cents: "-10.0", figure: earnings },
      ],
      bar: false,
      bar_reason: "One part is zero or negative this year, so a bar of the whole dollar can't show it. The rows below give each part's signed share.",
    },
  };
}

function segments(container: HTMLElement): [string | null, string, string][] {
  const bar = within(container).getByTestId("per-dollar-bar");
  return [...bar.querySelectorAll<HTMLElement>("[data-stage]")].map((s) => [
    s.getAttribute("data-stage"),
    s.style.width,
    s.textContent ?? "",
  ]);
}

/** Each legend row as [name, chip, amount, cents]. Read cell by cell: a row's own
 *  textContent also holds the Term's collapsed definition and the chip card's text. */
function legend(container: HTMLElement): [string, string, string, string][] {
  return within(container)
    .getAllByTestId("legend-row")
    .map((row) => {
      const [, nameCell, amount, cents] = [...row.children] as HTMLElement[];
      const first = nameCell.firstChild;
      const name =
        first instanceof HTMLElement ? (first.querySelector("button")?.textContent ?? "") : (first?.textContent ?? "");
      const chip = (chipButtons(nameCell)[0]?.textContent ?? "").replace("▾", "").trim();
      return [name, chip, amount.textContent ?? "", cents.textContent ?? ""];
    });
}

describe("FundamentalsCard, out of every $1 (Ops 19)", () => {
  it("KO: three segments sized and labelled from the served cents", () => {
    const { container } = render(<FundamentalsCard data={ko()} cik={CIK} companyName="The Coca-Cola Company" />);
    expect(segments(container)).toEqual([
      ["cost_of_revenue", "38.4%", "38.4¢"],
      ["other", "34.3%", "34.3¢"],
      ["earnings", "27.3%", "27.3¢"],
    ]);
    expect(within(container).getByTestId("per-dollar-sentence").textContent).toBe(
      "Out of every $1.00 The Coca-Cola Company brought in, it kept 27.3¢ as earnings.",
    );
    expect(within(container).getByTestId("per-dollar-bar").getAttribute("aria-label")).toBe(
      "Of each dollar of revenue: 38.4 cents cost of making what it sold, 34.3 cents running the business, interest and tax, 27.3 cents kept as earnings",
    );
  });

  it("KO: one legend row per part plus the revenue total, each with its chip", () => {
    const { container } = render(<FundamentalsCard data={ko()} cik={CIK} companyName="The Coca-Cola Company" />);
    expect(legend(container)).toEqual([
      // The chip renders concept and year as separate elements: "cogsFY2025".
      ["Cost of making what it sold", "cogsFY2025", "18.40B", "38.4¢"],
      // The derived part's chip says so (AD-19, D-19-3).
      ["Running the business, interest & tax", "otherFY2025derived", "16.44B", "34.3¢"],
      ["Kept as earnings", "net_incomeFY2025", "13.11B", "27.3¢"],
      ["Revenue", "revenueFY2025", "47.94B", "$1.00"],
    ]);
    // Four legend chips (D-19-3: the derived middle part keeps one).
    const rows = within(container).getAllByTestId("legend-row");
    expect(rows.map((r) => chipButtons(r).length)).toEqual([1, 1, 1, 1]);
  });

  it("KO: market value and the cents caption stay", () => {
    const { container } = render(<FundamentalsCard data={ko()} cik={CIK} companyName="The Coca-Cola Company" />);
    expect(container.textContent).toContain("300.82B");
    expect(container.textContent).toContain("As of 2025-12-31 · tiingo");
    expect(container.textContent).toContain(
      "Cents are each figure ÷ revenue, computed by ThesisTrace from the filed figures (one decimal, so they sum to $1.00).",
    );
  });

  it("CP: two segments, the not-disclosed reason, and the revenue-based definition", () => {
    const { container } = render(<FundamentalsCard data={cp()} cik={CIK} companyName="Canadian Pacific Kansas City Limited" />);
    expect(segments(container)).toEqual([
      ["other", "72.5%", "72.5¢"],
      ["earnings", "27.5%", "27.5¢"],
    ]);
    expect(container.textContent).toContain(NO_COST);
    expect(legend(container)).toHaveLength(3);
    // The middle row's Term names the subtraction actually used.
    expect(container.textContent).toContain("revenue minus earnings");
    expect(container.textContent).not.toContain("gross profit minus earnings");
  });

  it("a loss year: no bar, the reason instead, signed rows and 'lost N¢'", () => {
    const { container } = render(<FundamentalsCard data={lossYear()} cik={CIK} companyName="Example Co" />);
    expect(within(container).queryByTestId("per-dollar-bar")).toBeNull();
    expect(within(container).getByTestId("per-dollar-bar-reason").textContent).toContain("zero or negative");
    expect(within(container).getByTestId("per-dollar-sentence").textContent).toBe(
      "Out of every $1.00 Example Co brought in, it lost 10.0¢.",
    );
    expect(legend(container).map(([name, , , cents]) => [name, cents])).toEqual([
      ["Cost of making what it sold", "70.0¢"],
      ["Running the business, interest & tax", "40.0¢"],
      ["Lost", "-10.0¢"],
      ["Revenue", "$1.00"],
    ]);
  });

  it("a part whose cents are 0.0 keeps its row but gets no segment", () => {
    const data = ko();
    data.per_dollar!.parts = [
      { stage: "cost_of_revenue", cents: "99.0", figure: filed(990, "cogs") },
      { stage: "other", cents: "1.0", figure: derived(10, "other", "fundamentals_v1.other_from_gross_profit_minus_earnings") },
      { stage: "earnings", cents: "0.0", figure: filed(0.4, "net_income") },
    ];
    const { container } = render(<FundamentalsCard data={data} cik={CIK} companyName="Example Co" />);
    expect(segments(container).map(([stage]) => stage)).toEqual(["cost_of_revenue", "other"]);
    expect(legend(container)).toHaveLength(4);
  });

  it("no per_dollar (a stale cached response): filed tiles, no bar, no cents", () => {
    const data = ko();
    delete data.per_dollar;
    const { container } = render(<FundamentalsCard data={data} cik={CIK} companyName="The Coca-Cola Company" />);
    expect(within(container).queryByTestId("per-dollar-bar")).toBeNull();
    expect(within(container).queryByTestId("per-dollar-sentence")).toBeNull();
    expect(container.textContent).toContain("47.94B");
    expect(container.textContent).toContain("13.11B");
    expect(container.textContent).not.toContain("¢");
  });

  it("renders nothing when there is no fundamentals block", () => {
    const { container } = render(<FundamentalsCard data={null} cik={CIK} />);
    expect(container.innerHTML).toBe("");
  });

  it("explains a withheld cost even when a filed gross profit prevents a per-dollar split", () => {
    const reason = "Not shown — this filer reports only the cost of inventories it expensed, which leaves out labour and other service costs. That is not a full cost of sales, so ThesisTrace does not show it as one or work out gross profit from it.";
    const data: Fundamentals = {
      fiscal_year: 2025,
      revenue: filed(52377000000, "revenue"),
      earnings: filed(5918000000, "net_income"),
      market_value: MARKET,
      waterfall: [
        { stage: "cost_of_revenue", bar_type: "decrease", figure: absent(reason) },
        { stage: "gross_profit", bar_type: "total", figure: filed(20000000000, "gross_profit") },
      ],
      per_dollar: null,
      breakdown: {
        years: [2025],
        ebit_derived: false,
        rows: [{
          kind: "total", key: "gross_profit", label: "Gross profit",
          cells: [{ value: 20000000000, pct_of_revenue: "38.2", figure: filed(20000000000, "gross_profit"), reason: null }],
          from_key: null, to_key: null, change: null, change_reason: null,
        }],
      },
    };
    const { container } = render(<FundamentalsCard data={data} />);
    expect(within(container).queryByTestId("per-dollar-bar")).toBeNull();
    expect(within(container).queryAllByText(reason)).toHaveLength(1);
    expect(within(container).queryByText(reason)?.closest("details")).toBeNull();
    const gp = within(container).getByTestId("breakdown-row");
    expect(gp.textContent).toContain("20.00B");
    expect(gp.textContent).toContain("38.2%");
  });
});

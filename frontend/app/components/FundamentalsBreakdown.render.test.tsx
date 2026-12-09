/** @vitest-environment jsdom */

// Ops 20 (#205): "See the full breakdown". Every expectation is a literal. The served
// values are KO's, CP's and ZTS's dev-store figures (story Dev Notes); the page must
// print them with no arithmetic beyond a sign.

import { cleanup, fireEvent, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FundamentalsCard, type Fundamentals, type FundamentalsFigure } from "./Fundamentals";
import type { Breakdown, BreakdownCell, BreakdownRow, BreakdownTotalKey } from "./FundamentalsBreakdown";
import { chipButtons } from "./ui/citationChipTestUtils";

afterEach(cleanup);

const CIK = "0000021344";
const ACC = { 2025: "0000021344-26-000010", 2024: "0000021344-25-000008" } as const;

function fig(value: number, concept: string, year: 2025 | 2024, derivation: string | null = null): FundamentalsFigure {
  return {
    value,
    provenance: { accession_number: ACC[year], canonical_concept: concept, fiscal_year: year, derivation },
    reason: null,
    as_of: null,
    source: null,
  };
}

function cell(value: number, pct: string, figure: FundamentalsFigure | null = null): BreakdownCell {
  return { value, pct_of_revenue: pct, figure, reason: null };
}

const BLANK: BreakdownCell = { value: null, pct_of_revenue: null, figure: null, reason: null };

function total(
  key: BreakdownTotalKey,
  label: string,
  cells: BreakdownCell[],
  change: string | null,
  changeReason: string | null = null,
): BreakdownRow {
  return { kind: "total", key, label, cells, from_key: null, to_key: null, change, change_reason: changeReason };
}

function step(from: BreakdownTotalKey, to: BreakdownTotalKey, label: string, cells: BreakdownCell[]): BreakdownRow {
  return { kind: "step", key: `${from}_to_${to}`, label, cells, from_key: from, to_key: to, change: null, change_reason: null };
}

function card(breakdown: Breakdown | null | undefined): Fundamentals {
  return {
    fiscal_year: 2025,
    revenue: fig(47941000000, "revenue", 2025),
    earnings: fig(13107000000, "net_income", 2025),
    market_value: { value: null, provenance: null, reason: "No price", as_of: null, source: null },
    waterfall: [],
    per_dollar: null,
    breakdown,
  };
}

function totalRow(
  key: BreakdownTotalKey,
  label: string,
  v: [number, string, number, string],
  change: string,
  concept: string = key,
) {
  return total(
    key,
    label,
    [cell(v[0], v[1], fig(v[0], concept, 2025)), cell(v[2], v[3], fig(v[2], concept, 2024))],
    change,
  );
}

const KO: Breakdown = {
  years: [2025, 2024],
  ebit_derived: false,
  rows: [
    totalRow("revenue", "Revenue", [47941000000, "100.0", 47061000000, "100.0"], "1.9"),
    step("revenue", "gross_profit", "Cost of making what it sold", [cell(-18397000000, "-38.4"), cell(-18324000000, "-38.9")]),
    totalRow("gross_profit", "Gross profit", [29544000000, "61.6", 28737000000, "61.1"], "2.8"),
    step("gross_profit", "ebit", "Running the business (SG&A and other operating costs)", [
      cell(-15782000000, "-32.9"),
      cell(-18745000000, "-39.8"),
    ]),
    totalRow("ebit", "Operating profit", [13762000000, "28.7", 9992000000, "21.2"], "37.7"),
    step("ebit", "profit_before_tax", "Interest, investments and other non-operating items (net)", [
      cell(2236000000, "4.7"),
      cell(3094000000, "6.6"),
    ]),
    totalRow("profit_before_tax", "Profit before tax", [15998000000, "33.4", 13086000000, "27.8"], "22.3"),
    step("profit_before_tax", "earnings", "Tax and other items", [cell(-2891000000, "-6.0"), cell(-2455000000, "-5.2")]),
    totalRow("earnings", "Earnings", [13107000000, "27.3", 10631000000, "22.6"], "23.3", "net_income"),
  ],
};

function open(container: HTMLElement): HTMLElement {
  const details = container.querySelector<HTMLDetailsElement>('[data-testid="fundamentals-breakdown"]')!;
  fireEvent.click(details.querySelector("summary")!);
  details.open = true; // jsdom does not toggle <details> on a summary click
  return details;
}

/** Each body row as [header text without chips or Term definitions, ...cell texts]. */
function rows(root: HTMLElement): string[][] {
  return [...root.querySelectorAll<HTMLTableRowElement>('[data-testid="breakdown-row"]')].map((tr) => {
    const th = tr.querySelector("th")!.cloneNode(true) as HTMLElement;
    chipButtons(th).forEach((chip) => chip.closest("span.relative")?.remove());
    th.querySelectorAll('[role="note"]').forEach((note) => note.remove());
    return [th.textContent!.trim(), ...[...tr.querySelectorAll("td")].map((td) => td.textContent!.trim())];
  });
}

describe("See the full breakdown", () => {
  it("keeps the nine-row disclosure between the per-dollar view and market value", () => {
    const data = card(KO);
    data.market_value = { value: 300820000000, provenance: null, reason: null, as_of: "2025-12-31", source: "tiingo" };
    data.per_dollar = {
      parts: [
        { stage: "cost_of_revenue", cents: "38.4", figure: fig(18397000000, "cogs", 2025) },
        {
          stage: "other",
          cents: "34.3",
          figure: fig(16437000000, "other", 2025, "fundamentals_v1.other_from_gross_profit_minus_earnings"),
        },
        { stage: "earnings", cents: "27.3", figure: data.earnings },
      ],
      bar: true,
      bar_reason: null,
    };
    const { container } = render(<FundamentalsCard data={data} cik={CIK} companyName="The Coca-Cola Company" />);
    // Assert presence before opening, so removing the normal caller's disclosure
    // fails an explicit assertion rather than throwing in the open helper.
    expect(container.querySelectorAll('[data-testid="fundamentals-breakdown"]')).toHaveLength(1);
    const details = open(container);
    expect(rows(details)).toHaveLength(9);
    expect(rows(details)[0]).toEqual(["Revenue", "47.94B", "100.0%", "47.06B", "100.0%", "+1.9%"]);
    expect(rows(details)[8]).toEqual(["Earnings", "13.11B", "27.3%", "10.63B", "22.6%", "+23.3%"]);
    const sentence = container.querySelector('[data-testid="per-dollar-sentence"]');
    expect(sentence?.textContent).toBe(
      "Out of every $1.00 The Coca-Cola Company brought in, it kept 27.3¢ as earnings.",
    );
    const marketValue = within(container).queryByText("Market value");
    expect(marketValue).not.toBeNull();
    expect(sentence!.compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(details.compareDocumentPosition(marketValue!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(
      within(container).queryByText(
        "Cents are each figure ÷ revenue, computed by ThesisTrace from the filed figures (one decimal, so they sum to $1.00).",
      ),
    ).not.toBeNull();
  });

  it("keeps the disclosure before market value when there is no per-dollar split", () => {
    const { container } = render(<FundamentalsCard data={card(KO)} cik={CIK} />);
    const details = container.querySelector('[data-testid="fundamentals-breakdown"]');
    const marketValue = within(container).queryByText("Market value");
    expect(details).not.toBeNull();
    expect(marketValue).not.toBeNull();
    expect(details!.compareDocumentPosition(marketValue!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("is a closed native disclosure with a keyboard-reachable summary", () => {
    const { container } = render(<FundamentalsCard data={card(KO)} cik={CIK} companyName="Coca-Cola" />);
    const details = container.querySelector<HTMLDetailsElement>('[data-testid="fundamentals-breakdown"]')!;
    expect(details.tagName).toBe("DETAILS");
    expect(details.open).toBe(false);
    expect(details.hasAttribute("open")).toBe(false);
    const summary = details.querySelector("summary")!;
    expect(summary.textContent).toBe("See the full breakdown");
    expect(summary.className).toContain("focus-visible:outline");
  });

  it("prints KO's nine rows from the served strings, steps signed", () => {
    const { container } = render(<FundamentalsCard data={card(KO)} cik={CIK} />);
    const details = open(container);
    expect([...details.querySelectorAll("thead th")].map((th) => th.textContent)).toEqual([
      "Line",
      "FY2025",
      "% of revenue",
      "FY2024",
      "% of revenue",
      "Change",
    ]);
    expect(rows(details)).toEqual([
      ["Revenue", "47.94B", "100.0%", "47.06B", "100.0%", "+1.9%"],
      ["Cost of making what it sold", "−18.40B", "−38.4%", "−18.32B", "−38.9%", ""],
      ["Gross profit", "29.54B", "61.6%", "28.74B", "61.1%", "+2.8%"],
      ["Running the business (SG&A and other operating costs)", "−15.78B", "−32.9%", "−18.75B", "−39.8%", ""],
      ["Operating profit", "13.76B", "28.7%", "9.99B", "21.2%", "+37.7%"],
      ["Interest, investments and other non-operating items (net)", "+2.24B", "+4.7%", "+3.09B", "+6.6%", ""],
      ["Profit before tax", "16.00B", "33.4%", "13.09B", "27.8%", "+22.3%"],
      ["Tax and other items", "−2.89B", "−6.0%", "−2.46B", "−5.2%", ""],
      ["Earnings", "13.11B", "27.3%", "10.63B", "22.6%", "+23.3%"],
    ]);
  });

  it("describes the signed tax step in the same direction as its displayed amount", () => {
    const { container } = render(<FundamentalsCard data={card(KO)} cik={CIK} />);
    const details = open(container);
    expect(rows(details)).toHaveLength(9);
    expect(rows(details)[7]).toEqual(["Tax and other items", "−2.89B", "−6.0%", "−2.46B", "−5.2%", ""]);
    expect(details.textContent).toContain("Tax and other items is earnings minus profit before tax.");
  });

  it("puts one chip per year on total rows and none on steps", () => {
    const { container } = render(<FundamentalsCard data={card(KO)} cik={CIK} />);
    const details = open(container);
    const trs = [...details.querySelectorAll<HTMLElement>('[data-testid="breakdown-row"]')];
    const chipText = (tr: HTMLElement) => chipButtons(tr).map((c) => c.textContent!.replace("▾", ""));
    expect(chipText(trs[0])).toEqual(["revenueFY2025", "revenueFY2024"]);
    expect(chipText(trs[8])).toEqual(["net_incomeFY2025", "net_incomeFY2024"]);
    for (const tr of trs.filter((t) => t.dataset.kind === "step")) expect(chipButtons(tr)).toHaveLength(0);
    expect(chipButtons(details)).toHaveLength(10);
  });

  it("CP: an absent gross profit says why, and one step spans all operating costs", () => {
    const NO_COST =
      "Not disclosed — this filer reports functional expense categories rather than a cost-of-revenue or gross-profit line.";
    const cp: Breakdown = {
      years: [2025, 2024],
      ebit_derived: false,
      rows: [
        totalRow("revenue", "Revenue", [15078000000, "100.0", 14546000000, "100.0"], "3.7"),
        {
          kind: "absent",
          key: "gross_profit",
          label: "Gross profit",
          cells: [
            { ...BLANK, reason: NO_COST },
            { ...BLANK, reason: NO_COST },
          ],
          from_key: null,
          to_key: null,
          change: null,
          change_reason: null,
        },
        step("revenue", "ebit", "All operating costs", [cell(-9469000000, "-62.8"), cell(-9367000000, "-64.4")]),
        totalRow("ebit", "Operating profit", [5609000000, "37.2", 5179000000, "35.6"], "8.3"),
      ],
    };
    const { container } = render(<FundamentalsCard data={card(cp)} cik={CIK} />);
    const details = open(container);
    expect(rows(details)).toEqual([
      ["Revenue", "15.08B", "100.0%", "14.55B", "100.0%", "+3.7%"],
      ["Gross profit", NO_COST],
      ["All operating costs", "−9.47B", "−62.8%", "−9.37B", "−64.4%", ""],
      ["Operating profit", "5.61B", "37.2%", "5.18B", "35.6%", "+8.3%"],
    ]);
    const absent = details.querySelector<HTMLElement>('[data-kind="absent"]')!;
    expect(absent.querySelector("td")!.colSpan).toBe(5);
    expect(chipButtons(absent)).toHaveLength(0);
  });

  it.each([
    [
      "Not shown — this filer reports only the cost of inventories it expensed, which leaves out labour and other service costs. That is not a full cost of sales, so ThesisTrace does not show it as one or work out gross profit from it.",
      "Not disclosed — this filer reports functional expense categories rather than a cost-of-revenue or gross-profit line.",
    ],
    [
      "Not disclosed — this filer reports functional expense categories rather than a cost-of-revenue or gross-profit line.",
      "Not shown — this filer reports only the cost of inventories it expensed, which leaves out labour and other service costs. That is not a full cost of sales, so ThesisTrace does not show it as one or work out gross profit from it.",
    ],
  ])("keeps different absence reasons under their own fiscal years: %s", (latestReason, priorReason) => {
    const bd: Breakdown = {
      years: [2025, 2024],
      ebit_derived: false,
      rows: [{
        ...total("gross_profit", "Gross profit", [
          { ...BLANK, reason: latestReason },
          { ...BLANK, reason: priorReason },
        ], null),
        kind: "absent",
      }],
    };
    const { container } = render(<FundamentalsCard data={card(bd)} />);
    const row = open(container).querySelector('[data-kind="absent"]')!;
    const cells = [...row.querySelectorAll("td")];
    expect(cells.map((td) => td.colSpan)).toEqual([2, 2, 1]);
    expect(cells[0].textContent).toBe(latestReason);
    expect(cells[1].textContent).toBe(priorReason);
    expect(cells[0].querySelector(".sr-only")).toBeNull();
    expect(cells[1].querySelector(".sr-only")).toBeNull();
  });

  it("ZTS: a rebuilt EBIT is labelled so, and the step below it is interest expense", () => {
    const zts: Breakdown = {
      years: [2025, 2024],
      ebit_derived: true,
      rows: [
        totalRow("ebit", "Earnings before interest and tax", [3582000000, "37.8", 3358000000, "36.3"], "6.7"),
        step("ebit", "profit_before_tax", "Interest expense", [cell(-222000000, "-2.3"), cell(-225000000, "-2.4")]),
      ],
    };
    const { container } = render(<FundamentalsCard data={card(zts)} cik={CIK} />);
    const details = open(container);
    expect(rows(details)).toEqual([
      ["Earnings before interest and tax", "3.58B", "37.8%", "3.36B", "36.3%", "+6.7%"],
      ["Interest expense", "−222.0M", "−2.3%", "−225.0M", "−2.4%", ""],
    ]);
    const terms = [...details.querySelectorAll<HTMLButtonElement>("button[aria-expanded]:not([aria-haspopup])")];
    const definition = (term: HTMLButtonElement) => document.getElementById(term.getAttribute("aria-controls")!)!;
    // Only the total is a Term: grey step rows stay plain text (the chosen mockup).
    expect(terms.map((t) => t.textContent)).toEqual(["Earnings before interest and tax"]);
    expect(definition(terms[0]).textContent).toContain("rebuilds it as profit before tax plus interest expense");
    expect(definition(terms[0]).textContent).toContain("The interest expense row below is that same figure");
    fireEvent.click(terms[0]);
    expect(definition(terms[0]).getAttribute("aria-hidden")).toBe("false");
  });

  it("a withheld change prints a dash carrying its reason; a missing prior step is a dash", () => {
    const bd: Breakdown = {
      years: [2025, 2024],
      ebit_derived: false,
      rows: [
        total(
          "earnings",
          "Earnings",
          [cell(6514000000, "26.6", fig(6514000000, "net_income", 2025)), cell(-50000000, "-0.2", fig(-50000000, "net_income", 2024))],
          null,
          "last year was zero or negative",
        ),
        step("profit_before_tax", "earnings", "Tax and other items", [cell(-1193000000, "-4.9"), BLANK]),
      ],
    };
    const { container } = render(<FundamentalsCard data={card(bd)} cik={CIK} />);
    const details = open(container);
    const change = details.querySelector('[data-testid="breakdown-change"]')!;
    expect(change.textContent).toBe("— (last year was zero or negative)");
    expect(within(change as HTMLElement).getByText("(last year was zero or negative)", { exact: false }).className).toBe(
      "sr-only",
    );
    expect(rows(details)[1]).toEqual(["Tax and other items", "−1.19B", "−4.9%", "—", ""]);
  });

  it("one year only: no prior column and no change column", () => {
    const bd: Breakdown = {
      years: [2025],
      ebit_derived: false,
      rows: [total("revenue", "Revenue", [cell(1000000000, "100.0", fig(1000000000, "revenue", 2025))], null)],
    };
    const { container } = render(<FundamentalsCard data={card(bd)} cik={CIK} />);
    const details = open(container);
    expect([...details.querySelectorAll("thead th")].map((th) => th.textContent)).toEqual(["Line", "FY2025", "% of revenue"]);
    expect(rows(details)).toEqual([["Revenue", "1.00B", "100.0%"]]);
  });

  it("renders nothing when the API sent no breakdown (a stale cache)", () => {
    for (const missing of [undefined, null]) {
      const { container } = render(<FundamentalsCard data={card(missing)} cik={CIK} />);
      expect(container.querySelector('[data-testid="fundamentals-breakdown"]')).toBeNull();
      cleanup();
    }
  });
});

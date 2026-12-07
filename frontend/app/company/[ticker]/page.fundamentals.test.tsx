/** @vitest-environment jsdom */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CompanyPage from "./page";

const ACCESSION = "0001628280-26-010047";
const COST_ACCESSION = "0000021344-26-000001";
const REVENUE = {
  value: 47941000000,
  provenance: { accession_number: ACCESSION, canonical_concept: "revenue", fiscal_year: 2025, derivation: null },
  reason: null,
};
const COST = {
  value: 18397000000,
  provenance: { accession_number: COST_ACCESSION, canonical_concept: "cogs", fiscal_year: 2025, derivation: null },
  reason: null,
};
const EARNINGS = {
  value: 13107000000,
  provenance: { accession_number: ACCESSION, canonical_concept: "net_income", fiscal_year: 2025, derivation: null },
  reason: null,
};
const OTHER = {
  value: 16437000000,
  provenance: {
    accession_number: ACCESSION, canonical_concept: "other", fiscal_year: 2025,
    derivation: "fundamentals_v1.other_from_gross_profit_minus_earnings",
  },
  reason: null,
};
const OVERVIEW = {
  state: "ok", generation: "ops19", cik: "0000021344", ticker: "KO",
  name: "COCA COLA CO", display_name: "Coca-Cola",
  fundamentals: {
    fiscal_year: 2025, revenue: REVENUE, earnings: EARNINGS,
    market_value: { value: null, provenance: null, reason: "No price available" },
    waterfall: [],
    per_dollar: {
      parts: [
        { stage: "cost_of_revenue", cents: "38.4", figure: COST },
        { stage: "other", cents: "34.3", figure: OTHER },
        { stage: "earnings", cents: "27.3", figure: EARNINGS },
      ],
      bar: true, bar_reason: null,
    },
  },
};
const CITATIONS = {
  state: "ok", generation: "ops19",
  facts: [
    { canonical_concept: "gross_profit", fiscal_year: 2025, accession_number: ACCESSION,
      value: "29544000000", unit: "USD", derivation: null, source_tag: "us-gaap:GrossProfit", restated: false },
    { canonical_concept: "net_income", fiscal_year: 2025, accession_number: ACCESSION,
      value: "13107000000", unit: "USD", derivation: null, source_tag: "us-gaap:NetIncomeLoss", restated: false },
    { canonical_concept: "cogs", fiscal_year: 2025, accession_number: COST_ACCESSION,
      value: "18397000000", unit: "USD", derivation: null, source_tag: "us-gaap:CostOfRevenue", restated: false },
  ],
  filings: {
    [ACCESSION]: {
      form_type: "10-K", filing_date: "2026-02-20", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
      primary_document: "ko-20251231.htm", is_inline_xbrl: true,
    },
    [COST_ACCESSION]: {
      form_type: "10-K", filing_date: "2026-02-19", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
      primary_document: "cost-source.htm", is_inline_xbrl: false,
    },
  },
  rules: {
    "fundamentals_v1.other_from_gross_profit_minus_earnings": {
      operation: "subtract", operands: ["gross_profit", "net_income"],
    },
  },
};

function responses(displayName: string | null = "Coca-Cola") {
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    const body = path.endsWith("/overview") ? { ...OVERVIEW, display_name: displayName }
      : path.endsWith("/changes") ? { state: "ok", generation: "ops19", comparison_state: "no_prior_state" }
        : path.endsWith("/citations") ? CITATIONS : {};
    return new Response(JSON.stringify(body), { status: 200 });
  }));
}

beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", class {
    observe() {}
    disconnect() {}
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("company page fundamentals wiring", () => {
  it.each([
    ["Coca-Cola", "Out of every $1.00 Coca-Cola brought in, it kept 27.3¢ as earnings."],
    [null, "Out of every $1.00 COCA COLA CO brought in, it kept 27.3¢ as earnings."],
  ])("uses the overview's display name, with registry-name fallback (%s)", async (displayName, sentence) => {
    responses(displayName);
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    expect(screen.getByTestId("per-dollar-sentence").textContent).toBe(sentence);
  });

  it("opens the derived middle part's inputs and each part's own filing", async () => {
    responses();
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    expect(screen.queryAllByRole("button", { name: /other.*FY2025/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: /other.*FY2025/ }));
    const derived = screen.getByRole("dialog", { name: "Citation: other · FY2025" });
    expect(derived.textContent).toContain("gross profit − net income");
    expect(derived.textContent).toContain("29,544,000,000 USD");
    expect(derived.textContent).toContain("− 13,107,000,000 USD");
    expect(derived.querySelector("a")?.getAttribute("href")).toBe(
      "https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm",
    );

    fireEvent.click(screen.getByRole("button", { name: /cogs.*FY2025/ }));
    const cost = screen.getByRole("dialog", { name: "Citation: cogs · FY2025" });
    expect(cost.textContent).toContain("18,397,000,000 USD");
    expect(cost.querySelector("a")?.getAttribute("href")).toBe(
      "https://www.sec.gov/Archives/edgar/data/21344/000002134426000001/cost-source.htm",
    );
  });
});

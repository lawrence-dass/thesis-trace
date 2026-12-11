/** @vitest-environment jsdom */

// Ops 45 (#250). The reverse DCF discounts operating cash flow less capex against
// enterprise value, a proxy that reads high when interest is already inside operating
// cash flow. The card has to say so beside the figure, and only when there is one.
// Expected text is a LITERAL, never the exported constant: a test built from the
// constant would agree with any edit to it.

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import fixture from "../methodology/[model]/reverseDcfMethodology.fixture.json";
import { ReverseDcfMethodology } from "../methodology/[model]/ReverseDcfMethodology";
import { ReverseDcfCard, type ReverseDcf } from "./ReverseDcf";
import { TERM_DEFINITIONS } from "./ui/termDefinitions";

afterEach(cleanup);

const PROXY =
  "Simplified estimate using operating cash flow less capital spending. If interest " +
  "payments have already reduced operating cash flow, the growth needed to support the " +
  "year-end price can look higher.";

function squash(text: string | null | undefined): string {
  return (text ?? "").replace(/\s+/g, " ").trim();
}

const resolved: ReverseDcf = {
  fiscal_year: 2025,
  implied_growth: 0.17,
  insufficient_data: false,
  reason: null,
  range_low: 0.12,
  range_high: 0.23,
  sensitivity: [],
  resolved_cells: 0,
  total_cells: 0,
  discount_rate: 0.09,
  terminal_growth: 0.025,
  horizon_years: 5,
  operands: [
    { name: "market_price", value: 66.43, unit: "USD", observed_on: "2025-12-31" },
  ],
  historical_revenue_cagr: 0.128,
  historical_from_fiscal_year: 2015,
  historical_to_fiscal_year: 2025,
  implied_multiple: 2.19,
  historical_multiple: 1.83,
  caveats: [],
  attribution: "This is not a valuation and not a price target.",
  spec_version: "reverse_dcf_v2",
};

const insufficient: ReverseDcf = {
  ...resolved,
  implied_growth: null,
  insufficient_data: true,
  reason: "no free cash flow for this fiscal year",
  range_low: null,
  range_high: null,
  implied_multiple: null,
};

describe("cash-flow proxy on the reverse DCF card (Ops 45)", () => {
  it("states the proxy and its direction directly under the figure", () => {
    const { getByTestId } = render(
      <ReverseDcfCard dcf={resolved} companyName="Restaurant Brands" />,
    );
    const line = getByTestId("cash-flow-proxy");
    expect(squash(line.textContent)).toBe(PROXY);
    expect(squash(line.previousElementSibling?.textContent)).toContain("17.0% a year");
  });

  it("keeps the price date visible beside the figure", () => {
    const { container } = render(<ReverseDcfCard dcf={resolved} />);
    expect(squash(container.textContent)).toContain("FY2025 · price 66.43 USD on 2025-12-31");
  });

  it("shows no proxy line when there is no figure to qualify", () => {
    const { queryByTestId } = render(<ReverseDcfCard dcf={insufficient} />);
    expect(queryByTestId("cash-flow-proxy")).toBeNull();
  });

  // Each missing-result condition must suppress the note in both parts of the card.
  it.each([
    { label: "the normal insufficient-data payload", dcf: insufficient },
    { label: "a null rate alone", dcf: { ...insufficient, insufficient_data: false } },
    { label: "the insufficient-data flag alone", dcf: { ...insufficient, implied_growth: 0.17 } },
  ])("leaves the note out of both sections for $label", ({ dcf }) => {
    const { queryByTestId, container } = render(<ReverseDcfCard dcf={dcf} />);
    expect(queryByTestId("cash-flow-proxy-analyst")).toBeNull();
    expect(squash(container.textContent)).not.toContain("Simplified estimate");
  });

  it("repeats the definition in the analyst section", () => {
    const { getByTestId } = render(<ReverseDcfCard dcf={resolved} />);
    const line = getByTestId("cash-flow-proxy-analyst");
    expect(squash(line.textContent)).toBe(PROXY);
    expect(squash(line.closest("details")?.querySelector("summary")?.textContent)).toContain("How sensitive is this?");
  });
});

describe("cash-flow proxy on the methodology page (Ops 45)", () => {
  it("states the same definition under the free cash flow expression", () => {
    const { getByTestId } = render(<ReverseDcfMethodology m={fixture} />);
    const note = getByTestId("cash-flow-proxy");
    const line = squash(note.textContent);
    expect(line.startsWith(PROXY)).toBe(true);
    expect(line).toContain("this figure is not adjusted for that");
    expect(squash(note.previousElementSibling?.textContent)).toBe(
      "free_cash_flow = cash_from_operations - capex",
    );
  });
});

describe("hover definitions (Ops 45)", () => {
  it("no longer calls the model standard", () => {
    expect(TERM_DEFINITIONS["implied-growth-rate"]).not.toContain("standard");
    expect(TERM_DEFINITIONS["implied-growth-rate"]).toContain(
      "ThesisTrace's simplified discounted cash flow",
    );
  });

  it("explains that interest payments can reduce ThesisTrace's simplified measure", () => {
    expect(TERM_DEFINITIONS["free-cash-flow"]).toBe(
      "Cash from operations minus capital expenditure. This is ThesisTrace's simplified measure " +
      "for the reverse DCF. If operating cash flow includes interest payments, those payments " +
      "have already reduced this measure.",
    );
  });
});

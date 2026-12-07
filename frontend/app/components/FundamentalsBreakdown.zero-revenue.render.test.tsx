/** @vitest-environment jsdom */
import { cleanup, render, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { FundamentalsBreakdown, type Breakdown } from "./FundamentalsBreakdown";

afterEach(cleanup);

it("retains reported amounts and explains unavailable shares without printing a bare percent sign", () => {
  const data: Breakdown = {
    years: [2025, 2024], ebit_derived: false, rows: [{
      kind: "total", key: "revenue", label: "Revenue", from_key: null, to_key: null,
      cells: [
        { value: 1000, pct_of_revenue: "100.0", figure: null, reason: null },
        { value: 0, pct_of_revenue: null, figure: null,
          reason: "share unavailable: revenue was zero or negative that year" },
      ], change: null, change_reason: "last year was zero or negative",
    }, {
      kind: "step", key: "profit_before_tax_to_earnings", label: "Tax and other items",
      from_key: "profit_before_tax", to_key: "earnings", change: null, change_reason: null,
      cells: [
        { value: -30, pct_of_revenue: "-3.0", figure: null, reason: null },
        { value: -30, pct_of_revenue: null, figure: null,
          reason: "share unavailable: revenue was zero or negative that year" },
      ],
    }],
  };
  const { container } = render(<FundamentalsBreakdown data={data} />);
  const rows = within(container).getAllByTestId("breakdown-row");
  expect(rows).toHaveLength(2);
  expect([...rows[0].querySelectorAll("td")].map(td => td.textContent)).toEqual([
    "1,000", "100.0%", "0", "— (share unavailable: revenue was zero or negative that year)",
    "— (last year was zero or negative)",
  ]);
  expect([...rows[1].querySelectorAll("td")].map(td => td.textContent)).toEqual([
    "−30", "−3.0%", "−30", "— (share unavailable: revenue was zero or negative that year)", "",
  ]);
});

/** @vitest-environment jsdom */
import { afterEach, expect, it } from "vitest";
import { cleanup, render, within } from "@testing-library/react";
import { FundamentalsCard, type Fundamentals, type FundamentalsFigure } from "./Fundamentals";

afterEach(cleanup);

function figure(value: number | null): FundamentalsFigure {
  return { value, provenance: null, reason: null, as_of: null, source: null };
}

function tinyResult(earnings: number, other: number, bar: boolean): Fundamentals {
  return {
    fiscal_year: 2025,
    revenue: figure(100), earnings: figure(earnings), market_value: { ...figure(null), reason: "No price" },
    waterfall: [], per_dollar: {
      parts: [
        { stage: "cost_of_revenue", cents: "60.0", figure: figure(60) },
        { stage: "other", cents: "40.0", figure: figure(other) },
        { stage: "earnings", cents: "0.0", figure: figure(earnings) },
      ], bar, bar_reason: bar ? null : "One part is zero or negative this year.",
    },
  };
}

it("a loss allocated zero cents still says lost and names its signed amount Lost", () => {
  const { container } = render(<FundamentalsCard data={tinyResult(-0.01, 40.01, false)} companyName="Example Co" />);
  expect(within(container).getByTestId("per-dollar-sentence").textContent).toBe(
    "Out of every $1.00 Example Co brought in, it lost 0.0¢.",
  );
  const rows = within(container).getAllByTestId("legend-row");
  expect(rows).toHaveLength(4);
  expect(rows[2].textContent).toBe("Lost-0.010.0¢");
  expect(within(container).queryByRole("img")).toBeNull();
});

it("a profit allocated zero cents keeps the earnings wording", () => {
  const { container } = render(<FundamentalsCard data={tinyResult(0.01, 39.99, true)} companyName="Example Co" />);
  expect(within(container).getByTestId("per-dollar-sentence").textContent).toBe(
    "Out of every $1.00 Example Co brought in, it kept 0.0¢ as earnings.",
  );
  const rows = within(container).getAllByTestId("legend-row");
  expect(rows).toHaveLength(4);
  expect(rows[2].textContent).toBe("Kept as earnings0.010.0¢");
});

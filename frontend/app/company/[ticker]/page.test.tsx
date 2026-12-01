/** @vitest-environment jsdom */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CompactVerdictCard } from "./page";
import type { VerdictItem } from "../../components/VerdictGlyph";

afterEach(cleanup);

function verdict(overrides: Partial<VerdictItem> = {}): VerdictItem {
  return {
    model: "beneish",
    category: "integrity",
    fiscal_year: 2025,
    aggregate_value: -2.5,
    display_value: "-2.50",
    band_label: "No manipulation flag",
    applicability: "computed",
    missing_signals: [],
    caveat_reason: null,
    ...overrides,
  };
}

describe("CompactVerdictCard", () => {
  it("renders the actual caveat reason on a valid computed score", () => {
    render(
      <CompactVerdictCard
        verdict={verdict({
          applicability: "computed_with_caveat",
          caveat_reason: "The gross margin is an approximation rather than a reported figure.",
        })}
        bands={[]}
      />,
    );

    // Headline is the API's display_value; the exact stored value stays on hover.
    expect(screen.getByText("-2.50").getAttribute("title")).toBe("-2.5");
    expect(screen.getByText(/Caveat:/)).toBeTruthy();
    expect(screen.getByText("The gross margin is an approximation rather than a reported figure.")).toBeTruthy();
  });

  it("renders missing data and an explicit fallback for a legacy caveated run", () => {
    render(
      <CompactVerdictCard
        verdict={
          verdict({
            aggregate_value: null,
            display_value: null,
            band_label: null,
            applicability: "computed_with_caveat",
            missing_signals: ["gmi"],
            caveat_reason: null,
          })
        }
        bands={[]}
      />,
    );

    expect(screen.getByText("Insufficient data")).toBeTruthy();
    expect(screen.getByText("Missing: Gross Margin")).toBeTruthy();
    expect(screen.getByText("Reason unavailable for this stored run.")).toBeTruthy();
  });

  it("prints the API's string even when the bands request failed (score_display_has_two_formatters b)", () => {
    // OTEX FY2013 Altman: 2.987 sits just under the 2.99 Safe line. With no bands the
    // old headline re-rounded it to "2.99" beside a Grey badge.
    render(
      <CompactVerdictCard
        verdict={verdict({ model: "altman", aggregate_value: 2.987, display_value: "2.987", band_label: "Grey" })}
        bands={[]}
      />,
    );
    expect(screen.getByText("2.987")).toBeTruthy();
    expect(screen.queryByText("2.99")).toBeNull();
  });

  it("shows the exact value, never a re-rounded one, when an older API sends no display_value", () => {
    render(<CompactVerdictCard verdict={verdict({ aggregate_value: -2.512345, display_value: undefined })} bands={[]} />);
    expect(screen.getByText("-2.512345")).toBeTruthy();
    expect(screen.queryByText("-2.51")).toBeNull();
  });
});

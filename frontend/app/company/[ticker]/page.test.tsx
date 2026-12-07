/** @vitest-environment jsdom */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CompactVerdictCard, LensCard, type LensScore } from "./CompanyReport";
import type { VerdictItem } from "../../components/VerdictGlyph";
import { chipCitations } from "../../components/ui/citationChipTestUtils";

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

describe("LensCard (Ops 14)", () => {
  // Codex round 1 of #178, F5: SignalBreakdown's own tests pass their own CIK, so the
  // page dropping it removed every breakdown citation with the suite still green.
  const lens: LensScore = {
    model: "piotroski",
    category: "quality_health",
    fiscal_year: 2024,
    aggregate_value: 1,
    display_value: "1",
    band_label: "Weak",
    applicability: "computed",
    signal_kind: "condition",
    caveat_reason: null,
    signals: [
      {
        signal_key: "roa_positive",
        status: "pass",
        value: null,
        provenance: [{ accession_number: "0000016732-24-000012", canonical_concept: "net_income", fiscal_year: 2024 }],
      },
    ],
  };

  it("passes the company's CIK through, so each source links to its filing", () => {
    const { container } = render(<LensCard lens={lens} explanation="Signals met: Positive Return on Assets." cik="0000016732" />);
    const chips = [...container.querySelectorAll('[data-cell="sources"]')].flatMap((cell) => chipCitations(cell));
    expect(chips).toEqual([
      ["Net income·FY2024", "https://www.sec.gov/Archives/edgar/data/16732/000001673224000012/"],
    ]);
    expect(screen.getByText("Signals met: Positive Return on Assets.")).toBeTruthy();
  });
});

/** @vitest-environment jsdom */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { VerdictItem } from "../components/VerdictGlyph";
import ComparePage from "./page";
import { cellKey, VerdictCell } from "./ComparisonReport";
import * as api from "../lib/api";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function verdict(overrides: Partial<VerdictItem> = {}): VerdictItem {
  return {
    model: "beneish",
    category: "integrity",
    fiscal_year: 2025,
    aggregate_value: -2.5,
    band_label: "No manipulation flag",
    applicability: "computed",
    missing_signals: [],
    caveat_reason: null,
    ...overrides,
  };
}

describe("cellKey", () => {
  it("treats applicability as part of a comparison state", () => {
    const computed = cellKey(verdict());
    const caveated = cellKey(verdict({ applicability: "computed_with_caveat" }));

    expect(computed).not.toBe(caveated);
  });

  it("distinguishes different missing-signal states", () => {
    const missingGrossMargin = cellKey(
      verdict({ aggregate_value: null, band_label: null, missing_signals: ["gmi"] }),
    );
    const missingSgai = cellKey(
      verdict({ aggregate_value: null, band_label: null, missing_signals: ["sgai"] }),
    );

    expect(missingGrossMargin).not.toBe(missingSgai);
  });
});

describe("VerdictCell", () => {
  it("keeps a valid caveated score visible and exposes its reason through an accessible disclosure", () => {
    const reason = "The gross margin is an approximation rather than a reported figure.";
    const { container } = render(
      <VerdictCell
        verdict={verdict({ applicability: "computed_with_caveat", caveat_reason: reason })}
      />,
    );

    expect(screen.getByText("No manipulation flag")).toBeTruthy();
    expect(screen.getByText("Caveat", { exact: true })).toBeTruthy();
    const details = container.querySelector("details");
    expect(details).not.toBeNull();
    expect(details?.open).toBe(false);

    fireEvent.click(details!.querySelector("summary")!);
    expect(details?.open).toBe(true);
    expect(screen.getByText(reason)).toBeTruthy();
  });

  it("preserves insufficient data and missing signals when a caveat also applies", () => {
    const { container } = render(
      <VerdictCell
        verdict={
          verdict({
            aggregate_value: null,
            band_label: null,
            applicability: "computed_with_caveat",
            missing_signals: ["gmi"],
            caveat_reason: "A structural caveat still applies.",
          })
        }
      />,
    );

    expect(screen.getByText("Insufficient data")).toBeTruthy();
    expect(screen.getByText("Missing: Gross Margin")).toBeTruthy();
    expect(container.querySelector("details")).not.toBeNull();
  });

  it("shows an honest fallback for legacy or malformed missing reasons", () => {
    render(<VerdictCell verdict={verdict({ applicability: "computed_with_caveat", caveat_reason: "   " })} />);

    expect(screen.getByText("Reason unavailable for this stored run.")).toBeTruthy();
  });
});

it("the comparison ignores component provenance and market values in full overviews", async () => {
  const v = verdict({ model: "altman", aggregate_value: 4.216667, display_value: "4.22", band_label: null });
  const sourcedScore = {
    model: "altman", fiscal_year: 2025,
    signals: [{ signal_key: "x4_market_value_equity", provenance: [
      { accession_number: "0000000000-25-000001", canonical_concept: "shares_outstanding", fiscal_year: 2025 },
    ], market_sources: [{ kind: "market_price", source: "tiingo", date: "2025-12-31", value_display: "9876543.21 USD" }] }],
  };
  vi.spyOn(api, "apiGet")
    .mockResolvedValueOnce({ state: "ok", ticker: "CP", verdict: [v], scores: [sourcedScore] })
    .mockResolvedValueOnce({ state: "ok", ticker: "SHOP", verdict: [v], scores: [sourcedScore, sourcedScore] });
  const { container } = render(await ComparePage({ searchParams: Promise.resolve({ tickers: "CP,SHOP" }) }));
  expect([...container.querySelectorAll("thead th")].map(e => e.textContent)).toEqual(["Lens", "CP", "SHOP"]);
  expect(screen.getAllByText("4.22")).toHaveLength(2);
  expect(container.querySelectorAll("tbody tr")).toHaveLength(4);
  expect(container.textContent).not.toContain("9876543.21");
  expect(container.textContent).not.toContain("shares_outstanding");
});

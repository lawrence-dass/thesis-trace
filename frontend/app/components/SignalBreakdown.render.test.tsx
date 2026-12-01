/** @vitest-environment jsdom */

// Ops 14: the expanded card's breakdown. Every expected string is a literal; nothing is
// rebuilt with the component under test.

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SignalBreakdown, type BreakdownLens, type BreakdownSignal } from "./SignalBreakdown";

afterEach(cleanup);

const CIK = "0000016732";

function sig(signal_key: string, status: string, extra: Partial<BreakdownSignal> = {}): BreakdownSignal {
  return { signal_key, status, value: null, provenance: [], ...extra };
}

function renderLens(lens: BreakdownLens) {
  const { container } = render(<SignalBreakdown lens={lens} cik={CIK} />);
  const row = (key: string) => {
    const el = container.querySelector<HTMLElement>(`[data-signal="${key}"]`);
    if (!el) throw new Error(`no row for ${key}`);
    return el;
  };
  const cell = (key: string, name: string) =>
    row(key).querySelector<HTMLElement>(`[data-cell="${name}"]`)?.textContent?.replace(/^(Input ratio|Index|Input|× Weight|= Adds)/, "");
  return {
    container,
    table: container.querySelector("table")?.getAttribute("data-breakdown"),
    text: container.textContent ?? "",
    row,
    cell,
    footer: container.querySelector("[data-footer]")?.textContent,
  };
}

const PIOTROSKI: BreakdownLens = {
  model: "piotroski",
  signal_kind: "condition",
  aggregate_value: 4,
  display_value: "4",
  signals: [
    sig("roa_positive", "pass", {
      provenance: [
        { accession_number: "0000016732-24-000012", canonical_concept: "net_income", fiscal_year: 2024 },
        { accession_number: "0000016732-24-000012", canonical_concept: "total_assets", fiscal_year: 2024 },
      ],
    }),
    sig("roa_increasing", "fail"),
    sig("gross_margin_increasing", "insufficient_data"),
  ],
};

const ALTMAN: BreakdownLens = {
  model: "altman",
  signal_kind: "component",
  aggregate_value: 12.700871,
  display_value: "12.70",
  constant_display: null,
  signals: [
    sig("x3_ebit", "pass", {
      value: 1.28936, input_display: "0.3907", weight_display: "3.3", contribution_display: "1.2894",
    }),
    sig("x4_market_value_equity", "insufficient_data"),
  ],
};

const BENEISH: BreakdownLens = {
  model: "beneish",
  signal_kind: "component",
  aggregate_value: -2.515791,
  display_value: "-2.52",
  constant_display: "-4.84",
  signals: [
    sig("tata", "pass", {
      value: -0.031942, input_display: "-0.0319", weight_display: "4.679", contribution_display: "-0.1495",
    }),
  ],
};

describe("condition table (Piotroski, Sloan)", () => {
  it("says Met / Not met / No data, in words, with the tally in the footer", () => {
    const t = renderLens(PIOTROSKI);
    expect(t.table).toBe("condition");
    expect(t.row("roa_positive").textContent).toContain("Met");
    expect(t.row("roa_positive").textContent).toContain("Positive Return on Assets");
    expect(t.row("roa_increasing").textContent).toContain("Not met");
    expect(t.row("gross_margin_increasing").textContent).toContain("No data");
    expect(t.footer).toBe("1 of 3 met");
  });

  it("names each source in words, still linked to the filing", () => {
    const t = renderLens(PIOTROSKI);
    const chips = [...t.row("roa_positive").querySelectorAll("a")];
    expect(chips.map((a) => a.textContent)).toEqual(["Net income·FY2024", "Total assets·FY2024"]);
    expect(chips[0].getAttribute("href")).toBe("https://www.sec.gov/Archives/edgar/data/16732/000001673224000012/");
  });

  it("shows Sloan's single ratio and no tally", () => {
    const t = renderLens({
      model: "sloan",
      signal_kind: "condition",
      aggregate_value: -0.033837,
      display_value: "-0.03",
      signals: [sig("accruals_ratio", "pass", { value: -0.033837 })],
    });
    expect(t.row("accruals_ratio").querySelector("[data-value]")?.textContent).toBe("-0.033837");
    expect(t.footer).toBeUndefined();
  });
});

describe("arithmetic table (Altman, Beneish)", () => {
  it("prints input × weight = adds from the API's strings, and the score as the total", () => {
    const t = renderLens(ALTMAN);
    expect(t.table).toBe("component");
    expect([t.cell("x3_ebit", "input"), t.cell("x3_ebit", "weight"), t.cell("x3_ebit", "adds")]).toEqual([
      "0.3907",
      "3.3",
      "1.2894",
    ]);
    expect(t.footer).toBe("12.70");
    expect(t.container.querySelector("th:nth-child(2)")?.textContent).toBe("Input ratio");
  });

  it("never gives a component a pass badge", () => {
    const t = renderLens(ALTMAN);
    expect(t.text).not.toMatch(/\bMet\b|\bpass\b/i);
    expect(t.container.querySelector("svg")).toBeNull(); // the badge's ✓ / ✗ / – icons
  });

  it("shows a dash in every number cell of an uncomputed component", () => {
    const t = renderLens(ALTMAN);
    const key = "x4_market_value_equity";
    expect([t.cell(key, "input"), t.cell(key, "weight"), t.cell(key, "adds")]).toEqual(["—", "—", "—"]);
    expect(t.row(key).textContent).toContain("(insufficient data)");
  });

  it("adds Beneish's constant as its own row, under the Index heading", () => {
    const t = renderLens(BENEISH);
    expect(t.cell("constant", "adds")).toBe("-4.84");
    expect(t.row("constant").textContent).toContain("Constant");
    expect(t.container.querySelector("th:nth-child(2)")?.textContent).toBe("Index");
    expect(t.footer).toBe("-2.52");
  });

  it("says Insufficient data in the total when there is no score", () => {
    const t = renderLens({ ...ALTMAN, aggregate_value: null, display_value: null });
    expect(t.footer).toBe("Insufficient data");
  });

  it("shows only the stored value for a run written before Ops 13, never a rebuilt input", () => {
    const t = renderLens({
      ...ALTMAN,
      signals: [sig("x3_ebit", "pass", { value: 0.550001 })],
    });
    expect([t.cell("x3_ebit", "input"), t.cell("x3_ebit", "weight"), t.cell("x3_ebit", "adds")]).toEqual([
      "—",
      "—",
      "0.550001",
    ]);
  });
});

describe("layout comes from signal_kind, never the model name", () => {
  it("a component model declared as conditions gets the condition table", () => {
    expect(renderLens({ ...ALTMAN, signal_kind: "condition" }).table).toBe("condition");
  });

  it("a condition model declared as components gets the arithmetic table", () => {
    expect(renderLens({ ...PIOTROSKI, signal_kind: "component" }).table).toBe("component");
  });

  it("no signal_kind (an API older than Ops 13) reads as components, never as met", () => {
    const t = renderLens({ ...PIOTROSKI, signal_kind: undefined });
    expect(t.table).toBe("component");
    expect(t.text).not.toContain("Met");
  });
});

describe("no raw key is visible", () => {
  it.each([PIOTROSKI, ALTMAN, BENEISH])("$model", (lens) => {
    const t = renderLens(lens);
    for (const s of lens.signals) {
      expect(t.text).not.toContain(s.signal_key);
      for (const p of s.provenance) expect(t.text).not.toContain(p.canonical_concept);
    }
  });
});

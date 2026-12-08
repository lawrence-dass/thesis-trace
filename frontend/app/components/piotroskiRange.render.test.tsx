/** @vitest-environment jsdom */
// Ops 37: an incomplete Piotroski year shows its possible scores, never its lower
// bound as the score, and "Insufficient data" only when nothing is known. Literal
// expectations; every surface that printed the old number is rendered here.

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CompactVerdictCard, LensCard, type LensScore } from "../company/[ticker]/CompanyReport";
import { VerdictCell, cellKey } from "../compare/ComparisonReport";
import { ModelTrendCard, type ModelHistory } from "./ModelTrendCard";
import { SignalBreakdown } from "./SignalBreakdown";
import { axisState, type VerdictItem } from "./VerdictGlyph";
import { WhatChanged, type Changes } from "./WhatChanged";
import { hasResult, scoreText, type ScoreRange } from "./ui/scoreFormat";

afterEach(cleanup);

const RANGE_5_6: ScoreRange = {
  low: 5, high: 6, passed: 5, failed: 3, unavailable: 1, unavailable_signals: ["Rising Gross Margin"],
};
const RANGE_7_8: ScoreRange = { ...RANGE_5_6, low: 7, high: 8, passed: 7, failed: 1 };

function verdict(overrides: Partial<VerdictItem>): VerdictItem {
  return {
    model: "piotroski", category: "quality_health", fiscal_year: 2025,
    aggregate_value: null, display_value: null, score_range: RANGE_5_6, band_label: "Middle",
    applicability: "computed", missing_signals: ["gross_margin_increasing"], caveat_reason: null,
    ...overrides,
  };
}

function lens(overrides: Partial<LensScore>): LensScore {
  return {
    model: "piotroski", category: "quality_health", fiscal_year: 2025,
    aggregate_value: null, display_value: null, score_range: RANGE_5_6, band_label: "Middle",
    applicability: "computed", signals: [], signal_kind: "condition", caveat_reason: null,
    ...overrides,
  };
}

describe("score text", () => {
  it("prints a range for an incomplete year and nothing for an empty one", () => {
    expect(scoreText({ aggregate_value: null, score_range: RANGE_5_6 })).toBe("5–6");
    expect(scoreText({ aggregate_value: null, score_range: null })).toBeNull();
    expect(scoreText({ aggregate_value: 0, display_value: "0" })).toBe("0");
    expect(hasResult({ aggregate_value: null, score_range: RANGE_5_6 })).toBe(true);
    expect(hasResult({ aggregate_value: null })).toBe(false);
  });
});

describe("verdict card and lens row", () => {
  it.each(["headline", "lens", "glyph"] as const)("keeps a fully evidenced zero and its caveat on the %s", (surface) => {
    const evidence = {
      aggregate_value: 0, display_value: "0", score_range: null, band_label: "Weak",
      signal_coverage: { passed: 0, failed: 9, unavailable: 0, unavailable_signals: [] },
      applicability: "computed_with_caveat", caveat_reason: "Filed on a different basis.",
    };
    const v = verdict({ ...evidence, missing_signals: [] });
    if (surface === "glyph") {
      const state = axisState(v);
      expect(state.dashed).toBe(false);
      expect(state.label).toContain("0 · Weak");
      expect(state.label).toContain("Caveat");
      return;
    }
    const { container } = render(surface === "headline"
      ? <CompactVerdictCard verdict={v} bands={[]} />
      : <LensCard lens={lens(evidence)} />);
    const scope = surface === "lens" ? container.querySelector("summary") : container;
    const labels = [...(scope?.querySelectorAll("span, div") ?? [])].map(node => node.textContent);
    expect(labels).toEqual(expect.arrayContaining(["0", "Weak", "Caveat"]));
  });

  it("headline shows 5–6, the certain band and which test is missing", () => {
    const { container } = render(<CompactVerdictCard verdict={verdict({})} bands={[]} />);
    const text = container.textContent ?? "";
    expect(text).toContain("5–6");
    expect(text).toContain("Middle");
    expect(text).toContain("1 test unavailable: Rising Gross Margin. Middle either way.");
    expect(text).not.toContain("Insufficient data");
  });

  it("an uncertain range shows no band and says the band depends on the missing result", () => {
    const { container } = render(
      <CompactVerdictCard verdict={verdict({ score_range: RANGE_7_8, band_label: null })} bands={[]} />,
    );
    const text = container.textContent ?? "";
    expect(text).toContain("7–8");
    expect(text).toContain("Its band depends on the missing result.");
    expect(text).not.toContain("Strong");
  });

  it("nothing known still reads Insufficient data", () => {
    const { container } = render(
      <CompactVerdictCard verdict={verdict({ score_range: null, band_label: null })} bands={[]} />,
    );
    expect(container.textContent).toContain("Insufficient data");
  });

  it("lens row prints the range and band, not Insufficient data", () => {
    const { container } = render(<LensCard lens={lens({})} />);
    const summary = container.querySelector("summary")?.textContent ?? "";
    expect(summary).toContain("5–6 · 1 test unavailable");
    expect(summary).toContain("Middle");
    expect(summary).not.toContain("Insufficient data");
  });

  it.each([true, false])("reports nine unavailable tests in the empty year's footer (coverage supplied: %s)", (supplied) => {
    const signals = Array.from({ length: 9 }, (_, i) => ({
      signal_key: String(i), status: "insufficient_data", value: null, provenance: [], market_sources: [],
    }));
    const { container } = render(<SignalBreakdown lens={lens({
      signals, score_range: null,
      signal_coverage: supplied ? { passed: 0, failed: 0, unavailable: 9, unavailable_signals: [] } : undefined,
    })} />);
    expect(container.querySelector("[data-footer]")?.textContent).toBe("Insufficient data · 9 tests unavailable");
  });

  it("breakdown footer counts the unavailable test instead of implying it failed", () => {
    const signals = [
      ...Array.from({ length: 5 }, (_, i) => ({ signal_key: `p${i}`, status: "pass" })),
      ...Array.from({ length: 3 }, (_, i) => ({ signal_key: `f${i}`, status: "fail" })),
      { signal_key: "gross_margin_increasing", status: "insufficient_data" },
    ].map((s) => ({ ...s, value: null, provenance: [], market_sources: [] }));
    const { container } = render(<SignalBreakdown lens={lens({ signals })} />);
    expect(container.querySelector("[data-footer]")?.textContent).toBe("5 of 9 met, 1 test unavailable");
  });
});

describe("verdict glyph", () => {
  it("a range keeps the dashed spoke: no point is plotted at either bound", () => {
    expect(axisState(verdict({}))).toMatchObject({ label: "5–6 · Middle · 1 test unavailable", dashed: true, pct: 22 });
    expect(axisState(verdict({ score_range: RANGE_7_8, band_label: null }))).toMatchObject({
      label: "7–8 · 1 test unavailable", tone: "pending", dashed: true,
    });
  });
});

describe("comparison", () => {
  it("keeps zero visible on the comparison and glyph when all nine tests failed", () => {
    const complete = verdict({ aggregate_value: 0, display_value: "0", band_label: "Weak", score_range: null,
      signal_coverage: { passed: 0, failed: 9, unavailable: 0, unavailable_signals: [] }, missing_signals: [] });
    expect(axisState(complete)).toMatchObject({ label: "0 · Weak", dashed: false });
    const { container } = render(<VerdictCell verdict={complete} />);
    expect(container.textContent).toContain("0Weak");
  });

  it("shows the range and missing-test count alongside a certain comparison band", () => {
    const { container } = render(<VerdictCell verdict={verdict({})} />);
    expect(container.textContent).toContain("5–6");
    expect(container.textContent).toContain("Middle");
    expect(container.textContent).toContain("1 test unavailable");
  });

  it("a certain band compares as that band; an uncertain range by its range", () => {
    expect(cellKey(verdict({}))).toBe("computed|Middle|gross_margin_increasing");
    expect(cellKey(verdict({ score_range: RANGE_7_8, band_label: null }))).toBe(
      "computed|7–8|gross_margin_increasing",
    );
    const { container } = render(<VerdictCell verdict={verdict({ score_range: RANGE_7_8, band_label: null })} />);
    expect(container.textContent).toContain("7–8");
    expect(container.textContent).not.toContain("Insufficient data");
  });
});

describe("history", () => {
  const history: ModelHistory = {
    model: "piotroski", category: "quality_health", latest_observed_fiscal_year: 2025,
    latest_scored_fiscal_year: 2025, scored_count: 2, total_count: 2,
    reading: "Middle for 2 consecutive years through FY2025.",
    years: [
      { fiscal_year: 2025, aggregate_value: null, display_value: null, score_range: RANGE_5_6, band_label: "Middle",
        formula_version: "piotroski_v2", applicability: "computed", missing_reason: null },
      { fiscal_year: 2024, aggregate_value: 6, display_value: "6", score_range: null, band_label: "Middle",
        formula_version: "piotroski_v2", applicability: "computed", missing_reason: null },
    ],
    bands: [{ label: "Strong", min: 8, max: 9 }, { label: "Middle", min: 2, max: 7 }, { label: "Weak", min: 0, max: 1 }],
    bands_citation: null, bands_unavailable_reason: null,
  };

  it("headline and year row print the range and its missing test; the chart draws a bar", () => {
    const { container } = render(
      <ModelTrendCard history={history} label="Piotroski F-Score" lenses={[]} renderYear={() => null} />,
    );
    const headline = container.querySelector("[data-model-trend]")?.textContent ?? "";
    expect(headline).toContain("5–6");
    expect(headline).toContain("1 test unavailable: Rising Gross Margin");
    expect(container.querySelector('[data-history-year="2025"]')?.textContent).toContain("5–6");
    const bar = container.querySelector('[data-history-range="2025"]');
    expect(bar?.getAttribute("aria-label")).toBe("FY2025: 5–6, 1 test unavailable; Middle");
  });
});

describe("what changed", () => {
  it("a v1 -> v2 rescore prints 5 -> 5–6, not 5 -> —", () => {
    const changes: Changes = {
      state: "ok", cik: "0000000001", ticker: "TEST", since: "2026-01-01T00:00:00Z", data_quality_changes: [],
      run_changes: [{
        model: "piotroski", fiscal_year: 2025, kinds: ["score_coverage_change"],
        prior_accession_number: "0000000001-26-000001", current_accession_number: "0000000001-26-000001",
        prior_aggregate: 5, current_aggregate: null, prior_display: "5", current_display: null,
        prior_range: null, current_range: RANGE_5_6,
        prior_band_label: "Middle", current_band_label: "Middle",
        signal_changes: [], fact_changes: [], version_caveat: "Comparison spans a rule change.",
      }],
    } as Changes;
    const { container } = render(<WhatChanged changes={changes} cik="0000000001" />);
    expect(container.textContent).toContain("Score coverage changed from 5 to 5–6.");
    expect(container.querySelector("[data-score-line]")?.getAttribute("title")).toBe("5 → 5–6");
    expect(container.textContent).not.toContain("Score moved");
    expect(container.textContent).not.toContain("to —");
  });
});

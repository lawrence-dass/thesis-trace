/** @vitest-environment jsdom */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CompanyPage from "./page";
import type { LensScore } from "./CompanyReport";
import type { ModelHistory } from "../../components/ModelTrendCard";
import type { BreakdownSignal } from "../../components/SignalBreakdown";

const ACCESSION = "0001628280-24-010047";
const categories = { altman: "quality_health", piotroski: "quality_health", beneish: "integrity", sloan: "integrity" };

function lens(model: string, year: number, value: number | null, shown: string | null, band: string | null): LensScore {
  const signals: BreakdownSignal[] = [{
    signal_key: model === "altman" ? "x4_market_value_equity" : "roa_positive",
    status: value === null ? "insufficient_data" : "pass", value,
    input_display: shown, weight_display: "0.6", contribution_display: shown,
    provenance: [{ accession_number: ACCESSION, canonical_concept: "net_income", fiscal_year: year }],
    market_sources: model === "altman" && year === 2023 ? [{ kind: "market_price", source: "tiingo", date: "2023-12-29", value_display: "106.20 USD" }] : [],
  }];
  return {
    model, fiscal_year: year, category: categories[model as keyof typeof categories],
    aggregate_value: value, display_value: shown, band_label: band,
    applicability: year === 2023 ? "computed_with_caveat" : "computed",
    caveat_reason: year === 2023 ? `${model} stored caveat FY2023` : null,
    signal_kind: "component",
    signals,
    trajectory: {
      direction: "improving", label: `Stored ${model} direction FY${year}`,
      from_fiscal_year: year - 1, to_fiscal_year: year, from_value: 1, to_value: value,
      attribution: "ThesisTrace presentation rule", spec_version: "trajectory_v1",
    },
  };
}

const SCORES = [
  lens("altman", 2025, null, null, null), lens("altman", 2023, 2.987, "2.987", "Grey"), lens("altman", 2022, 0, "0.00", "Distress"),
  lens("piotroski", 2025, 7, "7", "Middle"), lens("piotroski", 2023, 1, "1", "Weak"),
  lens("beneish", 2025, -2.5, "-2.50", "No manipulation flag"), lens("beneish", 2023, 20.84, "20.84", "Manipulation flag"),
  lens("sloan", 2025, -0.1, "-0.100", "Low accruals (higher quality)"), lens("sloan", 2023, 0, "0.000", "Low accruals (higher quality)"),
];
const HISTORIES: ModelHistory[] = Object.keys(categories).map((model) => ({
  model, category: categories[model as keyof typeof categories],
  latest_observed_fiscal_year: 2025, latest_scored_fiscal_year: model === "altman" ? 2023 : 2025,
  scored_count: 2, total_count: 4,
  reading: model === "altman" ? "No score since FY2023; the most recent year, FY2025, has no score." : `${model} reading authored by Python.`,
  years: [2025, 2024, 2023, 2022].map((year) => {
    const row = SCORES.find((s) => s.model === model && s.fiscal_year === year);
    return {
      fiscal_year: year, aggregate_value: row?.aggregate_value ?? null, display_value: row?.display_value ?? null,
      band_label: row?.band_label ?? null, formula_version: row ? `${model}_v1` : null,
      applicability: row?.applicability ?? null,
      missing_reason: row?.aggregate_value != null ? null : row ? "Insufficient data: missing Market Value of Equity." : "No stored run for this fiscal year.",
    };
  }),
  bands: model === "altman" ? [{ label: "Safe", above: 2.99 }, { label: "Grey", min: 1.81, max: 2.99 }, { label: "Distress", below: 1.81 }] : [],
  bands_citation: model === "altman" ? "Altman (1968), Journal of Finance" : null,
  bands_unavailable_reason: model === "beneish" ? "Shared band shading is omitted because historical formula versions use different band definitions." : null,
}));

function setup(histories: ModelHistory[] | null = HISTORIES, generation = "one-snapshot", scores: LensScore[] = SCORES) {
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    const body = path.endsWith("/overview") ? {
      state: "ok", generation, cik: "0000021344", ticker: "KO", name: "History company",
      scores, ...(histories === null ? {} : { model_histories: histories }),
    } : path.endsWith("/explanation") ? {
      explanations: scores.map((s) => ({ model: s.model, fiscal_year: s.fiscal_year, text: `${s.model} explanation for FY${s.fiscal_year}.`, citations: [] })),
    } : path.endsWith("/changes") ? { state: "ok", generation, comparison_state: "no_prior_state" }
      : path.endsWith("/citations") ? {
        state: "ok", generation: "one-snapshot", facts: [{
          canonical_concept: "net_income", fiscal_year: 2023, accession_number: ACCESSION,
          value: "200", unit: "USD", derivation: null, source_tag: "us-gaap:NetIncomeLoss", restated: false,
        }], filings: { [ACCESSION]: {
          form_type: "10-K", filing_date: "2024-02-20", fiscal_year: 2023, fiscal_year_end: "2023-12-31",
          primary_document: "ko-20231231.htm", is_inline_xbrl: true,
        } }, rules: {},
      } : {};
    return new Response(JSON.stringify(body));
  }));
}

beforeEach(() => vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("company report trend wiring", () => {
  it("groups all four models in their own sections and keeps Python's stale FY/reading/counts/strings", async () => {
    setup();
    const { container } = render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    expect(container.querySelectorAll("[data-model-trend]").length).toBe(4);
    expect([...container.querySelectorAll('#financial-health [data-model-trend]')].map((e) => e.getAttribute("data-model-trend"))).toEqual(["altman", "piotroski"]);
    expect([...container.querySelectorAll('#integrity-evidence [data-model-trend]')].map((e) => e.getAttribute("data-model-trend"))).toEqual(["beneish", "sloan"]);
    const headline = container.querySelector('[data-model-trend="altman"]')!;
    expect(headline.textContent).toContain("2.987");
    expect(headline.textContent).toContain("FY2023");
    expect(headline.textContent).not.toContain("FY2025");
    expect(screen.getByText("No score since FY2023; the most recent year, FY2025, has no score.")).toBeTruthy();
    expect(screen.queryAllByText("See every year (2 scored of 4)")).toHaveLength(4);
    for (const summary of screen.getAllByText("See every year (2 scored of 4)")) {
      expect(summary.closest("details")?.hasAttribute("open")).toBe(false);
    }
    expect(screen.getAllByText("0.00").length).toBeGreaterThan(0);
    expect(screen.queryByText("2.99")).toBeNull();
    const table = screen.getByRole("table", { name: "Altman Z-Score every fiscal year", hidden: true });
    expect([...table.querySelectorAll("[data-history-year]")].map((e) => e.getAttribute("data-history-year"))).toEqual(["2025", "2024", "2023", "2022"]);
    expect(table.querySelector('[data-history-year="2024"] details')).toBeNull();
    expect(table.querySelector('[data-history-year="2024"]')?.textContent).toContain("No stored run for this fiscal year.");
    expect(table.querySelector('[data-history-year="2025"]')?.textContent).toContain("Insufficient data: missing Market Value of Equity.");
  });

  it("keeps every year's own explanation, caveat, trajectory, methodology and filing/market sources", async () => {
    setup();
    const { container } = render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const table = screen.getByRole("table", { name: "Altman Z-Score every fiscal year", hidden: true });
    const history = table.closest("details")!;
    fireEvent.click(history.querySelector("summary")!);
    // jsdom doesn't implement native summary toggling; verify the native controls,
    // then open them as the browser would so the source dialog is reachable.
    history.open = true;
    const row = table.querySelector('[data-history-year="2023"]')!;
    const yearDetails = row.querySelector("details")!;
    expect(yearDetails.open).toBe(false);
    expect(yearDetails.querySelector("summary")?.getAttribute("aria-label")).toBe("FY2023 Altman Z-Score breakdown; 2.987; Grey; Caveat; Stored altman direction FY2023; FY2022 → FY2023");
    expect(table.querySelector('[data-history-year="2025"] summary')?.getAttribute("aria-label")).toBe("FY2025 Altman Z-Score breakdown; No score; Insufficient data: missing Market Value of Equity.; Stored altman direction FY2025; FY2024 → FY2025");
    yearDetails.open = true;
    expect(row.textContent).toContain("altman explanation for FY2023.");
    expect(row.textContent).not.toContain("altman explanation for FY2025.");
    expect(row.textContent).toContain("altman stored caveat FY2023");
    expect(row.textContent).toContain("Formula version: altman_v1");
    expect(row.textContent).toContain("Stored altman direction FY2023");
    expect(row.querySelector('a[href="/methodology/altman"]')).toBeTruthy();
    expect(row.querySelector('[data-market-source="market_price"]')?.getAttribute("title")).toBe("Fiscal-year-end closing price: 106.20 USD (Tiingo close, 2023-12-29). Market data, not an SEC filing.");
    const sources = within(row as HTMLElement).queryAllByRole("button", { name: /Net income.*FY2023/ });
    expect(sources).toHaveLength(1);
    fireEvent.click(sources[0]);
    const dialog = screen.getByRole("dialog");
    expect(dialog.textContent).toContain("200 USD");
    expect(dialog.querySelector("a")?.getAttribute("href")).toBe("https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828024010047/ko-20231231.htm");
    expect(container.querySelector('[data-model-trend="beneish"]')?.closest("section")?.id).toBe("integrity-evidence");
    expect(screen.getByText("Shared band shading is omitted because historical formula versions use different band definitions.")).toBeTruthy();
    for (const history of HISTORIES) {
      const yearTable = screen.getByRole("table", { name: `${history.model === "altman" ? "Altman Z-Score" : history.model === "piotroski" ? "Piotroski F-Score" : history.model === "beneish" ? "Beneish M-Score" : "Sloan Accruals"} every fiscal year`, hidden: true });
      for (const stored of SCORES.filter((s) => s.model === history.model)) {
        const storedRow = yearTable.querySelector(`[data-history-year="${stored.fiscal_year}"]`)!;
        expect(storedRow.textContent).toContain(`${stored.model} explanation for FY${stored.fiscal_year}.`);
        expect(storedRow.textContent).toContain(`Stored ${stored.model} direction FY${stored.fiscal_year}`);
        if (stored.caveat_reason) expect(storedRow.textContent).toContain(stored.caveat_reason);
      }
    }
  });

  it("draws separate segments at gaps, keeps outliers in range, and labels the zones at their y positions", async () => {
    const altman = { ...HISTORIES[0], years: [
      { ...HISTORIES[0].years[0], aggregate_value: 20.84, display_value: "20.84", band_label: "Safe" },
      ...HISTORIES[0].years.slice(1),
    ] };
    setup([altman, ...HISTORIES.slice(1)]);
    const { container } = render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const chart = screen.getByRole("region", { name: "Altman Z-Score chart; scroll horizontally on smaller screens" });
    expect(chart.getAttribute("tabindex")).toBe("0");
    expect(chart.className).toContain("overflow-x-auto");
    expect(chart.querySelector("svg")?.classList.contains("min-w-[720px]")).toBe(true);
    expect(chart.querySelectorAll("[data-history-segment]").length).toBe(2);
    expect([...chart.querySelectorAll("[data-history-segment]")].map((line) =>
      line.getAttribute("points")!.trim().split(/\s+/).map((point) => point.split(",").map(Number)),
    )).toEqual([
      [...chart.querySelectorAll("circle")].slice(0, 2).map((point) => [Number(point.getAttribute("cx")), Number(point.getAttribute("cy"))]),
      [...chart.querySelectorAll("circle")].slice(2).map((point) => [Number(point.getAttribute("cx")), Number(point.getAttribute("cy"))]),
    ]);
    expect([...chart.querySelectorAll("circle")].map((point) => Number(point.getAttribute("cx")))).toEqual([24, 176, 480]);
    const circleYs = [...chart.querySelectorAll("circle")].map((point) => Number(point.getAttribute("cy")));
    // Literal values 0 < 2.987 < 20.84 must rise on this SVG's inverted y axis.
    expect(circleYs[0]).toBeGreaterThan(circleYs[1]);
    expect(circleYs[1]).toBeGreaterThan(circleYs[2]);
    expect([...chart.querySelectorAll("circle")].map((p) => p.getAttribute("aria-label"))).toEqual([
      "FY2022: 0.00; Distress", "FY2023: 2.987; Grey", "FY2025: 20.84; Safe",
    ]);
    expect([...chart.querySelectorAll("circle title")].map((title) => title.textContent)).toEqual([
      "FY2022: 0.00; Distress", "FY2023: 2.987; Grey", "FY2025: 20.84; Safe",
    ]);
    for (const point of chart.querySelectorAll("circle")) {
      expect(Number(point.getAttribute("cy"))).toBeGreaterThan(16);
      expect(Number(point.getAttribute("cy"))).toBeLessThan(146);
      expect(point.getAttribute("tabindex")).toBe("0");
    }
    expect(container.querySelectorAll("[data-history-zone]").length).toBe(3);
    for (const zone of chart.querySelectorAll("[data-history-zone]")) {
      const rect = chart.querySelector(`[data-history-zone-background="${zone.getAttribute("data-history-zone")}"]`)!, text = zone.querySelector("text")!;
      const leader = zone.querySelector("[data-zone-leader]")!;
      expect(text.textContent).toBe(zone.getAttribute("data-history-zone"));
      expect(Number(leader.getAttribute("y1"))).toBeCloseTo(Number(rect.getAttribute("y")) + Number(rect.getAttribute("height")) / 2, 12);
      expect(leader.getAttribute("y2")).toBe(text.getAttribute("y"));
    }
  });

  it("separates compressed band labels for a literal large outlier without moving their zone centres or clipping scores", async () => {
    const outlier = { ...HISTORIES[0], latest_scored_fiscal_year: 2025, years: [
      { ...HISTORIES[0].years[0], aggregate_value: 10000000000.014999, display_value: "10000000000.01", band_label: "Safe" },
      ...HISTORIES[0].years.slice(1),
    ] };
    setup([outlier, ...HISTORIES.slice(1)]);
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const chart = screen.getByRole("region", { name: "Altman Z-Score chart; scroll horizontally on smaller screens" });
    const labels = [...chart.querySelectorAll("[data-history-zone] text")];
    expect(labels.map((text) => text.textContent)).toEqual(["Safe", "Grey", "Distress"]);
    const labelYs = labels.map((text) => Number(text.getAttribute("y")));
    expect(labelYs[1]).toBe(124);
    expect(labelYs[2]).toBe(140);
    expect(labelYs[1] - labelYs[0]).toBeGreaterThanOrEqual(16);
    expect(labelYs[2] - labelYs[1]).toBeGreaterThanOrEqual(16);
    for (const zone of chart.querySelectorAll("[data-history-zone]")) {
      const rect = chart.querySelector(`[data-history-zone-background="${zone.getAttribute("data-history-zone")}"]`)!;
      const leader = zone.querySelector("[data-zone-leader]")!;
      expect(Number(leader.getAttribute("y1"))).toBeCloseTo(Number(rect.getAttribute("y")) + Number(rect.getAttribute("height")) / 2, 12);
      expect(leader.getAttribute("y2")).toBe(zone.querySelector("text")?.getAttribute("y"));
    }
    expect(chart.querySelector('[data-history-zone="Grey"] line')?.getAttribute("y1")).not.toBe("124");
    const points = [...chart.querySelectorAll("circle")];
    expect(points.map((point) => point.getAttribute("aria-label"))).toEqual([
      "FY2022: 0.00; Distress", "FY2023: 2.987; Grey", "FY2025: 10000000000.01; Safe",
    ]);
    for (const point of points) {
      expect(Number(point.getAttribute("cy"))).toBeGreaterThan(16);
      expect(Number(point.getAttribute("cy"))).toBeLessThan(146);
    }
  });

  it("centres the one year label with a single-year score", async () => {
    const single = { ...HISTORIES[0], latest_scored_fiscal_year: 2023, latest_observed_fiscal_year: 2023,
      scored_count: 1, total_count: 1, years: [HISTORIES[0].years[2]],
    };
    setup([single]);
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const chart = screen.getByRole("region", { name: "Altman Z-Score chart; scroll horizontally on smaller screens" });
    const yearLabels = [...chart.querySelectorAll("svg text")].filter((text) => text.textContent === "FY2023");
    expect(yearLabels).toHaveLength(1);
    expect(yearLabels[0].getAttribute("x")).toBe("252");
    expect(yearLabels[0].getAttribute("text-anchor")).toBe("middle");
    expect(chart.querySelector("circle")?.getAttribute("cx")).toBe("252");
  });

  it("identifies a historical formula version when shared band shading is omitted", async () => {
    const historical = { ...HISTORIES[2], years: HISTORIES[2].years.map((year) => year.fiscal_year === 2023 ? { ...year, formula_version: "beneish_legacy_v0" } : year) };
    setup([HISTORIES[0], HISTORIES[1], historical, HISTORIES[3]]);
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const table = screen.getByRole("table", { name: "Beneish M-Score every fiscal year", hidden: true });
    table.closest("details")!.open = true;
    const row = table.querySelector('[data-history-year="2023"]')!;
    row.querySelector("details")!.open = true;
    expect(row.textContent).toContain("Formula version: beneish_legacy_v0");
    expect(row.textContent).not.toContain("Formula version: beneish_v1");
    expect(screen.getByText("Shared band shading is omitted because historical formula versions use different band definitions.")).toBeTruthy();
  });

  it("dates an older excluded run separately from a later missing run without a fabricated score or chart", async () => {
    const missing = { ...HISTORIES[0], latest_scored_fiscal_year: null, scored_count: 0,
      reading: "No scored year is available. FY2024: Excluded from this model's scope. No stored run for the most recent year, FY2025.",
      years: HISTORIES[0].years.map((y) => ({ ...y, aggregate_value: null, display_value: null, band_label: null,
        formula_version: y.fiscal_year === 2024 ? "altman_v1" : null,
        applicability: y.fiscal_year === 2024 ? "excluded_out_of_scope" : null,
        missing_reason: y.fiscal_year === 2024 ? "Excluded from this model's scope." : "No stored run for this fiscal year.",
      })),
    };
    const excluded = { ...lens("altman", 2024, null, null, null), applicability: "excluded_out_of_scope" };
    setup([missing, ...HISTORIES.slice(1)], "one-snapshot", [excluded, ...SCORES.filter((score) => score.model !== "altman")]);
    const { container } = render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const headline = container.querySelector('[data-model-trend="altman"]')!;
    expect(headline.textContent).toContain("No scored year");
    expect(headline.textContent).toContain("Latest stored run: FY2024");
    expect(headline.textContent).toContain("Out of scope");
    expect(headline.textContent).toContain("Excluded from this model's scope.");
    expect(headline.textContent).not.toContain("FY2025");
    expect(screen.queryByRole("region", { name: /Altman Z-Score chart/ })).toBeNull();
    expect(screen.getByText("See every year (0 scored of 4)")).toBeTruthy();
    const table = screen.getByRole("table", { name: "Altman Z-Score every fiscal year", hidden: true });
    expect(table.querySelector('[data-history-year="2025"]')?.textContent).toBe("FY2025—No stored run for this fiscal year.");
    expect(table.querySelector('[data-history-year="2025"] details')).toBeNull();
    expect(table.querySelector('[data-history-year="2024"]')?.textContent).toContain("Out of scope");
    expect(screen.getByText("No scored year is available. FY2024: Excluded from this model's scope. No stored run for the most recent year, FY2025.")).toBeTruthy();
  });

  it("keeps the existing yearly cards when the old API lacks history metadata", async () => {
    setup(null);
    const { container } = render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    expect(container.querySelectorAll("[data-model-trend]").length).toBe(0);
    expect(container.querySelectorAll("[data-breakdown]").length).toBe(9);
    expect(screen.getByText("altman explanation for FY2023.")).toBeTruthy();
    expect(screen.getByText("altman explanation for FY2025.")).toBeTruthy();
  });

  it("keeps citation-generation protection for a folded historical year", async () => {
    setup(HISTORIES, "newer-report");
    render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
    const yearTable = screen.getByRole("table", { name: "Altman Z-Score every fiscal year", hidden: true });
    yearTable.closest("details")!.open = true;
    const row = yearTable.querySelector('[data-history-year="2023"]')!;
    row.querySelector("details")!.open = true;
    fireEvent.click(within(row as HTMLElement).getByRole("button", { name: /Net income.*FY2023/ }));
    const dialog = screen.getByRole("dialog");
    expect(dialog.textContent).toContain("details couldn't be loaded");
    expect(dialog.textContent).not.toContain("200 USD");
    expect(dialog.querySelector("a")?.getAttribute("href")).toBe("https://www.sec.gov/Archives/edgar/data/21344/000162828024010047/");
  });
});

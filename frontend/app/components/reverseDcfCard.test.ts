import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ReverseDcfCard, type ReverseDcf } from "./ReverseDcf";
import {
  axisTicks,
  barRows,
  barsAriaLabel,
  barsCaption,
  formatMultiple,
  marketValueText,
  possessive,
  priceSentence,
  rangeFigures,
  scaleMax,
  sentenceText,
  shortName,
  teaserText,
  trackPct,
} from "./reverseDcfCard";
import { scrollOffsetOnOpen } from "./SensitivityDetails";

/** AAPL FY2026 as the dev store holds it under reverse_dcf_v2 (2026-11-29). */
function aapl(overrides: Partial<ReverseDcf> = {}): ReverseDcf {
  return {
    fiscal_year: 2026,
    implied_growth: 0.276413992,
    insufficient_data: false,
    reason: null,
    range_low: 0.0838766247,
    range_high: 0.4086853415,
    resolved_cells: 35,
    total_cells: 35,
    discount_rate: 0.1,
    terminal_growth: 0.025,
    horizon_years: 5,
    historical_revenue_cagr: 0.1524658447,
    historical_from_fiscal_year: 2009,
    historical_to_fiscal_year: 2026,
    implied_multiple: 3.3880213,
    range_low_multiple: 1.4960157,
    range_high_multiple: 5.5468129,
    historical_multiple: 2.0331,
    recent_revenue_cagr: 0.0553,
    recent_multiple: 1.3089,
    recent_from_fiscal_year: 2021,
    recent_to_fiscal_year: 2026,
    operands: [
      { name: "market_cap", value: 4_956_520_000_000, unit: "USD" },
      { name: "market_price", value: 341.07, unit: "USD", observed_on: "2026-09-25", source: "tiingo" },
    ],
    sensitivity: [
      { discount_rate: 0.07, terminal_growth: 0.035, implied_growth: 0.0838766247, reason: null },
      { discount_rate: 0.1, terminal_growth: 0.025, implied_growth: 0.276413992, reason: null },
      { discount_rate: 0.08, terminal_growth: 0.035, implied_growth: 0.1446856111, reason: null },
      { discount_rate: 0.13, terminal_growth: 0.015, implied_growth: 0.4086853415, reason: null },
    ],
    caveats: [],
    attribution: "This is not a valuation and not a price target.",
    spec_version: "reverse_dcf_v2",
    ...overrides,
  };
}

const text = (html: string) => html.replace(/<[^>]*>/g, "").replace(/&#x27;/g, "'").replace(/&#x2019;/g, "’");

describe("the sentence (AC 8)", () => {
  it("is mockup A's wording verbatim, filled from AAPL's stored figures", () => {
    expect(sentenceText(priceSentence(aapl(), "Apple Inc.")!)).toBe(
      "For Apple's $4.96T market value to make sense, its revenue would need to grow about " +
        "27.6% a year for the next 5 years. Since FY2009 it has grown 15.2% a year on average.",
    );
  });

  it("marks exactly the three numbers the bars repeat", () => {
    const figures = priceSentence(aapl(), "Apple Inc.")!.filter((s) => s.figure).map((s) => s.text);
    expect(figures).toEqual(["$4.96T", "27.6% a year", "15.2% a year"]);
  });

  it("says 'shrink' for a negative implied rate, never 'grow about -3.1%' (AC 12)", () => {
    const s = sentenceText(priceSentence(aapl({ implied_growth: -0.031 }), "Apple Inc.")!);
    expect(s).toContain("would need to shrink by about 3.1% a year");
    expect(s).not.toContain("-");
  });

  it("says 'shrunk' for a negative long-run record", () => {
    const s = sentenceText(priceSentence(aapl({ historical_revenue_cagr: -0.02 }), "Apple Inc.")!);
    expect(s).toContain("Since FY2009 it has shrunk by 2.0% a year on average.");
  });

  it("labels a CAD filer's market value as Canadian dollars (AC 15)", () => {
    const dcf = aapl({ operands: [{ name: "market_cap", value: 102_420_000_000, unit: "CAD" }] });
    expect(sentenceText(priceSentence(dcf, "Canadian Pacific Kansas City Limited")!)).toMatch(
      /^For Canadian Pacific Kansas City's C\$102\.42B market value/,
    );
  });

  it("keeps an unknown currency's code rather than guessing a sign", () => {
    expect(marketValueText({ operands: [{ name: "market_cap", value: 2e9, unit: "EUR" }] })).toBe("2.00B EUR");
  });

  it("drops the long-run sentence when there is no long-run record", () => {
    const s = sentenceText(priceSentence(aapl({ historical_revenue_cagr: null }), "Apple Inc.")!);
    expect(s.endsWith("for the next 5 years.")).toBe(true);
  });

  it("is absent when there is no implied rate, so the card leads with the reason (AC 13)", () => {
    expect(priceSentence(aapl({ insufficient_data: true, implied_growth: null }), "Suncor Energy Inc.")).toBeNull();
  });
});

describe("shortName and possessive", () => {
  it.each([
    ["Apple Inc.", "Apple"],
    ["NIKE, Inc.", "NIKE"],
    ["The Coca-Cola Company", "Coca-Cola"],
    ["Microsoft Corporation", "Microsoft"],
    ["Canadian Pacific Kansas City Limited", "Canadian Pacific Kansas City"],
    ["BCE Inc.", "BCE"],
    // The universe's readable names, which the page now passes (display_name).
    ["The Campbell's Company", "Campbell's"],
    ["Cameco Corporation", "Cameco"],
    ["NVIDIA Corporation", "NVIDIA"],
    ["Inc.", "Inc."],
  ])("%s → %s", (name, short) => {
    expect(shortName(name)).toBe(short);
  });

  it("does not add 's to a name ending in s", () => {
    expect(possessive("Zoetis")).toBe("Zoetis'");
    expect(possessive("Apple")).toBe("Apple's");
  });

  it("leaves an already-possessive name alone — CPB rendered 'Campbell's'' live", () => {
    expect(possessive(shortName("The Campbell's Company"))).toBe("Campbell's");
    expect(possessive("McDonald’s")).toBe("McDonald’s");
  });
});

describe("the bars (AC 9)", () => {
  it("are last 5 years, long-run pace, what the price needs — in that order, both units each", () => {
    const rows = barRows(aapl());
    expect(rows.map((r) => [r.label, formatMultiple(r.multiple)])).toEqual([
      ["Last 5 years", "×1.3"],
      ["Long-run pace", "×2.0"],
      ["What the price needs", "×3.4"],
    ]);
    expect(rows[0].sub).toBe("actual, FY2021 → FY2026");
    expect(rows[1].sub).toBe("average since FY2009, per 5 years");
    expect(rows[2]).toMatchObject({ kind: "assumed", whisker: { low: 1.4960157, high: 5.5468129 } });
  });

  it("names a short window for what it is, never as five years (AC 14)", () => {
    const rows = barRows(aapl({ recent_from_fiscal_year: 2023 }));
    expect(rows[0].label).toBe("Last 3 years");
    expect(rows[0].sub).toBe("actual, FY2023 → FY2026");
  });

  it("keeps only the two track-record rows when the price has no answer (SU, AC 13)", () => {
    const rows = barRows(
      aapl({ insufficient_data: true, implied_growth: null, implied_multiple: null, range_low_multiple: null }),
    );
    expect(rows.map((r) => r.key)).toEqual(["recent", "long-run"]);
  });

  it("omits a row whose stored figure is absent rather than drawing it at zero", () => {
    expect(barRows(aapl({ recent_multiple: null })).map((r) => r.key)).toEqual(["long-run", "implied"]);
  });

  it("states every value in the accessible label", () => {
    expect(barsAriaLabel(barRows(aapl()), 5)).toBe(
      "Revenue growth over 5 years: last 5 years 1.3 times (5.5% a year), long-run pace 2.0 times (15.2% a year), " +
        "what the price needs 3.4 times (27.6% a year), range 1.5 to 5.5 times",
    );
  });
});

describe("the shared axis", () => {
  it("is mockup D's ×6 for AAPL", () => {
    expect(scaleMax(barRows(aapl()))).toBe(6);
  });

  it("widens for NVDA's ×12.95 last five years instead of clipping it", () => {
    const max = scaleMax(barRows(aapl({ recent_multiple: 12.95 })));
    expect(max).toBe(15);
    expect(trackPct(12.95, max)).toBeLessThan(100);
  });

  it("never ends at ×1, so 'no growth' sits inside the axis (OTEX: ×1.03 needed)", () => {
    const rows = barRows(
      aapl({
        implied_multiple: 1.03, range_low_multiple: 0.47, range_high_multiple: 1.65,
        historical_multiple: 1.77, recent_multiple: 1.55,
      }),
    );
    expect(scaleMax(rows)).toBe(2);
    expect(trackPct(1, 2)).toBe(50);
  });

  it("keeps a shrinking multiple left of the ×1 tick (AC 12)", () => {
    expect(trackPct(0.59, 6)).toBeLessThan(trackPct(1, 6));
  });

  it("clamps to the track", () => {
    expect(trackPct(99, 6)).toBe(100);
    expect(trackPct(-1, 6)).toBe(0);
  });

  it("labels ×0, ×1, a midpoint and the end, every label short", () => {
    expect(axisTicks(6).map((t) => t.label)).toEqual(["×0", "×1", "×3", "×6"]);
    // At ×2 the midpoint IS ×1.
    expect(axisTicks(2).map((t) => t.label)).toEqual(["×0", "×1", "×2"]);
    // Found rendering AAPL at 741px: a long ×1 label 50px from ×0 read "×01 = no growth".
    // NVDA's axis is ×0 ×1 ×7.5 ×15: four characters at most.
    expect(Math.max(...axisTicks(15).map((t) => t.label.length))).toBeLessThanOrEqual(4);
  });

  it("states what ×1 means in the caption instead", () => {
    expect(barsCaption(true, 5)).toContain("(×1 = no growth)");
    expect(barsCaption(false, 5)).toContain("(×1 = no growth)");
  });
});

describe("the range line (AC 10)", () => {
  it("gives AAPL's range in both units", () => {
    expect(rangeFigures(aapl())).toEqual({ low: "8.4%", high: "40.9%", lowMultiple: "×1.5", highMultiple: "×5.5" });
  });

  it("keeps the sign of a range that crosses zero", () => {
    expect(rangeFigures(aapl({ range_low: -0.0103 }))?.low).toBe("−1.0%");
  });

  it("never prints ×1.0 for a multiple that is not 1 — BCE's range low, live", () => {
    // −0.9% a year is ×0.96; one decimal read "between −0.9% … (×1.0 …)".
    expect(rangeFigures(aapl({ range_low: -0.0092, range_low_multiple: 0.9557 }))).toMatchObject({
      low: "−0.9%",
      lowMultiple: "×0.96",
    });
    expect(formatMultiple(1.04)).toBe("×1.04");
    expect(formatMultiple(1)).toBe("×1.0");
    expect(formatMultiple(1.31)).toBe("×1.3");
  });

  it("is null without a band", () => {
    expect(rangeFigures(aapl({ range_low: null }))).toBeNull();
  });
});

describe("the accordion (AC 11)", () => {
  it("counts the cells needing no more than the long-run pace, from the stored cells", () => {
    expect(teaserText(aapl().sensitivity!, 0.1524658447, "Apple Inc.")).toBe(
      "See the answer under all 4 assumption settings, and every input. " +
        "In 2 of them the price needs no more growth than Apple's long-run average.",
    );
  });

  it("does not count an unresolved cell as meeting the pace", () => {
    const cells = [{ implied_growth: null }, { implied_growth: 0.05 }];
    expect(teaserText(cells, 0.1, "Apple Inc.")).toContain("In 1 of them");
  });

  it("offers only the inputs when there is no grid", () => {
    expect(teaserText([], 0.1, "Suncor Energy Inc.")).toBe("See every input the figure was solved from.");
  });

  it("scrolls on open only when the header is in the lower 40% of the screen", () => {
    expect(scrollOffsetOnOpen(700, 1000)).toBe(620);
    expect(scrollOffsetOnOpen(500, 1000)).toBeNull();
  });
});

describe("the rendered card", () => {
  const render = (dcf: ReverseDcf, name = "Apple Inc.") =>
    renderToStaticMarkup(createElement(ReverseDcfCard, { dcf, cik: "0000320193", companyName: name }));

  it("leads with the sentence and says what it does not claim", () => {
    const out = text(render(aapl()));
    expect(out).toContain("For Apple's $4.96T market value to make sense");
    expect(out).toContain("between 8.4% and 40.9% a year (×1.5 to ×5.5 over 5 years)");
    expect(out).toContain("it doesn't say whether the market is right");
  });

  it("puts the grid in a closed, linkable <details> with the axis captions", () => {
    const html = render(aapl());
    expect(html).toMatch(/<details[^>]*id="sensitivity"/);
    expect(html).not.toMatch(/<details[^>]*\sopen/);
    const out = text(html);
    expect(out).toContain("Discount rate ↓");
    expect(out).toContain("Growth forever after year 5 →");
    expect(out).toContain("needs no more than Apple's long-run pace (15.2%/yr)");
  });

  it("outlines exactly the default cell and underlines the cells at or below the pace", () => {
    const html = render(aapl());
    // The cell's own class pair; a bare `outline-2` also matches focus rings.
    expect(html.match(/font-bold outline-2/g)?.length).toBe(1);
    expect(html).toMatch(/<td[^>]*font-bold outline-2[^>]*>27\.6%<\/td>/);
    expect(html.match(/inset_0_-3px_0_var\(--color-signal-pass\)/g)?.length).toBe(2);
  });

  it("renders SU's shape: the reason, the track record, no price bar, no range, no grid (AC 13)", () => {
    const su = aapl({
      fiscal_year: 2025, insufficient_data: true, implied_growth: null, reason: "no capex for this fiscal year",
      range_low: null, range_high: null, resolved_cells: 0, implied_multiple: null,
      range_low_multiple: null, range_high_multiple: null, sensitivity: [],
    });
    const out = text(render(su, "Suncor Energy Inc."));
    expect(out).toContain("There is no answer for FY2025: no capex for this fiscal year.");
    expect(out).toContain("Last 5 years");
    expect(out).toContain("Long-run pace");
    expect(out).not.toContain("What the price needs");
    expect(out).not.toContain("How sure is this?");
    expect(out).not.toContain("Discount rate ↓");
    expect(out).toContain("See every input the figure was solved from.");
  });

  it("names a backdated card's own price date (BCE FY2023, AC 16)", () => {
    const bce = aapl({
      fiscal_year: 2023, recent_from_fiscal_year: 2018, recent_to_fiscal_year: 2023,
      operands: [{ name: "market_price", value: 54.51, unit: "CAD", observed_on: "2023-12-29" }],
    });
    const out = text(render(bce, "BCE Inc."));
    expect(out).toContain("FY2023 · price 54.51 CAD on 2023-12-29");
    expect(out).toContain("actual, FY2018 → FY2023");
  });

  it("never says 'today's price'", () => {
    expect(text(render(aapl())).toLowerCase()).not.toContain("today's price");
  });
});

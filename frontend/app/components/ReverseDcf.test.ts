import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import {
  OPERAND_LABEL_KEYS,
  ReverseDcfCard,
  bandGeometry,
  formatRate,
  hasNoFigure,
  inlineLabel,
  joinList,
  labelFor,
  priceBasis,
  showsCaveats,
  type ReverseDcf,
} from "./ReverseDcf";

describe("priceBasis (Ops 8)", () => {
  const op = (o: Record<string, unknown>) => ({ name: "market_price", value: 341.07, unit: "USD", observed_on: "2026-09-25", ...o });

  it("names the stored price and the day it was observed — AAPL FY2026's real operand", () => {
    expect(priceBasis({ operands: [op({})] })).toEqual({ price: "341.07", unit: "USD", date: "2026-09-25" });
  });

  it("keeps the operand's own currency: CP's price is converted into CAD to match its filings", () => {
    expect(priceBasis({ operands: [op({ value: 100.917278, unit: "CAD", observed_on: "2025-12-31" })] })).toEqual({
      price: "100.92",
      unit: "CAD",
      date: "2025-12-31",
    });
  });

  it("returns null rather than inventing a date when the operand or its date is missing", () => {
    expect(priceBasis({ operands: [] })).toBeNull();
    expect(priceBasis({ operands: undefined })).toBeNull();
    expect(priceBasis({ operands: [op({ observed_on: null })] })).toBeNull();
    expect(priceBasis({ operands: [op({ name: "market_cap" })] })).toBeNull();
    expect(priceBasis({ operands: [op({ value: null })] })).toBeNull();
    expect(priceBasis({ operands: [op({ value: undefined })] })).toBeNull();
    expect(priceBasis({ operands: [op({ observed_on: "" })] })).toBeNull();
  });

  it("keeps an actual zero price distinct from a missing price", () => {
    expect(priceBasis({ operands: [op({ value: 0 })] })).toEqual({ price: "0.00", unit: "USD", date: "2026-09-25" });
  });

  it("renders a backdated card's stored date verbatim (BCE's FY2023 shape), without timezone conversion", () => {
    const dcf: ReverseDcf = {
      fiscal_year: 2023, implied_growth: null, insufficient_data: true, reason: "missing_inputs",
      range_low: null, range_high: null, resolved_cells: 0, total_cells: 35,
      discount_rate: 0.1, terminal_growth: 0.025, horizon_years: 5,
      historical_revenue_cagr: null, historical_from_fiscal_year: null, historical_to_fiscal_year: null,
      attribution: "Stored attribution.", spec_version: "reverse_dcf_v1",
      operands: [op({ value: 25.01, unit: "CAD", observed_on: "2023-12-29" })],
    };
    const html = renderToStaticMarkup(createElement(ReverseDcfCard, { dcf }));
    expect(html.replace(/<[^>]*>/g, "")).toContain("FY2023 · price 25.01 CAD on 2023-12-29");
    expect(html).toContain("Stored attribution.");
    expect(html).not.toContain("today&#x27;s price");
  });
});

/** Story 6.6 shipped these as pure, trivially testable, untested functions —
 *  there was no frontend test runner at all. Each block below pins a rule the
 *  source states in prose, because this repo's most repeated failure is a
 *  documented rule that nothing enforces.
 */

describe("formatRate", () => {
  it("renders a fraction as a percentage", () => {
    // Rates cross the wire as FRACTIONS (0.372), never as percentages. A reader of
    // the API who assumed percent would render 0.372% for CP's 37.2%.
    expect(formatRate(0.372)).toBe("37.2%");
    expect(formatRate(0.0264287144)).toBe("2.6%");
  });

  it("keeps the sign — decline is a real answer, not a missing one", () => {
    // OTEX's band runs from -6.5%, and the reader comparing an implied rate
    // against an actual decline needs the minus sign.
    expect(formatRate(-0.065)).toBe("-6.5%");
  });

  it("renders an absent rate as an em dash, never as zero", () => {
    // AD-16: a missing input is insufficient_data, never a defaulted 0. Rendering
    // "0.0%" would assert the market implies no growth.
    expect(formatRate(null)).toBe("—");
    expect(formatRate(undefined)).toBe("—");
  });

  it("refuses non-finite values rather than printing NaN%", () => {
    expect(formatRate(Number.NaN)).toBe("—");
    expect(formatRate(Number.POSITIVE_INFINITY)).toBe("—");
  });

  it("honours a requested precision", () => {
    expect(formatRate(0.372, 0)).toBe("37%");
    expect(formatRate(0.3721, 2)).toBe("37.21%");
  });
});

describe("joinList", () => {
  it("uses a serial comma for three or more terms", () => {
    // THE COMMA IS LOAD-BEARING, NOT STYLISTIC. One operand is itself named "cash
    // and equivalents", so without it the tail reads "total debt and cash and
    // equivalents" — three items or two, unknowable.
    expect(joinList(["market capitalisation", "total debt", "cash and equivalents"])).toBe(
      "market capitalisation, total debt, and cash and equivalents",
    );
  });

  it("joins two terms with a bare and", () => {
    expect(joinList(["cash from operations", "capital expenditure"])).toBe(
      "cash from operations and capital expenditure",
    );
  });

  it("returns a single term unchanged", () => {
    expect(joinList(["free cash flow"])).toBe("free cash flow");
  });

  it("returns an empty string for no terms rather than undefined", () => {
    // Rendered straight into prose; `undefined` would print literally.
    expect(joinList([])).toBe("");
  });
});

describe("labelFor", () => {
  it("labels the four DERIVATION LEAVES the API emits recursively", () => {
    // The gap /code-review found on PR #64. `_append_reverse_dcf_fact_operand`
    // walks each derived fact's own operands, so CCJ emits near_term_debt /
    // long_term_debt and BCE emits all four. Neither filer was in the browser
    // spot-check the first version of this map was written against, so they
    // rendered as raw snake_case beside properly cased labels.
    expect(labelFor("near_term_debt")).toBe("Near-term debt");
    expect(labelFor("long_term_debt")).toBe("Long-term debt");
    expect(labelFor("cash")).toBe("Cash");
    expect(labelFor("cash_equivalents")).toBe("Cash equivalents");
  });

  it("uses the solver's own operand name, not a guessed one", () => {
    // The first version guessed `market_capitalisation`; the solver emits
    // `market_cap`, so the label silently fell through to the raw name.
    expect(labelFor("market_cap")).toBe("Market capitalisation");
    expect(labelFor("cash_from_operations")).toBe("Cash from operations");
    expect(labelFor("capex")).toBe("Capital expenditure");
  });

  it("degrades an unmapped name to spaced words rather than snake_case", () => {
    expect(labelFor("some_future_operand")).toBe("some future operand");
  });

  it("covers every operand the reverse-DCF API can emit", () => {
    // The map's own comment claims to be exhaustive. This is what makes that claim
    // enforceable: adding an operand backend-side without a label fails here
    // instead of rendering lowercase on the page.
    const emitted = [
      "free_cash_flow",
      "cash_from_operations",
      "capex",
      "market_cap",
      "market_price",
      "shares_outstanding",
      "total_debt",
      "cash_and_equivalents",
      "enterprise_value",
      "near_term_debt",
      "long_term_debt",
      "cash",
      "cash_equivalents",
    ];
    expect(new Set(OPERAND_LABEL_KEYS)).toEqual(new Set(emitted));
  });
});

describe("inlineLabel", () => {
  it("lowers the first character so a label reads as prose mid-sentence", () => {
    expect(inlineLabel("cash_from_operations")).toBe("cash from operations");
    expect(inlineLabel("market_cap")).toBe("market capitalisation");
  });

  it("does not lower anything but the first character", () => {
    expect(inlineLabel("near_term_debt")).toBe("near-term debt");
  });
});

describe("bandGeometry", () => {
  it("always keeps zero inside the domain", () => {
    // THE RULE THE PLOT EXISTS FOR. Whether the price implies contraction or
    // growth is the single most important read on the card, so a domain that
    // floated above zero would hide the sign change. CP's band is entirely
    // positive (16.4%..51.6%) and zero must still be on the track.
    const { pos } = bandGeometry(0.164, 0.516, 0.372, 0.078);
    expect(pos(0)).toBeGreaterThanOrEqual(0);
    expect(pos(0)).toBeLessThanOrEqual(100);
  });

  it("keeps zero on the track for an entirely NEGATIVE band too", () => {
    const { pos } = bandGeometry(-0.4, -0.1, -0.2, null);
    expect(pos(0)).toBeGreaterThanOrEqual(0);
    expect(pos(0)).toBeLessThanOrEqual(100);
  });

  it("places every mark within the track", () => {
    // OTEX: the band crosses zero AND the achieved rate exceeds the implied one.
    const low = -0.065;
    const high = 0.207;
    const implied = 0.097;
    const historical = 0.128;
    const { pos } = bandGeometry(low, high, implied, historical);
    for (const mark of [low, high, implied, historical, 0]) {
      expect(pos(mark)).toBeGreaterThanOrEqual(0);
      expect(pos(mark)).toBeLessThanOrEqual(100);
    }
  });

  it("includes the historical mark in the domain when it lies outside the band", () => {
    // OTEX's achieved 12.8% sits below its 20.7% high, but a filer whose achieved
    // growth exceeds the whole band must not have that mark fall off the track.
    const { pos } = bandGeometry(0.05, 0.1, 0.07, 0.9);
    expect(pos(0.9)).toBeLessThanOrEqual(100);
    expect(pos(0.9)).toBeGreaterThan(pos(0.1));
  });

  it("treats a null historical rate exactly like zero — because zero is always in the domain anyway", () => {
    // NOT a coincidence, and worth pinning: `marks` seeds 0 unconditionally, so a
    // filer reporting 0% achieved growth cannot be distinguished GEOMETRICALLY
    // from one reporting none. The difference is carried by whether the mark is
    // drawn, not by the domain. Anyone changing the zero rule will land here and
    // see that this equivalence was intended rather than accidental.
    const withNull = bandGeometry(0.164, 0.516, 0.372, null);
    const withZero = bandGeometry(0.164, 0.516, 0.372, 0);
    expect(withNull.bandLeft).toBeCloseTo(withZero.bandLeft, 10);
    expect(withNull.bandWidth).toBeCloseTo(withZero.bandWidth, 10);
  });

  it("does widen the domain for a historical rate outside the band", () => {
    // The other half of the above: the domain is not inert to `historical`, it is
    // only inert to the one value that was already guaranteed to be in it.
    const withNull = bandGeometry(0.164, 0.516, 0.372, null);
    const withOutlier = bandGeometry(0.164, 0.516, 0.372, 0.9);
    expect(withOutlier.bandWidth).toBeLessThan(withNull.bandWidth);
  });

  it("gives a degenerate band a visible width instead of none", () => {
    // A band whose ends coincide has zero span. Rendering nothing would read as
    // "no band" rather than "a very tight one".
    const { bandWidth } = bandGeometry(0.2, 0.2, 0.2, null);
    expect(bandWidth).toBeGreaterThanOrEqual(0.5);
    expect(Number.isFinite(bandWidth)).toBe(true);
  });

  it("produces finite positions when every mark coincides", () => {
    // The `|| 0.01` span fallback. Without it this divides by zero and every mark
    // becomes NaN, which React renders as `left: NaN%` — an invisible plot.
    const { pos, bandLeft, bandWidth } = bandGeometry(0, 0, 0, 0);
    expect(Number.isFinite(pos(0))).toBe(true);
    expect(Number.isFinite(bandLeft)).toBe(true);
    expect(Number.isFinite(bandWidth)).toBe(true);
  });

  it("orders the band left-to-right", () => {
    const { pos, bandLeft, bandWidth } = bandGeometry(0.164, 0.516, 0.372, 0.078);
    expect(pos(0.164)).toBeLessThan(pos(0.516));
    expect(bandLeft).toBeGreaterThanOrEqual(0);
    expect(bandLeft + bandWidth).toBeLessThanOrEqual(100);
  });
});


describe("showsCaveats", () => {
  const caveat = ["This company spends heavily on long-lived assets…"];

  it("hides caveats when the run produced no figure", () => {
    // SUNCOR, the case this rule exists for. Its card read "Insufficient data —
    // no free cash flow" and then asserted that a model "will therefore imply a
    // high growth rate for it", annotating a number that was not there.
    expect(showsCaveats({ insufficient_data: true, implied_growth: null, caveats: caveat })).toBe(false);
  });

  it("hides them when implied_growth is null even if the flag says otherwise", () => {
    // Both halves of the condition are load-bearing: a run can carry a null
    // growth without the flag set, and the card body already treats that as
    // "no figure". The two must agree, which is why both read one predicate.
    expect(showsCaveats({ insufficient_data: false, implied_growth: null, caveats: caveat })).toBe(false);
  });

  it("still shows them when there IS a figure to annotate", () => {
    // CP and Cameco — capital-intensive, resolving, and exactly who the caveat
    // was written for. Suppressing it here would lose the explanation of why
    // their implied growth reads high.
    expect(showsCaveats({ insufficient_data: false, implied_growth: 0.372, caveats: caveat })).toBe(true);
  });

  it("shows nothing when there are no caveats", () => {
    expect(showsCaveats({ insufficient_data: false, implied_growth: 0.372, caveats: [] })).toBe(false);
    expect(showsCaveats({ insufficient_data: false, implied_growth: 0.372 })).toBe(false);
  });

  it("agrees with hasNoFigure, which the card body uses", () => {
    // The gate and the body must not disagree about whether a figure exists —
    // the fault compactAmount carried, where a gate admitted a value its own
    // formatter then rendered below the gate's threshold.
    for (const dcf of [
      { insufficient_data: true, implied_growth: null },
      { insufficient_data: false, implied_growth: null },
      { insufficient_data: false, implied_growth: 0.372 },
    ]) {
      expect(showsCaveats({ ...dcf, caveats: caveat })).toBe(!hasNoFigure(dcf));
    }
  });
});

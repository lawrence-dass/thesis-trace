// The price card's words and geometry (Ops 9, mockup D), as pure functions.
//
// Presentation only (AD-8). Every rate and multiple here is read from the stored
// reverse_dcf_v2 run; the browser picks words and pixel positions, nothing else. In
// particular no multiple is computed here: (1+g)^5 is a write-path figure, and a
// card that re-derived it could disagree with the stored one by a rounding step.

import { compactAmount } from "./ui/format";

/** What the solve discounts, and which way that biases the answer (Ops 45, #250).
 *
 *  Enterprise value is the claim of lenders AND shareholders, so it pairs with cash
 *  flow before lenders are paid. Operating cash flow less capex is a proxy for that:
 *  under US GAAP interest paid sits inside operating cash flow, so the stream has
 *  already paid lenders and the required growth reads high. Phrased conditionally
 *  because an IFRS filer may report interest in financing (Cameco does).
 *
 *  ONE string for the card, its analyst section and the methodology page, so the
 *  three cannot drift. Presentation only: the solver is unchanged. */
export const CASH_FLOW_PROXY_NOTE =
  "Simplified estimate using operating cash flow less capital spending. If interest " +
  "payments have already reduced operating cash flow, the growth needed to support the " +
  "year-end price can look higher.";

/** The figures this module reads. A structural subset of `ReverseDcf`. */
export type CardFigures = {
  fiscal_year: number;
  implied_growth: number | null;
  insufficient_data: boolean;
  range_low: number | null;
  range_high: number | null;
  horizon_years: number;
  historical_revenue_cagr: number | null;
  historical_from_fiscal_year: number | null;
  historical_to_fiscal_year: number | null;
  implied_multiple?: number | null;
  range_low_multiple?: number | null;
  range_high_multiple?: number | null;
  historical_multiple?: number | null;
  recent_revenue_cagr?: number | null;
  recent_multiple?: number | null;
  recent_from_fiscal_year?: number | null;
  recent_to_fiscal_year?: number | null;
  operands?: { name: string; value: number; unit?: string | null }[];
};

/** A rate, as a percentage with one decimal and no sign: "27.6%". */
export function pct(rate: number, digits = 1): string {
  return `${(Math.abs(rate) * 100).toFixed(digits)}%`;
}

/** A multiple: "×3.4". One decimal, so ×1.31 and ×1.34 both read ×1.3, matching the
 *  precision a reader compares bars at — EXCEPT where one decimal would print ×1.0
 *  for a value that is not 1. BCE's range low is −0.9% a year, ×0.96, which printed
 *  "between −0.9% … (×1.0 …)": shrinking and no change side by side. Two decimals
 *  there keep the multiple on the same side of ×1 as its rate. */
export function formatMultiple(multiple: number): string {
  const one = multiple.toFixed(1);
  if (one === "1.0" && Math.abs(multiple - 1) >= 0.005) return `×${multiple.toFixed(2)}`;
  return `×${one}`;
}

/** The name as a reader says it: "Apple Inc." → "Apple", "The Coca-Cola Company" →
 *  "Coca-Cola". Only legal-form words are removed, and only at the ends, so a name
 *  whose words are all meaningful ("Canadian Pacific Kansas City") is left whole. */
export function shortName(name: string): string {
  let out = name.trim().replace(/^the\s+/i, "");
  const suffix =
    /[,\s]+(inc\.?|incorporated|corp\.?|corporation|company|co\.?|limited|ltd\.?|plc|n\.?v\.?|s\.?a\.?|ag)$/i;
  for (let i = 0; i < 3 && suffix.test(out); i++) out = out.replace(suffix, "");
  return out.trim() || name.trim();
}

/** "Apple's", but "Zoetis'" for a name ending in s, and a name that is ALREADY
 *  possessive is left alone: "The Campbell's Company" rendered live as "Campbell's'". */
export function possessive(name: string): string {
  if (/['’]s$/i.test(name)) return name;
  return /s$/i.test(name) ? `${name}'` : `${name}'s`;
}

export const CURRENCY_PREFIX: Record<string, string> = { USD: "$", CAD: "C$" };

/** The market value the price implies, in the filer's own reporting currency (AC 15):
 *  "$4.96T", "C$102.42B". An unknown currency keeps its code rather than a guessed sign. */
export function marketValueText(dcf: Pick<CardFigures, "operands">): string | null {
  const op = dcf.operands?.find((o) => o.name === "market_cap");
  if (!op || op.value == null || !Number.isFinite(op.value)) return null;
  const amount = compactAmount(op.value);
  const unit = op.unit ?? "";
  const prefix = CURRENCY_PREFIX[unit];
  if (prefix) return `${prefix}${amount}`;
  return unit ? `${amount} ${unit}` : amount;
}

/** One piece of the sentence. `figure` pieces are the numbers the bars repeat. */
export type Segment = { text: string; figure?: boolean };

function growsOrShrinks(rate: number, future: boolean): string {
  if (rate < 0) return future ? "shrink by about" : "shrunk by";
  return future ? "grow about" : "grown";
}

/** The card's headline sentence (AC 8, mockup A's wording verbatim):
 *  "For Apple's $4.96T market value to make sense, its revenue would need to grow
 *  about 27.6% a year for the next 5 years. Since FY2009 it has grown 15.2% a year
 *  on average."
 *  Null when there is no implied rate: the card then leads with the reason instead. */
export function priceSentence(dcf: CardFigures, companyName: string): Segment[] | null {
  if (dcf.insufficient_data || dcf.implied_growth === null) return null;
  const who = possessive(shortName(companyName));
  const value = marketValueText(dcf);
  const g = dcf.implied_growth;
  const out: Segment[] = [{ text: `For ${who} ` }];
  if (value) out.push({ text: value, figure: true }, { text: " market value" });
  else out.push({ text: "market value" });
  out.push(
    { text: ` to make sense, its revenue would need to ${growsOrShrinks(g, true)} ` },
    { text: `${pct(g)} a year`, figure: true },
    { text: ` for the next ${dcf.horizon_years} years.` },
  );
  const h = dcf.historical_revenue_cagr;
  if (h !== null && dcf.historical_from_fiscal_year) {
    out.push(
      { text: ` Since FY${dcf.historical_from_fiscal_year} it has ${growsOrShrinks(h, false)} ` },
      { text: `${pct(h)} a year`, figure: true },
      { text: " on average." },
    );
  }
  return out;
}

export function sentenceText(segments: Segment[]): string {
  return segments.map((s) => s.text).join("");
}

export type BarRow = {
  key: "recent" | "long-run" | "implied";
  label: string;
  sub: string;
  multiple: number;
  rate: number;
  /** "filed" rows are what the company did; the "assumed" row is what the price needs. */
  kind: "filed" | "assumed";
  whisker?: { low: number; high: number };
};

/** The three ×-bars (AC 9), in reading order: what it did recently, what it did on
 *  average, what the price needs. A row whose stored figure is absent is omitted
 *  rather than drawn at zero (AD-16). */
export function barRows(dcf: CardFigures): BarRow[] {
  const rows: BarRow[] = [];
  const years = dcf.horizon_years;
  const from = dcf.recent_from_fiscal_year;
  const to = dcf.recent_to_fiscal_year;
  if (dcf.recent_multiple != null && dcf.recent_revenue_cagr != null && from && to) {
    // AC 14: a short window is named for what it is, never called five years.
    const span = to - from;
    rows.push({
      key: "recent",
      label: `Last ${span} ${span === 1 ? "year" : "years"}`,
      sub: `actual, FY${from} → FY${to}`,
      multiple: dcf.recent_multiple,
      rate: dcf.recent_revenue_cagr,
      kind: "filed",
    });
  }
  if (dcf.historical_multiple != null && dcf.historical_revenue_cagr !== null && dcf.historical_from_fiscal_year) {
    rows.push({
      key: "long-run",
      label: "Long-run pace",
      sub: `average since FY${dcf.historical_from_fiscal_year}, per ${years} years`,
      multiple: dcf.historical_multiple,
      rate: dcf.historical_revenue_cagr,
      kind: "filed",
    });
  }
  if (!dcf.insufficient_data && dcf.implied_multiple != null && dcf.implied_growth !== null) {
    const hasRange = dcf.range_low_multiple != null && dcf.range_high_multiple != null;
    rows.push({
      key: "implied",
      label: "What the price needs",
      sub: `next ${years} years · not a forecast`,
      multiple: dcf.implied_multiple,
      rate: dcf.implied_growth,
      kind: "assumed",
      whisker: hasRange ? { low: dcf.range_low_multiple!, high: dcf.range_high_multiple! } : undefined,
    });
  }
  return rows;
}

const NICE_MAXIMA = [2, 3, 4, 6, 8, 10, 15, 20, 30, 40];

/** The right end of the shared ×-axis. Starts from mockup D's ×6 and widens only when
 *  a bar or whisker would clip: NVDA's last five years are ×12.95 and SHOP's range
 *  reaches ×13.77, while most filers fit ×6. Never below ×2, so ×1 ("no growth")
 *  always sits inside the axis rather than at its end. Per card, so one filer's
 *  outlier does not flatten every other card's bars. */
export function scaleMax(rows: BarRow[]): number {
  const largest = Math.max(1, ...rows.flatMap((r) => [r.multiple, r.whisker?.high ?? 0]));
  const fit = NICE_MAXIMA.find((m) => m >= largest);
  return fit ?? Math.ceil(largest / 10) * 10;
}

/** Percent of the track for a multiple, clamped to the track so a stored value can
 *  never draw outside it. */
export function trackPct(multiple: number, max: number): number {
  return Math.min(100, Math.max(0, (multiple / max) * 100));
}

/** The axis labels: ×0, ×1, a midpoint, and the end. Every label is short ON
 *  PURPOSE: mockup D's "×1 = no growth" sat 50px from "×0" on a 741px screen and
 *  rendered as "×01 = no growth". The meaning of ×1 is stated in the caption above
 *  the bars instead (`barsCaption`), where it has room at any width. */
export function axisTicks(max: number): { at: number; label: string }[] {
  const mid = max / 2;
  const ticks = [
    { at: 0, label: "×0" },
    { at: 1, label: "×1" },
    { at: max, label: `×${max}` },
  ];
  // The midpoint only when it is well clear of ×1.
  if (mid >= 2.5) ticks.splice(2, 0, { at: mid, label: `×${Number.isInteger(mid) ? mid : mid.toFixed(1)}` });
  return ticks;
}

/** The line above the bars, which also says what the ×1 tick means. */
export function barsCaption(hasPriceRow: boolean, years: number): string {
  return hasPriceRow
    ? `The same comparison as how much bigger revenue gets over ${years} years (×1 = no growth):`
    : `What the company has actually done, as how much bigger revenue got over ${years} years (×1 = no growth):`;
}

/** The bar group's accessible description (AC 9: every value, both units). */
export function barsAriaLabel(rows: BarRow[], years: number): string {
  const parts = rows.map((r) => {
    const base = `${r.label.toLowerCase()} ${r.multiple.toFixed(1)} times (${r.rate < 0 ? "minus " : ""}${pct(r.rate)} a year)`;
    return r.whisker
      ? `${base}, range ${r.whisker.low.toFixed(1)} to ${r.whisker.high.toFixed(1)} times`
      : base;
  });
  return `Revenue growth over ${years} years: ${parts.join(", ")}`;
}

/** A rate WITH its sign, for a range that may cross zero: "−1.0%", "40.9%". */
export function signedPct(rate: number): string {
  return `${rate < 0 ? "−" : ""}${pct(rate)}`;
}

/** The range line's figures (AC 10). Null when the grid did not resolve a band. */
export function rangeFigures(
  dcf: CardFigures,
): { low: string; high: string; lowMultiple: string | null; highMultiple: string | null } | null {
  if (dcf.range_low === null || dcf.range_high === null) return null;
  return {
    low: signedPct(dcf.range_low),
    high: signedPct(dcf.range_high),
    lowMultiple: dcf.range_low_multiple != null ? formatMultiple(dcf.range_low_multiple) : null,
    highMultiple: dcf.range_high_multiple != null ? formatMultiple(dcf.range_high_multiple) : null,
  };
}

/** What the closed accordion says it holds (AC 11), computed from the stored cells.
 *  It counts; it does not restate the range already shown above it. */
export function teaserText(
  cells: { implied_growth: number | null }[],
  longRun: number | null,
  companyName: string,
): string {
  if (cells.length === 0) return "See every input the figure was solved from.";
  const lead = `See the answer under all ${cells.length} assumption settings, and every input.`;
  if (longRun === null) return lead;
  const met = cells.filter((c) => c.implied_growth !== null && c.implied_growth <= longRun).length;
  const who = possessive(shortName(companyName));
  return `${lead} In ${met} of them the price needs no more growth than ${who} long-run average.`;
}

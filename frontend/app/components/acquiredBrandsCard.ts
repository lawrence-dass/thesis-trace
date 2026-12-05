// The Acquired Brands section's logic (Story 13.7b, mockup C). Pure functions over
// the API payload, so every claim the section makes is testable without rendering.
//
// Nothing here originates a figure: every amount is a stored, cited value, and every
// sentence clause is implied by the payload. The first mockup asserted "unchanged
// since it was acquired" without checking the values; `largestBrandClause` now
// computes it from every owned year.

import { compactAmount } from "./ui/format";
import { CURRENCY_PREFIX, possessive, shortName } from "./reverseDcfCard";

export type MemberCitation = {
  xbrl_concept: string;
  axis: string;
  member: string;
  dimensions: Record<string, string>;
};

export type MemberProvenance = {
  accession_number: string;
  canonical_concept: string;
  fiscal_year: number;
  period_end?: string | null;
  member?: MemberCitation | null;
};

export type MemberFigure = {
  value: number | null;
  unit?: string | null;
  reason?: string | null;
  provenance?: MemberProvenance | null;
};

export type BrandYear = {
  fiscal_year: number;
  period_end?: string | null;
  carrying?: MemberFigure | null;
  basis?: string | null;
  caveats?: string[];
  impairment?: MemberFigure | null;
};

export type BrandSeries = {
  key: string;
  label: string;
  kind: string;
  impairment_level?: string | null;
  years: BrandYear[];
};

export type AcquiredBrands = {
  status: "ok" | "insufficient_data";
  reason_code?: string | null;
  reason_note?: string | null;
  segment_kind?: string | null;
  latest_fiscal_year?: number | null;
  latest_period_end?: string | null;
  brands: BrandSeries[];
  filer_total?: BrandSeries | null;
  residual?: BrandSeries | null;
  disclosure?: BrandSeries | null;
};

export const PRE_ACQUISITION = "pre_acquisition_comparative";
export const FAIR_VALUE_AFTER_WRITE_DOWN = "nonrecurring_fair_value";

/** "$1.36B": the filer's currency, then `compactAmount` (half-up; never `toFixed` on the
 *  raw value, which printed Popeyes' 1,355M as "1.35B" in the mockup). */
export function moneyText(figure: MemberFigure): string | null {
  if (figure.value == null || !Number.isFinite(figure.value)) return null;
  const unit = figure.unit ?? "";
  const prefix = CURRENCY_PREFIX[unit];
  const amount = compactAmount(figure.value);
  return prefix ? `${prefix}${amount}` : `${amount} ${unit}`.trim();
}

const cited = (f?: MemberFigure | null): f is MemberFigure & { value: number } =>
  f != null && f.value != null && Number.isFinite(f.value);

const isPre = (y: BrandYear) => (y.caveats ?? []).includes(PRE_ACQUISITION);

/** The latest year with a shown carrying value, never a pre-acquisition comparative. */
export function latestCarrying(series: BrandSeries): BrandYear | null {
  const shown = series.years.filter((y) => cited(y.carrying) && !isPre(y));
  return shown.length ? shown[shown.length - 1] : null;
}

/** First year the filer owned the brand, ONLY when a pre-acquisition comparative is
 *  stored (that row is what dates the acquisition); otherwise unknown. */
export function acquiredYear(series: BrandSeries): number | null {
  const pre = series.years.findIndex(isPre);
  if (pre < 0) return null;
  // Ownership is recorded by the caveat, not by whether its amount can be cited.
  const owned = series.years.slice(pre + 1).find((y) => !isPre(y));
  return owned ? owned.fiscal_year : null;
}

export type WriteDownStatus = { tone: "down" | "none" | "not_per_brand"; icon: string; text: string };

/** Only this stored reason establishes that no charge was disclosed. Missing or
 * withheld evidence must never become an affirmative absence (AD-16). */
export function impairmentUnavailable(year: BrandYear | undefined): string | null {
  if (cited(year?.impairment) || year?.impairment?.reason === "no_impairment_disclosed_for_brand") return null;
  return year?.impairment?.reason ?? "impairment_not_recorded";
}

/** The reader sees words, never a stored reason code (the code stays in the table cell's title). */
const UNAVAILABLE_WORDS: Record<string, string> = {
  impairment_not_recorded: "no figure on record for that year",
  provenance_unresolvable: "its filing could not be cited",
  ambiguous_member_facts: "the filing gives conflicting figures for it",
};
export function unavailableWords(code: string | null): string {
  return (code ? UNAVAILABLE_WORDS[code] : undefined) ?? "not available";
}

/** AD-16's floor: an icon AND words, never colour alone. */
export function writeDownStatus(series: BrandSeries): WriteDownStatus {
  if (series.impairment_level !== "brand") {
    return series.impairment_level === "filer_only"
      ? { tone: "not_per_brand", icon: "◌", text: "Write-downs not reported per brand" }
      : { tone: "not_per_brand", icon: "◌", text: "No write-down figure for this brand" };
  }
  const downs = series.years.filter((y) => cited(y.impairment));
  const unavailable = series.years.filter((y) => impairmentUnavailable(y));
  const missing = unavailable.map((y) => `Write-down not shown in FY${y.fiscal_year} (${unavailableWords(impairmentUnavailable(y))})`).join("; ");
  if (!downs.length && unavailable.length) return { tone: "not_per_brand", icon: "◌", text: missing };
  if (!downs.length) return { tone: "none", icon: "●", text: "No write-down filed" };
  const list = downs.map((y) => `${moneyText(y.impairment!)} in FY${y.fiscal_year}`).join(", ");
  return { tone: "down", icon: "▼", text: `Written down ${list}${missing ? `; ${missing}` : ""}` };
}

/** Retain each amount's source through the prose layer, so its rendered instance
 * links to that figure's filing rather than losing provenance inside a string. */
export function writeDownParts(series: BrandSeries): SentencePart[] {
  const status = writeDownStatus(series);
  if (status.tone !== "down") return [txt(status.text)];
  const downs = series.years.filter((y) => cited(y.impairment));
  const parts = [txt("Written down ")];
  downs.forEach((y, i) => {
    if (i) parts.push(txt(", "));
    parts.push(fig(y.impairment!), txt(` in FY${y.fiscal_year}`));
  });
  const missing = series.years.filter((y) => impairmentUnavailable(y));
  missing.forEach((y) => parts.push(txt(`; Write-down not shown in FY${y.fiscal_year} (${unavailableWords(impairmentUnavailable(y))})`)));
  return parts;
}

export function isAggregateOnly(payload: AcquiredBrands): boolean {
  return payload.brands.length > 0 && payload.brands.every((b) => b.kind === "aggregate");
}

export type SentencePart = { text: string; figure?: MemberFigure };

const fig = (figure: MemberFigure): SentencePart => ({ text: moneyText(figure)!, figure });
const txt = (text: string): SentencePart => ({ text });

function joinList(items: SentencePart[][]): SentencePart[] {
  const out: SentencePart[] = [];
  items.forEach((item, i) => {
    if (i > 0) out.push(txt(i === items.length - 1 ? " and " : ", "));
    out.push(...item);
  });
  return out;
}

function yearValue(series: BrandSeries, year: number): (MemberFigure & { value: number }) | null {
  const y = series.years.find((x) => x.fiscal_year === year && !isPre(x));
  return y && cited(y.carrying) ? y.carrying : null;
}

function largestBrandClause(series: BrandSeries, year: number): SentencePart[] {
  const latest = yearValue(series, year)!;
  const acquired = acquiredYear(series);
  const parts: SentencePart[] = [
    txt(`${series.label}, its largest brand, ${series.years.find((y) => y.fiscal_year === year)?.basis === FAIR_VALUE_AFTER_WRITE_DOWN
      ? "has a filed fair value after a write-down of " : "is carried at "}`), fig(latest),
  ];
  if (acquired != null) {
    // Claimed only when EVERY owned year's stored value equals the latest one.
    const owned = series.years.filter((y) => y.fiscal_year >= acquired && y.fiscal_year <= year);
    const flat = owned.length > 1 && owned.every((y) => cited(y.carrying) && y.carrying.value === latest.value);
    parts.push(txt(flat ? `, unchanged since it was acquired in FY${acquired}` : `, acquired in FY${acquired}`));
  }
  const thisYear = series.years.find((y) => y.fiscal_year === year);
  if (series.impairment_level === "brand" && !cited(thisYear?.impairment) && !impairmentUnavailable(thisYear)) {
    parts.push(txt(", with no write-down filed"));
  }
  parts.push(txt("."));
  return parts;
}

/** The answer, first (mockup C). `displayName` is the API's `display_name`; it is
 *  shortened and never given a second possessive ("The Campbell's Company's"). */
export function acquiredBrandsSentence(payload: AcquiredBrands, displayName: string): SentencePart[] {
  const name = shortName(displayName);
  const year = payload.latest_fiscal_year;
  if (payload.status !== "ok" || year == null || !payload.brands.length) return [];

  if (isAggregateOnly(payload)) {
    const series = payload.brands[0];
    const shown = series.years.filter((y) => cited(y.carrying) && !isPre(y));
    if (!shown.length) return [txt(`No cited combined brand value is shown for ${name} in FY${year}.`)];
    const first = shown[0], last = shown[shown.length - 1];
    const parts: SentencePart[] = [
      txt(`${name} files one combined figure for its brands: `), fig(last.carrying!),
      txt(` in FY${last.fiscal_year}`),
    ];
    if (first !== last) parts.push(txt(", against "), fig(first.carrying!), txt(` in FY${first.fiscal_year}`));
    parts.push(txt(". It does not break this out by brand"));
    parts.push(txt(series.impairment_level === "filer_only"
      ? ", and it reports write-downs only for the company as a whole." : "."));
    return parts;
  }

  const withValue = payload.brands.filter((b) => yearValue(b, year));
  const levels = new Set(payload.brands.map((b) => b.impairment_level));

  if (levels.size === 1 && levels.has("filer_only")) {
    return [
      ...(withValue.length ? [
        txt(`${name} carries `),
        ...joinList(withValue.map((b) => [txt(`${b.label} at `), fig(yearValue(b, year)!)])),
        txt(` (FY${year}).`),
      ] : [txt(`No cited brand carrying value is shown for ${name} in FY${year}.`)]),
      txt(" It reports write-downs only for the company as a whole, so this page cannot say whether any one brand was written down."),
    ];
  }

  const parts: SentencePart[] = [];
  if (levels.size === 1 && levels.has("brand")) {
    const unavailable = payload.brands.filter((b) => impairmentUnavailable(b.years.find((y) => y.fiscal_year === year)));
    const impairmentIn = (b: BrandSeries) => b.years.find((y) => y.fiscal_year === year)?.impairment;
    const downs = payload.brands
      .filter((b) => cited(impairmentIn(b)))
      .sort((a, b) => impairmentIn(b)!.value! - impairmentIn(a)!.value!);
    if (downs.length) {
      parts.push(txt(`In FY${year} ${name} wrote down ${downs.length === 1 ? "one brand" : `${downs.length} brands`}: `));
      parts.push(...joinList(downs.map((b) => {
        const imp = b.years.find((y) => y.fiscal_year === year)!.impairment!;
        return [txt(`${b.label} (`), fig(imp), txt(")")];
      })));
      parts.push(txt(". "));
    } else if (!unavailable.length) {
      parts.push(txt(`${name} filed no brand write-down in FY${year}. `));
    }
    if (unavailable.length) {
      parts.push(txt(`Write-down not shown in FY${year} for ${unavailable.map((b) =>
        `${b.label} (${unavailableWords(impairmentUnavailable(b.years.find((y) => y.fiscal_year === year)))})`).join(", ")}. `));
    }
  }
  if (withValue.length) {
    const top = [...withValue].sort((a, b) => yearValue(b, year)!.value - yearValue(a, year)!.value)[0];
    parts.push(...largestBrandClause(top, year));
  }
  return parts.length ? parts : [txt(`No cited brand carrying value is shown for ${name} in FY${year}.`)];
}

export const sentenceText = (parts: SentencePart[]) => parts.map((p) => p.text).join("").trim();

/** Where the filer's segments stand relative to its brands (13.5c's stored kind). */
export function segmentNote(kind: string | null | undefined, displayName: string): string | null {
  const name = shortName(displayName);
  if (kind === "brand") return `${name} reports each of these brands as its own business segment.`;
  if (kind === "product_category") return `${possessive(name)} segments are product categories, not brands.`;
  if (kind === "geography") return `${possessive(name)} segments are geographies, not brands.`;
  return null;
}

export type BarRow = {
  series: BrandSeries;
  year: BrandYear | null;
  value: number | null;
  lost: number;
  widthPct: number;
  lostPct: number;
  stale: boolean;
};

/** One bar per brand at its latest shown carrying value, on ONE scale for this filer
 *  only (AC 2), with the write-down filed in that year as a stub beyond it. Largest
 *  first; a brand with no carrying value last. */
export function barRows(payload: AcquiredBrands): BarRow[] {
  const latestYear = payload.latest_fiscal_year ?? null;
  const rows = payload.brands.map((series) => {
    const year = latestCarrying(series);
    const value = year ? year.carrying!.value! : null;
    const lost = year && cited(year.impairment) ? year.impairment.value : 0;
    return { series, year, value, lost, stale: year != null && latestYear != null && year.fiscal_year < latestYear };
  });
  const max = Math.max(0, ...rows.map((r) => (r.value ?? 0) + r.lost));
  return rows
    .map((r) => ({
      ...r,
      widthPct: max > 0 && r.value != null ? (r.value / max) * 100 : 0,
      lostPct: max > 0 ? (r.lost / max) * 100 : 0,
    }))
    .sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
}

/** The bar's text equivalent: the stub must not be colour-and-length only (AC 5). */
export function barAriaLabel(row: BarRow): string {
  if (!row.year) return `${row.series.label}: carrying value not filed separately`;
  const amount = moneyText(row.year.carrying!);
  const lost = row.lost ? `, after a ${moneyText(row.year.impairment!)} write-down that year` : "";
  const basis = row.year.basis === FAIR_VALUE_AFTER_WRITE_DOWN ? ", fair value after a write-down" : "";
  return `${row.series.label}: ${amount} in FY${row.year.fiscal_year}${basis}${lost}`;
}

/** The filer's own 10%-or-less statement: latest and first stored year. */
export function disclosureFigures(series: BrandSeries | null | undefined) {
  const shown = (series?.years ?? []).filter((y) => cited(y.carrying));
  if (!shown.length) return null;
  return { first: shown[0], latest: shown[shown.length - 1] };
}

import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { AcquiredBrandsSection } from "./AcquiredBrands";
import {
  type AcquiredBrands,
  type BrandSeries,
  acquiredBrandsSentence,
  barAriaLabel,
  barRows,
  disclosureFigures,
  moneyText,
  segmentNote,
  sentenceText,
  writeDownStatus,
} from "./acquiredBrandsCard";

// Real dev figures (concepts_v21, 2026-12-04), in USD millions for readability.
const M = 1_000_000;
const ACCN = "0000016732-25-000112";
const cite = (value: number) => ({
  value: value * M, unit: "USD",
  provenance: {
    accession_number: ACCN, canonical_concept: "brand_intangible_carrying_value", fiscal_year: 2025,
    period_end: "2025-08-03",
    member: { xbrl_concept: "us-gaap:IndefiniteLivedTrademarks", axis: "x", member: "cpb:TrademarksRaosMember", dimensions: {} },
  },
});

function series(
  label: string,
  carrying: Record<number, number | "pre">,
  opts: { kind?: string; level?: string | null; imp?: Record<number, number>; basis?: Record<number, string> } = {},
): BrandSeries {
  const years = [...new Set([...Object.keys(carrying), ...Object.keys(opts.imp ?? {})].map(Number))].sort();
  return {
    key: label.toLowerCase(),
    label,
    kind: opts.kind ?? "named_brand",
    impairment_level: opts.level === undefined ? "brand" : opts.level,
    years: years.map((fy) => {
      const c = carrying[fy];
      return {
        fiscal_year: fy,
        carrying: c === undefined ? null : cite(c === "pre" ? 0 : c),
        caveats: c === "pre" ? ["pre_acquisition_comparative"] : [],
        basis: opts.basis?.[fy] ?? (c === undefined ? null : "carrying_value"),
        impairment: opts.imp?.[fy] !== undefined
          ? cite(opts.imp[fy])
          : { value: null, reason: "no_impairment_disclosed_for_brand" },
      };
    }),
  };
}

const RAOS = series("Rao's", { 2023: "pre", 2024: 1470, 2025: 1470 });
const SNYDERS = series("Snyder's of Hanover", { 2024: 620, 2025: 470 }, { imp: { 2025: 150 } });
const ALLIED = series("Allied Brands", { 2024: 43 }, { imp: { 2024: 53, 2025: 15 }, basis: { 2024: "nonrecurring_fair_value" } });
const LATE_JULY = series("Late July", {}, { imp: { 2025: 11 } });
const PACE = series("Pace", { 2024: 292, 2025: 292 });

const CPB: AcquiredBrands = {
  status: "ok", segment_kind: "product_category", latest_fiscal_year: 2025,
  brands: [ALLIED, LATE_JULY, PACE, RAOS, SNYDERS],
  disclosure: series("Trade names within 10% of impairment", { 2022: 434, 2023: 434, 2024: 1293, 2025: 2587 }, { kind: "disclosure", level: null }),
};
const filerOnly = (s: BrandSeries) => ({ ...s, impairment_level: "filer_only", years: s.years.map((y) => ({ ...y, impairment: { value: null, reason: "impairment_reported_only_at_filer_level" } })) });
const QSR: AcquiredBrands = {
  status: "ok", segment_kind: "brand", latest_fiscal_year: 2025,
  brands: [
    filerOnly(series("Burger King", { 2024: 2068, 2025: 2147 })),
    filerOnly(series("Firehouse Subs", { 2020: "pre", 2021: 768, 2025: 816 })),
    filerOnly(series("Popeyes Louisiana Kitchen", { 2024: 1355, 2025: 1355 })),
    filerOnly(series("Tim Hortons", { 2024: 5972, 2025: 6224 })),
  ],
};
const ZTS: AcquiredBrands = {
  status: "ok", segment_kind: "geography", latest_fiscal_year: 2025,
  brands: [filerOnly(series("Brands", { 2018: 104, 2024: 66, 2025: 67 }, { kind: "aggregate" }))],
};

describe("acquiredBrandsSentence", () => {
  it("CPB: names the year's write-downs largest first, then the largest brand", () => {
    expect(sentenceText(acquiredBrandsSentence(CPB, "The Campbell's Company"))).toBe(
      "In FY2025 Campbell's wrote down 3 brands: Snyder's of Hanover ($150.0M), Allied Brands ($15.0M) and Late July ($11.0M). " +
        "Rao's, its largest brand, is carried at $1.47B, unchanged since it was acquired in FY2024, with no write-down filed.",
    );
  });

  it("QSR: lists the brands and says why no brand-level write-down can be shown", () => {
    expect(sentenceText(acquiredBrandsSentence(QSR, "Restaurant Brands International Inc."))).toBe(
      "Restaurant Brands International carries Burger King at $2.15B, Firehouse Subs at $816.0M, " +
        "Popeyes Louisiana Kitchen at $1.36B and Tim Hortons at $6.22B (FY2025). It reports write-downs only " +
        "for the company as a whole, so this page cannot say whether any one brand was written down.",
    );
  });

  it("ZTS: one combined figure, latest against first", () => {
    expect(sentenceText(acquiredBrandsSentence(ZTS, "Zoetis Inc."))).toBe(
      "Zoetis files one combined figure for its brands: $67.0M in FY2025, against $104.0M in FY2018. " +
        "It does not break this out by brand, and it reports write-downs only for the company as a whole.",
    );
  });

  it("never claims 'unchanged' when the largest brand's value moved after acquisition", () => {
    const moved = series("Rao's", { 2023: "pre", 2024: 1400, 2025: 1470 });
    const text = sentenceText(acquiredBrandsSentence({ ...CPB, brands: [moved] }, "The Campbell's Company"));
    expect(text).toContain("Rao's, its largest brand, is carried at $1.47B, acquired in FY2024, with no write-down filed.");
    expect(text).not.toContain("unchanged");
  });

  it("dates acquisition from ownership even when that year's amount is withheld", () => {
    const raos = series("Rao's", { 2023: "pre", 2024: 1470, 2025: 1470 });
    raos.years[1].carrying = { value: null, reason: "provenance_unresolvable" };
    const summary = sentenceText(acquiredBrandsSentence({ ...CPB, brands: [raos] }, "The Campbell's Company"));
    expect(summary).toContain("acquired in FY2024");
    expect(summary).not.toContain("acquired in FY2025");
    expect(summary).not.toContain("unchanged");
  });

  it("says when no brand was written down in the latest year", () => {
    expect(sentenceText(acquiredBrandsSentence({ ...CPB, brands: [PACE, RAOS] }, "The Campbell's Company"))).toBe(
      "Campbell's filed no brand write-down in FY2025. Rao's, its largest brand, is carried at $1.47B, " +
        "unchanged since it was acquired in FY2024, with no write-down filed.",
    );
  });

  it("does not say 'with no write-down filed' for a largest brand written down that year", () => {
    const text = sentenceText(acquiredBrandsSentence({ ...CPB, brands: [SNYDERS] }, "The Campbell's Company"));
    expect(text).toBe("In FY2025 Campbell's wrote down one brand: Snyder's of Hanover ($150.0M). Snyder's of Hanover, its largest brand, is carried at $470.0M.");
  });

  it("never doubles a possessive", () => {
    const text = sentenceText(acquiredBrandsSentence(CPB, "The Campbell's Company"));
    expect(text).not.toMatch(/'s's|'s'/);
    expect(segmentNote("product_category", "The Campbell's Company")).toBe(
      "Campbell's segments are product categories, not brands.",
    );
  });

  it("is empty for an absent section", () => {
    expect(acquiredBrandsSentence({ status: "insufficient_data", brands: [] }, "Open Text Corporation")).toEqual([]);
  });

  it("keeps an honest answer when every carrying value is withheld", () => {
    const withhold = (payload: AcquiredBrands): AcquiredBrands => ({ ...payload, brands: payload.brands.map((s) => ({
      ...s, years: s.years.map((y) => ({ ...y, carrying: { value: null, reason: "provenance_unresolvable" } })),
    })) });
    expect(sentenceText(acquiredBrandsSentence(withhold(QSR), "Restaurant Brands International Inc."))).toContain(
      "No cited brand carrying value is shown for Restaurant Brands International in FY2025.",
    );
    expect(sentenceText(acquiredBrandsSentence(withhold(ZTS), "Zoetis Inc."))).toBe(
      "No cited combined brand value is shown for Zoetis in FY2025.",
    );
  });

  it("marks only amounts as figures", () => {
    const figures = acquiredBrandsSentence(ZTS, "Zoetis Inc.").filter((p) => p.figure).map((p) => p.text);
    expect(figures).toEqual(["$67.0M", "$104.0M"]);
  });

  it("never turns an unresolved or missing impairment into a filed absence", () => {
    const broken = series("Snyder's of Hanover", { 2025: 470 });
    broken.years[0].impairment = { value: null, reason: "provenance_unresolvable" };
    const payload = { ...CPB, brands: [broken] };
    const summary = sentenceText(acquiredBrandsSentence(payload, "The Campbell's Company"));
    expect(summary).not.toContain("no brand write-down");
    expect(summary).not.toContain("with no write-down filed");
    expect(writeDownStatus(broken).text).toBe("Write-down not shown in FY2025 (its filing could not be cited)");
    expect(text(render(payload))).toContain("Write-down not shown");
    expect(text(render(payload))).toContain("its filing could not be cited");
    expect(text(render(payload))).not.toContain("provenance_unresolvable"); // a code is never prose

    broken.years[0].impairment = null;
    expect(writeDownStatus(broken).text).not.toBe("No write-down filed");
    expect(writeDownStatus(broken).text).toBe("Write-down not shown in FY2025 (no figure on record for that year)");
    expect(sentenceText(acquiredBrandsSentence(payload, "The Campbell's Company"))).not.toContain("no brand write-down");
  });

  it("does not claim no write-down when another brand's latest evidence is unavailable", () => {
    const broken = series("Pace", { 2025: 292 });
    broken.years[0].impairment = { value: null, reason: "ambiguous_member_facts" };
    const summary = sentenceText(acquiredBrandsSentence({ ...CPB, brands: [RAOS, broken] }, "The Campbell's Company"));
    expect(summary).not.toContain("filed no brand write-down");
    expect(summary).toContain("Write-down not shown in FY2025 for Pace (the filing gives conflicting figures for it).");
    expect(summary).not.toContain("ambiguous_member_facts");
  });
});

describe("writeDownStatus", () => {
  it("encodes each state with an icon and words", () => {
    expect(writeDownStatus(SNYDERS)).toEqual({ tone: "down", icon: "▼", text: "Written down $150.0M in FY2025" });
    expect(writeDownStatus(ALLIED).text).toBe("Written down $53.0M in FY2024, $15.0M in FY2025");
    expect(writeDownStatus(RAOS)).toEqual({ tone: "none", icon: "●", text: "No write-down filed" });
    expect(writeDownStatus(QSR.brands[0])).toEqual({ tone: "not_per_brand", icon: "◌", text: "Write-downs not reported per brand" });
  });
});

describe("barRows", () => {
  it("sorts by latest value, keeps the stub to its own year, and puts a brand with no value last", () => {
    const rows = barRows(CPB);
    expect(rows.map((r) => [r.series.label, r.value && r.value / M, r.lost / M, r.stale])).toEqual([
      ["Rao's", 1470, 0, false],
      ["Snyder's of Hanover", 470, 150, false],
      ["Pace", 292, 0, false],
      ["Allied Brands", 43, 53, true],
      ["Late July", null, 0, false],
    ]);
    expect(rows[0].widthPct).toBe(100);
  });

  it("never uses a pre-acquisition comparative as a brand's value", () => {
    const firehouse = barRows(QSR).find((r) => r.series.label === "Firehouse Subs")!;
    expect(firehouse.year!.fiscal_year).toBe(2025);
  });

  it("keeps carrying values and write-down stubs on the same literal scale", () => {
    const only = { ...CPB, brands: [series("Snyder's of Hanover", { 2025: 470 }, { imp: { 2025: 150 } })] };
    const [row] = barRows(only);
    expect(barRows(only)).toHaveLength(1);
    expect(row.widthPct).toBeCloseTo(75.80645161290323, 10);
    expect(row.lostPct).toBeCloseTo(24.193548387096776, 10);
    const html = render(only);
    expect(html).toContain("left:75.80645161290323%;width:24.193548387096776%");
  });

  it("gives the stub a text equivalent", () => {
    const [, snyders] = barRows(CPB);
    expect(barAriaLabel(snyders)).toBe("Snyder's of Hanover: $470.0M in FY2025, after a $150.0M write-down that year");
    expect(barAriaLabel(barRows(CPB)[4])).toBe("Late July: carrying value not filed separately");
  });
});

describe("formatting", () => {
  it("rounds half-up on the rendered unit (PR #74's toFixed trap)", () => {
    expect(moneyText({ value: 1_355_000_000, unit: "USD" })).toBe("$1.36B");
    expect(moneyText({ value: 1_000_000, unit: "EUR" })).toBe("1.0M EUR");
  });

  it("reads the disclosure's first and latest stored years", () => {
    const d = disclosureFigures(CPB.disclosure)!;
    expect([d.first.fiscal_year, d.latest.fiscal_year, moneyText(d.latest.carrying!)]).toEqual([2022, 2025, "$2.59B"]);
  });

  it("segment notes come from the stored kind only", () => {
    expect(segmentNote("brand", "Restaurant Brands International Inc.")).toBe(
      "Restaurant Brands International reports each of these brands as its own business segment.",
    );
    expect(segmentNote("geography", "Zoetis Inc.")).toBe("Zoetis' segments are geographies, not brands.");
    expect(segmentNote(null, "Zoetis Inc.")).toBeNull();
  });
});

const render = (data: AcquiredBrands | null, name = "The Campbell's Company") =>
  renderToStaticMarkup(createElement(AcquiredBrandsSection, { data, cik: "0000016732", displayName: name }));
const text = (html: string) => html.replace(/<[^>]+>/g, "").replace(/&#x27;|&apos;/g, "'").replace(/&amp;/g, "&");

describe("AcquiredBrandsSection", () => {
  it("brand-level filer: sentence, icon-and-words statuses, honest odd rows, the filer's own statement", () => {
    const html = render(CPB);
    const plain = text(html);
    expect(plain).toContain("In FY2025 Campbell's wrote down 3 brands");
    // AD-16: each status carries words, not only a colour.
    expect(plain).toContain("▼Written down $150.0M in FY2025");
    expect(plain).toContain("●No write-down filed");
    expect(plain).toContain("not yet owned"); // Rao's FY2023, never $0
    expect(plain).not.toContain("$0.0");
    expect(html).toContain('title="Fair value after a write-down">*'); // Allied FY2024
    expect(html).toContain('aria-label="Late July: carrying value not filed separately"');
    expect(plain).toContain("The 10% line is Campbell's, not ThesisTrace's. The filing does not say which brands these are.");
    expect(plain).toContain("Brands are shown side by side, never added up into a score.");
    // Every shown amount links to its filing and names the member it cites.
    expect(html).toContain("https://www.sec.gov/Archives/edgar/data/16732/000001673225000112/");
    expect(html).toContain("member cpb:TrademarksRaosMember");
  });

  it("keeps the 10% statement out of every brand row", () => {
    const html = render(CPB);
    const callout = html.indexOf("<aside");
    expect(callout).toBeGreaterThan(-1);
    expect(html.slice(0, callout)).not.toContain("$2.59B");
  });

  it("keeps the filer total and residual in the table and out of the bars", () => {
    const payload = {
      ...CPB,
      filer_total: series("All trademarks (filer's total)", { 2025: 4000 }, { kind: "aggregate" }),
      residual: series("Other trade names", { 2025: 40 }, { kind: "residual" }),
    };
    const html = render(payload);
    const [bars, table] = html.split("<details");
    expect(html.match(/<tr\b/g)).toHaveLength(8); // header + five brands + two extras
    expect(table).toContain("All trademarks (filer&#x27;s total)");
    expect(table).toContain("Other trade names");
    expect(bars).not.toContain("$4.00B");
    expect(bars).not.toContain("$40.0M");
    expect(barRows(payload)).toHaveLength(5);
  });

  it("links every displayed amount, including the summary, statuses and disclosure", () => {
    const html = render(CPB);
    // Remove links and accessibility metadata: any remaining dollar amount is an
    // uncited visible amount. Require actual links first, so an empty render fails.
    const links = html.match(/<a\b[^>]*>[\s\S]*?<\/a>/g) ?? [];
    expect(links.length).toBeGreaterThan(10);
    expect(text(html.replace(/<a\b[^>]*>[\s\S]*?<\/a>/g, ""))).not.toMatch(/\$\d/);
    const aside = html.slice(html.indexOf("<aside"));
    expect(aside).toMatch(/<a\b[^>]*>\$2\.59B<\/a>/);
    expect(aside).toMatch(/<a\b[^>]*>\$434\.0M<\/a>/);
  });

  it("preserves the disclosure's separate sources through formatting", () => {
    const disclosure = structuredClone(CPB.disclosure!);
    disclosure.years[0].carrying!.provenance!.accession_number = "0000016732-22-000099";
    disclosure.years[0].carrying!.provenance!.member!.member = "cpb:OriginalDisclosureMember";
    const aside = render({ ...CPB, disclosure }).split("<aside")[1];
    expect(aside).toContain("/000001673222000099/");
    expect(aside).toMatch(/<a\b[^>]*OriginalDisclosureMember[^>]*>\$434\.0M<\/a>/);
    expect(aside).toMatch(/<a\b[^>]*000001673225000112[^>]*>\$2\.59B<\/a>/);
  });

  it("withholds a value with no citation instead of printing it", () => {
    const uncited = series("Pace", { 2025: 292 });
    uncited.years[0].carrying = { value: null, reason: "provenance_unresolvable" };
    const plain = text(render({ ...CPB, brands: [RAOS, uncited] }));
    expect(plain).toContain("not shown");
    expect(plain).not.toContain("$292.0M");
  });

  it("labels fair value and missing separate carrying value in the visible bars", () => {
    const html = render(CPB).split("<details")[0];
    const plain = text(html);
    expect(plain).toContain("fair value after a write-down");
    expect(plain).toContain("carrying value not filed separately");
    expect(barAriaLabel(barRows(CPB)[3])).toContain("fair value after a write-down");
    const fair = series("Allied Brands", { 2025: 43 }, { basis: { 2025: "nonrecurring_fair_value" } });
    const summary = sentenceText(acquiredBrandsSentence({ ...CPB, brands: [fair] }, "The Campbell's Company"));
    expect(summary).toContain("fair value after a write-down");
    expect(summary).not.toContain("is carried at");
  });

  it("filer-only impairment: says write-downs are not reported per brand", () => {
    const plain = text(render(QSR, "Restaurant Brands International Inc."));
    expect(plain).toContain("◌Write-downs not reported per brand");
    expect(plain).toContain("Restaurant Brands International reports each of these brands as its own business segment.");
    expect(plain).not.toContain("No write-down filed");
  });

  it("aggregate-only filer: no side-by-side claim for a single combined row", () => {
    const plain = text(render(ZTS, "Zoetis Inc."));
    expect(plain).toContain("Zoetis files one combined figure for its brands");
    expect(plain).not.toContain("side by side");
  });

  it.each([
    ["no_brand_intangibles", "Open Text's filings carry no brand or trade-name intangibles."],
    ["not_reviewed", "Nobody has reviewed this company's filings for brand-level figures yet. This does not mean it holds no brands."],
    ["out_of_scope_ifrs", "BCE files under IFRS (Form 40-F)."],
  ])("absence (%s) renders the declared reason, never a blank section", (code, note) => {
    const plain = text(render({ status: "insufficient_data", reason_code: code, reason_note: note, brands: [] }, "Open Text Corporation"));
    expect(plain).toContain("Not available for Open Text");
    expect(plain).toContain(note);
    expect(plain).toContain("Status: insufficient data.");
  });

  it("renders nothing for an older API that sends no block", () => {
    expect(render(null)).toBe("");
  });
});

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import {
  CONCEPT_LABEL,
  DERIVATION_LABEL,
  citationCard,
  edgarDocumentUrl,
  edgarFilingUrl,
  indexCitations,
  isDerivedCitation,
  type CitationMap,
} from "./citations";

// Read from the backend's CURRENT spec, not a list typed here: a hand-written
// list would only compare this map with another declaration, and the same omission
// made in both would pass (project-context, 2026-10-07). Vitest runs from
// frontend/, so the backend sits one level up.
const BACKEND = resolve(process.cwd(), "../backend");
const SPECS = resolve(BACKEND, "canonicalization/mappings/specs");

function currentSpecVersion(): string {
  const registry = readFileSync(resolve(SPECS, "registry.yaml"), "utf8");
  const version = registry.match(/^derivations:\s*(\S+)/m)?.[1];
  if (!version) throw new Error("registry.yaml names no derivations spec");
  return version;
}

function currentDerivationRules(): string[] {
  const spec = readFileSync(resolve(SPECS, `${currentSpecVersion()}.yaml`), "utf8");
  return [...spec.matchAll(/^\s*- rule:\s*(\S+)/gm)].map((m) => m[1]);
}

// The citation map also returns the fundamentals engine's rules (Ops 18b).
function fundamentalsRules(): string[] {
  const engine = readFileSync(resolve(BACKEND, "fundamentals/engine.py"), "utf8");
  return [...new Set([...engine.matchAll(/"(fundamentals_v1\.[a-z_]+)"/g)].map((m) => m[1]))];
}

describe("DERIVATION_LABEL", () => {
  it("labels every rule in the current derivations spec", () => {
    const rules = currentDerivationRules();
    expect(rules.length).toBeGreaterThanOrEqual(6); // the read must find the rules
    const missing = rules.filter((r) => !(r in DERIVATION_LABEL));
    expect(missing).toEqual([]);
  });

  it("labels every fundamentals_v1 rule the citation map can return", () => {
    const rules = fundamentalsRules();
    expect(rules).toHaveLength(3); // the read must find the rules
    expect(rules.filter((r) => !(r in DERIVATION_LABEL))).toEqual([]);
  });

  it("names every operand of every rule, so a card never prints a raw key", () => {
    const spec = readFileSync(resolve(SPECS, `${currentSpecVersion()}.yaml`), "utf8");
    const specOperands = [...spec.matchAll(/^\s*operands:\s*\[([^\]]+)\]/gm)].flatMap((m) =>
      m[1].split(",").map((s) => s.trim()),
    );
    const engine = readFileSync(resolve(BACKEND, "fundamentals/engine.py"), "utf8");
    const constants = Object.fromEntries(
      [...engine.matchAll(/^([A-Z_]+_CONCEPT) = "([a-z_]+)"/gm)].map((m) => [m[1], m[2]]),
    );
    const block = engine.slice(engine.indexOf("FUNDAMENTALS_RULE_OPERANDS"), engine.indexOf("}", engine.indexOf("FUNDAMENTALS_RULE_OPERANDS")));
    const fundamentalsOperands = [...block.matchAll(/\b([A-Z_]+_CONCEPT)\b/g)].map((m) => constants[m[1]]);
    expect(specOperands.length).toBeGreaterThanOrEqual(12); // the reads must find the operands
    expect(fundamentalsOperands).toHaveLength(6);
    const unnamed = [...new Set([...specOperands, ...fundamentalsOperands])].filter((c) => !c || !(c in CONCEPT_LABEL));
    expect(unnamed).toEqual([]);
  });

  it("describes SG&A as both of its parts", () => {
    expect(DERIVATION_LABEL.sga_general_plus_selling).toBe(
      "general & administrative + selling & marketing",
    );
  });
});

const KO = "0000021344";
const BCE = "0000718940";
const KO_2025 = "0001628280-26-010047";
const KO_2018 = "0000021344-19-000014";
const BCE_2025 = "0001193125-26-095004";

describe("edgarDocumentUrl", () => {
  it("opens an Inline XBRL filing in the SEC viewer, with the company CIK unpadded", () => {
    expect(edgarDocumentUrl(KO, KO_2025, "ko-20251231.htm", true)).toBe(
      "https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm",
    );
  });

  it("opens a filing EDGAR does not flag Inline XBRL as the plain document", () => {
    expect(edgarDocumentUrl(KO, KO_2018, "a2018123110-k.htm", false)).toBe(
      "https://www.sec.gov/Archives/edgar/data/21344/000002134419000014/a2018123110-k.htm",
    );
    expect(edgarDocumentUrl(BCE, BCE_2025, "d86374d40f.htm", null)).toBe(
      "https://www.sec.gov/Archives/edgar/data/718940/000119312526095004/d86374d40f.htm",
    );
  });

  it("falls back to the folder when the document is unknown or not a plain file name", () => {
    const folder = "https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/";
    expect(edgarFilingUrl(KO, KO_2025)).toBe(folder);
    for (const doc of [null, undefined, "", "sub/ko.htm", "../x.htm", "https://evil.example/x.htm", "ko 2025.htm"]) {
      expect(edgarDocumentUrl(KO, KO_2025, doc, true)).toBe(folder);
    }
  });
});

// Literal values from the dev store (concepts_v21), the approved mockup's four paths.
const MAP: CitationMap = {
  facts: [
    { canonical_concept: "revenue", fiscal_year: 2025, accession_number: KO_2025, value: 47941000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:Revenues", restated: false },
    { canonical_concept: "total_assets", fiscal_year: 2025, accession_number: KO_2025, value: 104816000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:Assets", restated: false },
    { canonical_concept: "stockholders_equity", fiscal_year: 2025, accession_number: KO_2025, value: 32169000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:StockholdersEquity", restated: false },
    { canonical_concept: "total_liabilities", fiscal_year: 2025, accession_number: KO_2025, value: 72647000000,
      unit: "USD", derivation: "assets_minus_equity", source_tag: null, restated: false },
    { canonical_concept: "revenue", fiscal_year: 2016, accession_number: KO_2018, value: 41863000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:Revenues", restated: false },
    { canonical_concept: "cogs", fiscal_year: 2025, accession_number: KO_2025, value: 18324000000,
      unit: "USD", derivation: null, source_tag: "us-gaap:CostOfGoodsAndServicesSold", restated: true },
  ],
  filings: {
    [KO_2025]: { form_type: "10-K", filing_date: "2026-02-20", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
                 primary_document: "ko-20251231.htm", is_inline_xbrl: true },
    [KO_2018]: { form_type: "10-K", filing_date: "2019-02-21", fiscal_year: 2018, fiscal_year_end: "2018-12-31",
                 primary_document: "a2018123110-k.htm", is_inline_xbrl: false },
  },
  rules: {
    assets_minus_equity: { operation: "subtract", operands: ["total_assets", "stockholders_equity"] },
    "fundamentals_v1.gross_profit_from_revenue_minus_cogs": { operation: "subtract", operands: ["revenue", "cogs"] },
  },
};
const BCE_MAP: CitationMap = {
  facts: [
    { canonical_concept: "revenue", fiscal_year: 2025, accession_number: BCE_2025, value: 24468000000,
      unit: "CAD", derivation: null, source_tag: "ifrs-full:RevenueFromContractsWithCustomers", restated: false },
  ],
  filings: {
    [BCE_2025]: { form_type: "40-F", filing_date: "2026-03-06", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
                  primary_document: "d86374d40f.htm", is_inline_xbrl: true },
  },
  rules: {},
};

const index = indexCitations(MAP);
const chip = (concept: string, fy: number, acc = KO_2025, derivation: string | null = null) =>
  ({ cik: KO, accessionNumber: acc, canonicalConcept: concept, fiscalYear: fy, derivation });

describe("citationCard", () => {
  it("path 1: a filed figure in an Inline XBRL 10-K", () => {
    const card = citationCard(index, { ...chip("revenue", 2025), label: "Revenue" });
    expect(card).toEqual({
      heading: "Revenue · FY2025",
      value: "47,941,000,000 USD",
      sourceTag: "us-gaap:Revenues",
      filedIn: "Form 10-K for fiscal year 2025 (ended 2025-12-31), filed 2026-02-20",
      accessionNumber: KO_2025,
      derivationLabel: null,
      inputs: [],
      notes: [{ kind: "inline", text: "Opens in the SEC's Inline XBRL viewer, where every tagged number in the filing can be clicked." }],
      documentUrl: "https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm",
      documentLabel: "Open the 10-K ↗",
      folderUrl: "https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/",
    });
  });

  it("path 2: a derived figure lists its filed inputs, the second one subtracted", () => {
    const card = citationCard(index, chip("total_liabilities", 2025));
    expect(card.value).toBe("72,647,000,000 USD");
    expect(card.sourceTag).toBeNull();
    expect(card.derivationLabel).toBe("total assets − shareholders' equity");
    expect(card.inputs).toEqual([
      { concept: "total_assets", label: "Total assets", sourceTag: "us-gaap:Assets", value: "104,816,000,000 USD",
        derived: false, negated: false, missing: false },
      { concept: "stockholders_equity", label: "Shareholders' equity", sourceTag: "us-gaap:StockholdersEquity",
        value: "32,169,000,000 USD", derived: false, negated: true, missing: false },
    ]);
  });

  it("the map's derivation wins over a chip that says null (a canonical derived fact)", () => {
    expect(citationCard(index, chip("total_liabilities", 2025)).derivationLabel).toBe(
      "total assets − shareholders' equity",
    );
  });

  it("path 3: a 40-F says the statements MAY be in an exhibit", () => {
    const card = citationCard(indexCitations(BCE_MAP), { ...chip("revenue", 2025, BCE_2025), cik: BCE });
    expect(card.value).toBe("24,468,000,000 CAD");
    expect(card.sourceTag).toBe("ifrs-full:RevenueFromContractsWithCustomers");
    expect(card.filedIn).toBe("Form 40-F for fiscal year 2025 (ended 2025-12-31), filed 2026-03-06");
    expect(card.notes.map((n) => n.kind)).toEqual(["forty_f", "inline"]);
    expect(card.notes[0].text).toBe(
      "A 40-F's main document may be a short cover, with the financial statements in an attached exhibit. Use \"All files in this filing\" if the main document doesn't show them.",
    );
    expect(card.documentLabel).toBe("Open the 40-F ↗");
  });

  it("path 4: a figure from a later filing's comparative column names that filing's year", () => {
    const card = citationCard(index, chip("revenue", 2016, KO_2018));
    expect(card.value).toBe("41,863,000,000 USD");
    expect(card.filedIn).toBe("Form 10-K for fiscal year 2018 (ended 2018-12-31), filed 2019-02-21");
    expect(card.notes).toEqual([{
      kind: "comparative",
      text: "This FY2016 figure comes from the comparative column of the FY2018 report, so look for the 2016 column there.",
    }]);
    expect(card.documentUrl).toBe(
      "https://www.sec.gov/Archives/edgar/data/21344/000002134419000014/a2018123110-k.htm",
    );
  });

  it("a restated key shows the filing but never a value or a tag (D-18b-2)", () => {
    const card = citationCard(index, chip("cogs", 2025));
    expect(card.value).toBeNull();
    expect(card.sourceTag).toBeNull();
    expect(card.filedIn).toBe("Form 10-K for fiscal year 2025 (ended 2025-12-31), filed 2026-02-20");
    expect(card.notes.map((n) => n.kind)).toEqual(["restated", "inline"]);
  });

  it("a restated derived key lists no inputs: they would add up to today's figure", () => {
    const restatedSga = indexCitations({
      ...MAP,
      facts: [
        ...MAP.facts,
        { canonical_concept: "sga", fiscal_year: 2025, accession_number: KO_2025, value: 281503000,
          unit: "USD", derivation: "sga_general_plus_selling", source_tag: null, restated: true },
        { canonical_concept: "general_and_administrative", fiscal_year: 2025, accession_number: KO_2025,
          value: 83295000, unit: "USD", derivation: null, source_tag: "us-gaap:GeneralAndAdministrativeExpense",
          restated: false },
      ],
      rules: { ...MAP.rules, sga_general_plus_selling: { operation: "add", operands: ["general_and_administrative", "selling_and_marketing"] } },
    });
    const plain = citationCard(restatedSga, chip("sga", 2025));
    expect([plain.value, plain.derivationLabel, plain.inputs]).toEqual([null, null, []]);
    expect(isDerivedCitation(restatedSga, chip("sga", 2025))).toBe(false); // the badge agrees with the card
    const own = citationCard(restatedSga, chip("sga", 2025, KO_2025, "sga_general_plus_selling"));
    expect([own.value, own.derivationLabel, own.inputs]).toEqual(
      [null, "general & administrative + selling & marketing", []],
    );
  });

  it("a restated operand is listed without its value", () => {
    const card = citationCard(index, chip("gross_profit", 2025, KO_2025, "fundamentals_v1.gross_profit_from_revenue_minus_cogs"));
    expect(card.value).toBeNull(); // computed at read time, never in the map
    expect(card.derivationLabel).toBe("revenue − cost of revenue");
    expect(card.inputs).toEqual([
      { concept: "revenue", label: "Revenue", sourceTag: "us-gaap:Revenues", value: "47,941,000,000 USD",
        derived: false, negated: false, missing: false },
      { concept: "cogs", label: "Cost of revenue", sourceTag: null, value: null, derived: false, negated: true,
        missing: false },
    ]);
    expect(card.notes.map((n) => n.kind)).toEqual(["inline"]);
  });

  it("a different accession for the same concept and year is not a match (D-18b-1)", () => {
    const card = citationCard(index, chip("revenue", 2025, "0001628280-25-009999"));
    expect(card.value).toBeNull();
    expect(card.sourceTag).toBeNull();
    expect(card.filedIn).toBeNull();
    expect(card.notes.map((n) => n.kind)).toEqual(["not_in_map"]);
    expect(card.documentUrl).toBe("https://www.sec.gov/Archives/edgar/data/21344/000162828025009999/");
    expect(card.documentLabel).toBe("Open the filing ↗");
    expect(card.folderUrl).toBeNull();
  });

  it("with no map at all, every chip still gets its filing link and says why (D-18b-3)", () => {
    const card = citationCard(indexCitations(null), chip("revenue", 2025));
    expect(card.value).toBeNull();
    expect(card.documentUrl).toBe("https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/");
    expect(card.notes).toEqual([{
      kind: "unavailable",
      text: "This citation's details couldn't be loaded just now, so only its filing is shown.",
    }]);
  });

  it("the DERIVED badge follows the map when the chip passes no derivation", () => {
    expect(isDerivedCitation(index, chip("total_liabilities", 2025))).toBe(true);
    expect(isDerivedCitation(index, chip("revenue", 2025))).toBe(false);
    expect(isDerivedCitation(index, chip("total_liabilities", 2025, KO_2018))).toBe(false); // accession differs
    expect(isDerivedCitation(indexCitations(null), chip("gross_profit", 2025, KO_2025, "fundamentals_v1.x"))).toBe(true);
  });

  it("an operand missing from this year's facts says so instead of disappearing", () => {
    const card = citationCard(indexCitations({ ...MAP, facts: MAP.facts.filter((f) => f.canonical_concept !== "stockholders_equity") }),
      chip("total_liabilities", 2025));
    expect(card.inputs[1]).toEqual({ concept: "stockholders_equity", label: "Shareholders' equity", sourceTag: null,
      value: null, derived: false, negated: true, missing: true });
  });
});

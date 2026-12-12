// The citation card's data and decisions (Ops 18b, #207). Pure, with no "use client",
// so server components (AcquiredBrands, ProvenanceFooter) can keep importing
// edgarFilingUrl: a plain function exported from a "use client" module becomes a client
// reference that a server component cannot call.
//
// Everything the card says is decided here from stored provenance, by rule. Nothing is
// phrased per figure, and no figure is ever originated.

import conceptLabels from "../../lib/conceptLabels.json";

// conceptLabels.json holds exactly the scored inputs (test_concept_labels.py). A rule's
// operands reach further, so their other names live here; CitationChip.test.ts requires
// a name for every operand of every rule the citation map can return.
export const OPERAND_LABEL: Record<string, string> = {
  stockholders_equity: "Shareholders' equity",
  near_term_debt: "Debt due within a year",
  general_and_administrative: "General & administrative",
  selling_and_marketing: "Selling & marketing",
  profit_before_tax: "Pre-tax profit",
  interest_expense: "Interest expense",
  cash: "Cash",
  cash_equivalents: "Cash equivalents",
  // Ops 38: operands of shares_issued_minus_treasury, at the fiscal year end.
  shares_issued: "Shares issued",
  treasury_shares: "Treasury shares",
};

export const CONCEPT_LABEL: Record<string, string> = { ...OPERAND_LABEL, ...conceptLabels };

export function edgarFilingUrl(cik: string, accessionNumber: string): string {
  const cikNoLeadingZeros = String(Number(cik));
  const accessionNoDashes = accessionNumber.replace(/-/g, "");
  return `https://www.sec.gov/Archives/edgar/data/${cikNoLeadingZeros}/${accessionNoDashes}/`;
}

/** EDGAR's main document for a filing: the SEC's Inline XBRL viewer when EDGAR flags the
 *  filing Inline XBRL, the plain document otherwise, and the folder when the document is
 *  unknown or not a plain file name. Always the COMPANY CIK, never the accession prefix. */
export function edgarDocumentUrl(
  cik: string,
  accessionNumber: string,
  primaryDocument: string | null | undefined,
  isInlineXbrl: boolean | null | undefined,
): string {
  const folder = edgarFilingUrl(cik, accessionNumber);
  if (!primaryDocument || !/^[A-Za-z0-9._-]+$/.test(primaryDocument) || primaryDocument.includes("..")) {
    return folder;
  }
  if (isInlineXbrl === true) {
    return `https://www.sec.gov/ix?doc=${folder.slice("https://www.sec.gov".length)}${primaryDocument}`;
  }
  return `${folder}${primaryDocument}`;
}

// Human-readable description of a derivation rule. Every rule the citation map can
// return must appear here (CitationChip.test.ts reads the derivations spec and the
// fundamentals engine): an unknown rule falls back to its raw snake_case name.
export const DERIVATION_LABEL: Record<string, string> = {
  assets_minus_equity: "total assets − shareholders' equity",
  total_debt_current_plus_noncurrent: "debt due within a year + long-term debt",
  sga_general_plus_selling: "general & administrative + selling & marketing",
  ebit_pbt_plus_interest: "pre-tax profit + interest expense",
  revenue_minus_cost_of_sales: "revenue − cost of sales",
  cash_plus_cash_equivalents: "cash + cash equivalents",
  shares_issued_minus_treasury: "shares issued − treasury shares",
  "fundamentals_v1.gross_profit_from_revenue_minus_cogs": "revenue − cost of revenue",
  "fundamentals_v1.other_from_gross_profit_minus_earnings": "gross profit − net income",
  "fundamentals_v1.other_from_revenue_minus_earnings": "revenue − net income",
};

// --- The citation map, as GET /api/companies/{ticker}/citations returns it ----------

export type CitationFact = {
  canonical_concept: string;
  fiscal_year: number;
  accession_number: string;
  /** The API sends exact decimal strings; numbers support previously cached maps. */
  value: string | number;
  unit: string | null;
  derivation: string | null;
  source_tag: string | null;
  restated: boolean;
};

export type CitationFiling = {
  form_type: string;
  filing_date: string;
  fiscal_year: number;
  fiscal_year_end: string;
  primary_document: string | null;
  is_inline_xbrl: boolean | null;
};

export type CitationRule = { operation: "add" | "subtract"; operands: string[] };

export type CitationMap = {
  generation?: string | null;
  facts: CitationFact[];
  filings: Record<string, CitationFiling>;
  rules: Record<string, CitationRule>;
};

export type CitationIndex = {
  /** false when the page has no map (its fetch failed): no chip can be looked up. */
  loaded: boolean;
  facts: Map<string, CitationFact>;
  filings: Record<string, CitationFiling>;
  rules: Record<string, CitationRule>;
};

const key = (concept: string, fiscalYear: number) => `${concept}|${fiscalYear}`;

export const EMPTY_CITATION_INDEX: CitationIndex = { loaded: false, facts: new Map(), filings: {}, rules: {} };

export function indexCitations(map: CitationMap | null | undefined): CitationIndex {
  if (!map) return EMPTY_CITATION_INDEX;
  return {
    loaded: true,
    facts: new Map(map.facts.map((f) => [key(f.canonical_concept, f.fiscal_year), f])),
    filings: map.filings ?? {},
    rules: map.rules ?? {},
  };
}

// --- What one card shows ----------------------------------------------------------

export type ChipCitation = {
  cik: string;
  accessionNumber: string;
  canonicalConcept: string;
  fiscalYear: number;
  derivation?: string | null;
  label?: string;
};

export type CardInput = {
  concept: string;
  /** The concept's readable name (lib/conceptLabels.json), or the key when none exists. */
  label: string;
  /** null when the operand is not among this year's current facts. */
  sourceTag: string | null;
  value: string | null;
  derived: boolean;
  /** The second operand of a subtraction prints with a minus sign. */
  negated: boolean;
  missing: boolean;
};

export type CardNote = "inline" | "forty_f" | "comparative" | "restated" | "not_in_map" | "unavailable";

export type CitationCardModel = {
  heading: string;
  value: string | null;
  sourceTag: string | null;
  /** "Form 10-K for fiscal year 2025 (ended 2025-12-31), filed 2026-02-20", or null. */
  filedIn: string | null;
  accessionNumber: string;
  derivationLabel: string | null;
  inputs: CardInput[];
  notes: { kind: CardNote; text: string }[];
  documentUrl: string;
  documentLabel: string;
  /** null when the main link already IS the folder. */
  folderUrl: string | null;
};

/** A stored figure printed whole, with its unit: "47,941,000,000 USD". Never compacted:
 *  the card exists to show the figure as filed. */
export function formatFiledValue(value: string | number, unit: string | null): string {
  // Keep the decimal string intact: Number()/Intl would round large amounts and
  // their fractional digits. Numeric(28,6) is sent without exponent notation.
  const [whole, fraction = ""] = String(value).split(".");
  const integer = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const decimals = fraction.replace(/0+$/, "");
  const digits = decimals ? `${integer}.${decimals}` : integer;
  return unit ? `${digits} ${unit}` : digits;
}

/** Whether a chip's figure is computed rather than filed: its own derivation, or the
 *  derivation of the map entry it matches. Cheap, so every closed chip can call it. */
export function isDerivedCitation(index: CitationIndex, chip: ChipCitation): boolean {
  if (chip.derivation) return true;
  const candidate = index.facts.get(key(chip.canonicalConcept, chip.fiscalYear));
  return Boolean(
    candidate && candidate.accession_number === chip.accessionNumber && !candidate.restated && candidate.derivation,
  );
}

export function citationCard(index: CitationIndex, chip: ChipCitation): CitationCardModel {
  const candidate = index.facts.get(key(chip.canonicalConcept, chip.fiscalYear));
  // D-18b-1: an entry counts only when it cites the same filing as the chip.
  const fact = candidate && candidate.accession_number === chip.accessionNumber ? candidate : null;
  const filing = index.filings[chip.accessionNumber] ?? null;
  // D-18b-2: a restated key shows the filing, never a value or a tag. That covers the
  // map's derivation and inputs too: today's inputs add up to today's figure, which may
  // not be the one the chip's run used. Only the chip's own derivation is trusted then.
  const trusted = fact && !fact.restated ? fact : null;
  const derivation = (trusted ? trusted.derivation : null) ?? chip.derivation ?? null;
  // API-only waterfall rules have no CanonicalFact of their own. A canonical rule,
  // however, needs a matching parent before today's operands can explain that value.
  const apiRule = derivation?.startsWith("fundamentals_v1.") ?? false;

  const notes: CitationCardModel["notes"] = [];
  if (fact?.restated) {
    notes.push({
      kind: "restated",
      text: "This filing's figure was re-read after a restatement or mapping change, so the value isn't repeated here. Check the filing.",
    });
  } else if (!index.loaded) {
    notes.push({
      kind: "unavailable",
      text: "This citation's details couldn't be loaded just now, so only its filing is shown.",
    });
  } else if (!fact && !apiRule) {
    notes.push({
      kind: "not_in_map",
      text: "This citation isn't among the current figures (it can come from an earlier run), so only its filing is shown.",
    });
  }
  if (filing && filing.fiscal_year !== chip.fiscalYear) {
    notes.push({
      kind: "comparative",
      text: `This FY${chip.fiscalYear} figure comes from the comparative column of the FY${filing.fiscal_year} report, so look for the ${chip.fiscalYear} column there.`,
    });
  }
  if (filing?.form_type.startsWith("40-F")) {
    notes.push({
      kind: "forty_f",
      text: "A 40-F's main document may be a short cover, with the financial statements in an attached exhibit. Use \"All files in this filing\" if the main document doesn't show them.",
    });
  }
  const documentUrl = edgarDocumentUrl(chip.cik, chip.accessionNumber, filing?.primary_document, filing?.is_inline_xbrl);
  const folder = edgarFilingUrl(chip.cik, chip.accessionNumber);
  if (documentUrl.startsWith("https://www.sec.gov/ix?doc=")) {
    notes.push({
      kind: "inline",
      text: "Opens in the SEC's Inline XBRL viewer, where every tagged number in the filing can be clicked.",
    });
  }

  const rule = derivation && !fact?.restated && (trusted || apiRule) ? index.rules[derivation] : undefined;
  const inputs: CardInput[] = (rule?.operands ?? []).map((concept, i) => {
    const found = index.facts.get(key(concept, chip.fiscalYear)) ?? null;
    // An API-only rule has no parent fact to pin the filing, so each input must come
    // from the chip's own filing: an older figure never lists a newer filing's inputs.
    const operand = found && (!apiRule || found.accession_number === chip.accessionNumber) ? found : null;
    const shown = operand && !operand.restated ? operand : null;
    return {
      concept,
      label: CONCEPT_LABEL[concept] ?? concept,
      sourceTag: shown?.source_tag ?? null,
      value: shown ? formatFiledValue(shown.value, shown.unit) : null,
      derived: Boolean(operand?.derivation),
      negated: rule?.operation === "subtract" && i > 0,
      missing: operand === null,
    };
  });

  return {
    heading: `${chip.label ?? chip.canonicalConcept} · FY${chip.fiscalYear}`,
    value: trusted ? formatFiledValue(trusted.value, trusted.unit) : null,
    sourceTag: trusted?.source_tag ?? null,
    filedIn: filing
      ? `Form ${filing.form_type} for fiscal year ${filing.fiscal_year} (ended ${filing.fiscal_year_end}), filed ${filing.filing_date}`
      : null,
    accessionNumber: chip.accessionNumber,
    derivationLabel: derivation ? (DERIVATION_LABEL[derivation] ?? derivation) : null,
    inputs,
    notes,
    documentUrl,
    documentLabel: documentUrl === folder ? "Open the filing ↗" : `Open the ${filing?.form_type ?? "filing"} ↗`,
    folderUrl: documentUrl === folder ? null : folder,
  };
}

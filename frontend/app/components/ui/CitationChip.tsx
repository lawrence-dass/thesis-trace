// Provenance citation, promoted from plain gray text to a real link to the
// source SEC EDGAR filing (AD-19; PRD UJ-1/UJ-2's core differentiator).
// Outlined and transparent rather than filled, so it reads as a reference/
// footnote and never competes visually with the tri-state signal palette
// (DESIGN.md Components — Citation chip). The URL is constructed client-side
// from cik + accession_number; no backend change needed.
import { ExternalLinkIcon } from "./icons";

export function edgarFilingUrl(cik: string, accessionNumber: string): string {
  const cikNoLeadingZeros = String(Number(cik));
  const accessionNoDashes = accessionNumber.replace(/-/g, "");
  return `https://www.sec.gov/Archives/edgar/data/${cikNoLeadingZeros}/${accessionNoDashes}/`;
}

// Human-readable description of a derivation rule, for the chip's tooltip.
// Every canonicalization rule in the current derivations spec must appear here
// (CitationChip.test.ts reads the spec): an unknown rule falls back to its raw
// snake_case name, which five of the six did until Ops 5.
export const DERIVATION_LABEL: Record<string, string> = {
  assets_minus_equity: "total assets − shareholders' equity",
  total_debt_current_plus_noncurrent: "debt due within a year + long-term debt",
  sga_general_plus_selling: "general & administrative + selling & marketing",
  ebit_pbt_plus_interest: "pre-tax profit + interest expense",
  revenue_minus_cost_of_sales: "revenue − cost of sales",
  cash_plus_cash_equivalents: "cash + cash equivalents",
  "fundamentals_v1.gross_profit_from_revenue_minus_cogs": "revenue − cost of revenue",
  "fundamentals_v1.other_from_gross_profit_minus_earnings": "gross profit − net income",
  "fundamentals_v1.other_from_revenue_minus_earnings": "revenue − net income",
};

export function CitationChip({
  cik,
  accessionNumber,
  canonicalConcept,
  fiscalYear,
  derivation = null,
  label,
}: {
  cik: string;
  accessionNumber: string;
  canonicalConcept: string;
  fiscalYear: number;
  /** A readable name for the concept (Ops 14); without one the chip prints the key. */
  label?: string;
  /**
   * null when the figure is a filed XBRL tag in this accession. When set, the
   * figure was COMPUTED from other canonical facts — the filing is the correct
   * provenance root (same balance-sheet date) but states no such line item, so
   * the chip must say so rather than implying it was filed (FR-8, AD-19).
   */
  derivation?: string | null;
}) {
  const isDerived = Boolean(derivation);
  const how = derivation ? (DERIVATION_LABEL[derivation] ?? derivation) : null;

  return (
    <a
      href={edgarFilingUrl(cik, accessionNumber)}
      target="_blank"
      rel="noopener noreferrer"
      title={
        isDerived
          ? `Derived, not filed: computed as ${how}. Opens the source filing for that balance-sheet date (accession ${accessionNumber}) — it contains the inputs, not this figure.`
          : `View source filing on SEC EDGAR (accession ${accessionNumber})`
      }
      className="inline-flex items-center gap-1 rounded-[var(--radius-chip)] border border-[var(--color-border)] px-2 py-0.5 text-[var(--text-caption)] text-[var(--color-ink-faint)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-ink-muted)]"
    >
      <span>{label ?? canonicalConcept}</span>
      {label ? <span aria-hidden>·</span> : null}
      <span className="font-mono tabular-nums">FY{fiscalYear}</span>
      {isDerived ? (
        // Story 11.2: uppercase, matching Badge's terminal-precision typography.
        <span className="rounded-[var(--radius-chip)] bg-[var(--color-signal-caveat-bg)] px-1 uppercase tracking-[var(--tracking-label)] text-[var(--color-signal-caveat)]">
          derived
        </span>
      ) : null}
      <ExternalLinkIcon className="h-3 w-3 flex-shrink-0" />
    </a>
  );
}

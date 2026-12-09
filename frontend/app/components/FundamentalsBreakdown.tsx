// "See the full breakdown" (Ops 20, #205): revenue to earnings, step by step,
// against the year before, closed by default under the per-dollar block.
//
// EVERY FIGURE IS THE API'S. Values, shares of revenue, step amounts and changes are
// computed in Python and served (`fundamentals.breakdown`). This file only prints
// them: `compactAmount` for amounts, and a sign. The one text operation on a figure
// is swapping a leading "-" for a typographic "−" or adding "+" (AC 6): no
// arithmetic, so the table cannot disagree with the server.

import type { FundamentalsFigure } from "./Fundamentals";
import { CitationChip } from "./ui/CitationChip";
import { compactAmount } from "./ui/format";
import { Term } from "./ui/Term";
import type { TermId } from "./ui/termDefinitions";

export type BreakdownTotalKey = "revenue" | "gross_profit" | "ebit" | "profit_before_tax" | "earnings";

export type BreakdownCell = {
  value: number | null;
  pct_of_revenue: string | null;
  figure: FundamentalsFigure | null;
  reason: string | null;
};

export type BreakdownRow = {
  kind: "total" | "step" | "absent";
  key: string;
  label: string;
  /** One per entry in `Breakdown.years`, in that order. */
  cells: BreakdownCell[];
  from_key: BreakdownTotalKey | null;
  to_key: BreakdownTotalKey | null;
  /** Percent, one decimal ("1.9", "-32.3"); null with `change_reason` when withheld. */
  change: string | null;
  change_reason: string | null;
};

export type Breakdown = {
  /** [latest] or [latest, prior]. */
  years: number[];
  rows: BreakdownRow[];
  ebit_derived: boolean;
};

/** "-38.4" → "−38.4": the typographic minus. Text only. */
function minus(text: string): string {
  return text.startsWith("-") ? `−${text.slice(1)}` : text;
}

/** A served signed string with an explicit sign: "4.7" → "+4.7", "-6.0" → "−6.0". */
function signed(text: string): string {
  if (text.startsWith("-")) return minus(text);
  return /^0(\.0+)?$/.test(text) ? text : `+${text}`;
}

function amount(value: number): string {
  return minus(compactAmount(value));
}

function signedAmount(value: number): string {
  return value === 0 ? compactAmount(value) : signed(compactAmount(value));
}

const TOTAL_TERM: Partial<Record<string, TermId>> = {
  gross_profit: "gross-profit",
};

function totalLabel(row: BreakdownRow, ebitDerived: boolean): React.ReactNode {
  const term: TermId | undefined =
    row.key === "ebit" ? (ebitDerived ? "ebit-rebuilt" : "operating-profit") : TOTAL_TERM[row.key];
  return term ? <Term id={term}>{row.label}</Term> : row.label;
}

/** "—" with the reason for screen readers and on hover. */
function Dash({ reason }: { reason?: string | null }) {
  return (
    <span title={reason ?? undefined}>
      —{reason ? <span className="sr-only"> ({reason})</span> : null}
    </span>
  );
}

const NUM = "px-2 py-1.5 text-right font-mono tabular-nums whitespace-nowrap";

function TotalRow({
  row,
  years,
  ebitDerived,
  cik,
}: {
  row: BreakdownRow;
  years: number[];
  ebitDerived: boolean;
  cik?: string;
}) {
  const absent = row.kind === "absent";
  const allAbsent = row.cells.every((c) => c.value === null);
  const sharedAbsence = allAbsent && row.cells.every((c) => c.reason === row.cells[0].reason);
  const valueColumns = years.length * 2 + (years.length > 1 ? 1 : 0);
  return (
    <tr data-testid="breakdown-row" data-kind={row.kind} className="border-t border-[var(--color-border)]">
      <th scope="row" className="py-1.5 pr-2 text-left align-top font-semibold text-[var(--color-ink)]">
        <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <span>{absent ? row.label : totalLabel(row, ebitDerived)}</span>
          {cik
            ? row.cells.map((cell, i) =>
                cell.figure?.provenance ? (
                  <CitationChip
                    key={years[i]}
                    cik={cik}
                    accessionNumber={cell.figure.provenance.accession_number}
                    canonicalConcept={cell.figure.provenance.canonical_concept}
                    fiscalYear={cell.figure.provenance.fiscal_year}
                    derivation={cell.figure.provenance.derivation ?? null}
                  />
                ) : null,
              )
            : null}
        </span>
      </th>
      {sharedAbsence ? (
        <td colSpan={valueColumns} className="px-2 py-1.5 text-caption leading-relaxed text-[var(--color-ink-faint)]">
          {row.cells[0].reason}
        </td>
      ) : (
        <>
          {row.cells.map((cell, i) =>
            cell.value === null ? (
              <td
                key={years[i]}
                colSpan={2}
                className="px-2 py-1.5 text-caption leading-relaxed text-[var(--color-ink-faint)]"
              >
                {absent || allAbsent ? cell.reason : <Dash reason={cell.reason} />}
              </td>
            ) : (
              <CellPair key={years[i]} value={amount(cell.value)}
                pct={cell.pct_of_revenue === null ? null : `${minus(cell.pct_of_revenue)}%`}
                pctReason={cell.reason} />
            ),
          )}
          {years.length > 1 ? (
            <td className={`${NUM} text-[var(--color-ink)]`} data-testid="breakdown-change">
              {row.change !== null ? `${signed(row.change)}%` : <Dash reason={row.change_reason} />}
            </td>
          ) : null}
        </>
      )}
    </tr>
  );
}

function CellPair({ value, pct, pctReason, faint = false }: {
  value: string; pct: string | null; pctReason?: string | null; faint?: boolean;
}) {
  const tone = faint ? "text-[var(--color-ink-faint)]" : "text-[var(--color-ink)]";
  return (
    <>
      <td className={`${NUM} ${tone}`}>{value}</td>
      <td className={`${NUM} ${faint ? tone : "text-[var(--color-ink-muted)]"}`}>
        {pct === null ? <Dash reason={pctReason} /> : pct}
      </td>
    </>
  );
}

function StepRow({ row, years }: { row: BreakdownRow; years: number[] }) {
  return (
    // Plain faint text, as in the chosen mockup: a Term's link styling would make the
    // computed rows louder than the filed totals. The intro says what grey rows are.
    <tr data-testid="breakdown-row" data-kind="step" className="text-caption">
      <th scope="row" className="py-1 pl-4 pr-2 text-left align-top font-normal text-[var(--color-ink-faint)]">
        {row.label}
      </th>
      {row.cells.map((cell, i) =>
        cell.value === null ? (
          <td key={years[i]} colSpan={2} className={`${NUM} text-[var(--color-ink-faint)]`}>
            <Dash />
          </td>
        ) : (
          <CellPair
            key={years[i]}
            value={signedAmount(cell.value)}
            pct={cell.pct_of_revenue === null ? null : `${signed(cell.pct_of_revenue)}%`}
            pctReason={cell.reason}
            faint
          />
        ),
      )}
      {years.length > 1 ? <td /> : null}
    </tr>
  );
}

export function FundamentalsBreakdown({ data, cik }: { data: Breakdown; cik?: string }) {
  const { years, rows, ebit_derived: ebitDerived } = data;
  return (
    <details className="group border-t border-[var(--color-border)] pt-3" data-testid="fundamentals-breakdown">
      {/* list-none drops the native marker (Tailwind's reset leaves it inconsistent);
          the ▸/▾ follows the open state in CSS, as in the chosen mockup. */}
      <summary className="cursor-pointer list-none rounded text-label before:content-['▸_'] group-open:before:content-['▾_'] [&::-webkit-details-marker]:hidden font-semibold text-[var(--color-brand-link)] hover:text-[var(--color-brand-link-hover)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-brand-link)]">
        See the full breakdown
      </summary>
      <div className="mt-3 space-y-3">
        <p className="text-caption leading-relaxed text-[var(--color-ink-muted)]">
          How revenue becomes earnings, one step at a time, against the year before. Each total row cites its
          filed fact; the grey rows are differences ThesisTrace computes, not filed lines.
        </p>
        {/* Scrolls inside the card at narrow widths; never widens it. */}
        <div className="max-w-full overflow-x-auto" data-testid="breakdown-scroll">
          <table className="w-full min-w-[34rem] border-collapse text-label">
            <thead>
              <tr className="text-caption text-[var(--color-ink-faint)]">
                <th scope="col" className="py-1 pr-2 text-left font-normal">
                  <span className="sr-only">Line</span>
                </th>
                {years.map((year) => [
                  <th key={year} scope="col" className="px-2 py-1 text-right font-semibold">
                    FY{year}
                  </th>,
                  <th key={`${year}-pct`} scope="col" className="px-2 py-1 text-right font-normal">
                    % of revenue
                  </th>,
                ])}
                {years.length > 1 ? (
                  <th scope="col" className="px-2 py-1 text-right font-semibold">
                    Change
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) =>
                row.kind === "step" ? (
                  <StepRow key={row.key} row={row} years={years} />
                ) : (
                  <TotalRow key={row.key} row={row} years={years} ebitDerived={ebitDerived} cik={cik} />
                ),
              )}
            </tbody>
          </table>
        </div>
        <p className="text-caption leading-relaxed text-[var(--color-ink-faint)]">
          Tax and other items is earnings minus profit before tax. ThesisTrace does not yet map a filed income-tax
          line, so this can also include minority interests and discontinued operations. Changes are this year ÷
          last year − 1. Every figure is computed in Python and served.
        </p>
      </div>
    </details>
  );
}

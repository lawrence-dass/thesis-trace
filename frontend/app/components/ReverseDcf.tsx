// What the fiscal-year-end price implies about growth (Epic 6, Story 6.6; redesigned
// in Ops 9 to mockup D so a non-financial reader can answer what is being asked,
// what the answer is, and how sure it is).
//
// Presentation only — every figure here is computed by the backend and read
// verbatim (AD-8), including the 5-year multiples. The browser picks words and
// pixel positions, nothing else.
//
// Three layers, in reading order:
//  1. One sentence (mockup A's wording) and three ×-bars, for anyone.
//  2. The range, stated as a range, with "doesn't say whether the market is right".
//  3. The analyst grid and every input, in a closed accordion at the card's foot.
//
// Unchanged rule: no fair value, price target, upside or midpoint anywhere, because
// running the model backwards exists precisely to avoid producing one.

import {
  axisTicks,
  barRows,
  barsCaption,
  barsAriaLabel,
  CASH_FLOW_PROXY_NOTE,
  formatMultiple,
  pct,
  priceSentence,
  rangeFigures,
  scaleMax,
  shortName,
  teaserText,
  trackPct,
  type BarRow,
} from "./reverseDcfCard";
import { SensitivityDetails } from "./SensitivityDetails";
import { Badge } from "./ui/Badge";
import { Card } from "./ui/Card";
import { CitationChip } from "./ui/CitationChip";
import { compactAmount } from "./ui/format";
import { Term } from "./ui/Term";
import type { TermId } from "./ui/termDefinitions";

export type SensitivityCell = {
  discount_rate: number;
  terminal_growth: number;
  implied_growth: number | null;
  reason: string | null;
};

export type ReverseDcfOperand = {
  name: string;
  value: number;
  // Set only for a FILED figure. A computed one carries `derived_from` instead
  // and never wears a filed-line citation (AD-19).
  accession_number?: string | null;
  derived_from?: string[];
  derivation?: string | null;
  operation?: string | null;
  unit?: string | null;
  source?: string | null;
  period_end?: string | null;
  observed_on?: string | null;
  conversion_rate?: number | null;
  conversion_rate_date?: string | null;
  conversion_rate_source?: string | null;
};

export type ReverseDcf = {
  fiscal_year: number;
  implied_growth: number | null;
  insufficient_data: boolean;
  reason: string | null;
  range_low: number | null;
  range_high: number | null;
  sensitivity?: SensitivityCell[];
  resolved_cells: number;
  total_cells: number;
  discount_rate: number;
  terminal_growth: number;
  horizon_years: number;
  operands?: ReverseDcfOperand[];
  historical_revenue_cagr: number | null;
  historical_from_fiscal_year: number | null;
  historical_to_fiscal_year: number | null;
  // reverse_dcf_v2's comparison figures (Ops 9). Stored on the write path; the card
  // reads them and never raises a rate to a power itself. Optional because a v1
  // response (an un-migrated API) carries none of them.
  implied_multiple?: number | null;
  range_low_multiple?: number | null;
  range_high_multiple?: number | null;
  historical_multiple?: number | null;
  recent_revenue_cagr?: number | null;
  recent_multiple?: number | null;
  recent_from_fiscal_year?: number | null;
  recent_to_fiscal_year?: number | null;
  caveats?: string[];
  attribution: string;
  spec_version: string;
};

/** Rates cross the wire as FRACTIONS (0.372), never as percentages. */
export function formatRate(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

// Every operand the solver emits. Kept exhaustive on purpose: an unmapped name
// falls back to its raw snake_case, which renders lowercase beside mapped labels
// and makes one list look like two conventions.
//
// The last four are DERIVATION LEAVES. `_append_reverse_dcf_fact_operand` walks
// each derived fact's own operands, so a filer whose total debt or cash is a
// derivation exposes the parts too: CCJ emits near_term_debt/long_term_debt, and
// BCE emits all four (it tags Cash and CashEquivalents separately and never the
// combined concept). Neither filer was in the browser spot-check that this map's
// first version was written against — which is exactly how they got missed.
const OPERAND_LABEL: Record<string, string> = {
  free_cash_flow: "Free cash flow",
  cash_from_operations: "Cash from operations",
  capex: "Capital expenditure",
  market_cap: "Market capitalisation",
  market_price: "Market price",
  shares_outstanding: "Shares outstanding",
  total_debt: "Total debt",
  cash_and_equivalents: "Cash and equivalents",
  enterprise_value: "Enterprise value",
  near_term_debt: "Near-term debt",
  long_term_debt: "Long-term debt",
  cash: "Cash",
  cash_equivalents: "Cash equivalents",
  // Ops 38: the leaves of a derived share count (CPB: issued minus treasury).
  shares_issued: "Shares issued",
  treasury_shares: "Treasury shares",
};

// Only the two operand names whose meaning genuinely isn't self-evident from
// the label alone get wired to a Term (Story 11.6) — the rest (shares
// outstanding, cash, total debt, ...) don't need a definition to be
// understood.
const OPERAND_TERM: Partial<Record<string, TermId>> = {
  free_cash_flow: "free-cash-flow",
  enterprise_value: "enterprise-value",
};

export function labelFor(name: string): string {
  return OPERAND_LABEL[name] ?? name.replace(/_/g, " ");
}

/** Every operand name the label map claims to cover. Exported so a test can assert
 *  the map stays exhaustive — the review found it silently missing the four
 *  derivation leaves, which rendered raw snake_case beside mapped labels. */
export const OPERAND_LABEL_KEYS = Object.keys(OPERAND_LABEL);

/** The same label mid-sentence. None of these are proper nouns, so lowering the
 *  first character is safe and keeps "computed from cash from operations and
 *  capital expenditure" reading as prose rather than as a list of headings. */
export function inlineLabel(name: string): string {
  const label = labelFor(name);
  return label.charAt(0).toLowerCase() + label.slice(1);
}

/** "a", "a and b", "a, b, and c" — three operands joined with bare "and"s read as
 *  one run-on ("market cap and total debt and cash"), which obscures that
 *  enterprise value is a three-term expression.
 *
 *  The serial comma is load-bearing here rather than stylistic: one operand is
 *  itself named "cash and equivalents", so without it the last term reads
 *  "total debt and cash and equivalents" — three items or two, unknowable. */
export function joinList(parts: string[]): string {
  if (parts.length <= 1) return parts[0] ?? "";
  if (parts.length === 2) return `${parts[0]} and ${parts[1]}`;
  return `${parts.slice(0, -1).join(", ")}, and ${parts[parts.length - 1]}`;
}

// Amounts use the SHARED helper rather than a local one. `compactAmount` rounds
// before its magnitude test so 999,999,999 reads "1.00B" and not "1000M"; a local
// re-implementation of the same idea drifted from it on that exact boundary, which
// is the divergence ui/format.ts was extracted to end. Two cards on this page show
// money — they must only ever differ when the numbers do.

/** True when this run produced no implied figure.
 *
 *  One expression, used by BOTH the card body and the caveat gate, so the two
 *  cannot disagree about whether a figure exists — the same fault `compactAmount`
 *  carried, where a gate admitted a value its formatter then rendered below the
 *  gate's own threshold.
 */
export function hasNoFigure(dcf: Pick<ReverseDcf, "insufficient_data" | "implied_growth">): boolean {
  return dcf.insufficient_data || dcf.implied_growth === null;
}

/** Whether the card should render its caveats.
 *
 *  A caveat annotates a distortion IN a computed figure; with no figure there is
 *  nothing to annotate. Suncor rendered "A model based on that leftover cash will
 *  therefore imply a high growth rate for it" above a card reading "Insufficient
 *  data — no free cash flow", asserting a number that was not there.
 *
 *  Story 6.6 left it visible, reasoning that the caveat explained the absence
 *  because capital intensity is what consumes the free cash flow. Checked live
 *  2026-08-21: not so. Suncor reports 12.3-16.0bn of operating cash flow and tags
 *  NO capex concept at all, so its free cash flow is missing an operand rather
 *  than consumed by one. The caveat described a mechanism that had not occurred.
 *
 *  Presentation only (AD-8): the caveat data is untouched and still travels with
 *  every computed run.
 */
export function showsCaveats(dcf: Pick<ReverseDcf, "insufficient_data" | "implied_growth" | "caveats">): boolean {
  return !hasNoFigure(dcf) && !!dcf.caveats && dcf.caveats.length > 0;
}

/** The market price the solve used, and the day it was observed (Ops 8).
 *
 *  The price is the close on the fiscal-year-end date, not today's: AAPL's FY2026
 *  card uses 2026-09-25's close two months after it. The copy used to say "today's
 *  price", so a viewer could not tell. Read from the stored `market_price` operand
 *  rather than restated, so the label can only ever name the price the figure was
 *  actually solved against. Null when that operand or its date is absent. */
export function priceBasis(
  dcf: Pick<ReverseDcf, "operands">,
): { price: string; unit: string; date: string } | null {
  const op = dcf.operands?.find((o) => o.name === "market_price");
  if (!op || op.value == null || !op.observed_on) return null;
  return {
    price: op.value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
    unit: op.unit ?? "",
    date: op.observed_on,
  };
}

export function ReverseDcfCard({
  dcf,
  cik,
  companyName = "This company",
}: {
  dcf?: ReverseDcf | null;
  cik?: string;
  companyName?: string;
}) {
  // `null` means the filer resolved NO fiscal year at all — there is no run to
  // describe, so there is nothing to be missing. This is not the AD-16 case:
  // a filer that ran and could not resolve comes back as an OBJECT carrying
  // `insufficient_data` and a reason, and is rendered in full below.
  if (!dcf) return null;

  const sentence = priceSentence(dcf, companyName);
  const rows = barRows(dcf);
  const cells = dcf.sensitivity ?? [];
  const resolvedCells = cells.filter((c) => c.implied_growth !== null);

  return (
    <section className="space-y-3">
      <h2 className="text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-ink-faint)]">
        What the price implies
      </h2>
      {/* AC: the assumptions must read as ThesisTrace's, distinctly from the four
          academic models above, so the page cannot be mistaken for a published
          model's output. Stated here, on the badge, and in the attribution. */}
      <p className="text-label text-[var(--color-ink-faint)]">
        Not a published model and not a valuation — ThesisTrace runs a discounted cash
        flow backwards to ask what growth the market price would require.
      </p>

      <Card className="space-y-5 overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-label font-semibold text-[var(--color-ink)]">
              <Term id="implied-growth-rate">What is the price betting on?</Term>
            </h3>
            <Badge variant="brand" icon={false}>
              ThesisTrace assumptions
            </Badge>
          </div>
          <PriceLine dcf={dcf} />
        </div>

        {sentence ? (
          <p className="max-w-[62ch] text-title leading-snug text-[var(--color-ink)]">
            {sentence.map((s, i) =>
              s.figure ? (
                <span key={i} className="font-semibold tabular-nums text-[var(--color-brand-link)]">
                  {s.text}
                </span>
              ) : (
                <span key={i}>{s.text}</span>
              ),
            )}
          </p>
        ) : (
          <InsufficientData dcf={dcf} />
        )}

        {/* Ops 45: directly under the figure it qualifies, and only when there is one —
            the same gate as the caveats, for the same reason (hasNoFigure). */}
        {hasNoFigure(dcf) ? null : (
          <p
            data-testid="cash-flow-proxy"
            className="max-w-[62ch] text-caption leading-relaxed text-[var(--color-ink-muted)]"
          >
            {CASH_FLOW_PROXY_NOTE}
          </p>
        )}

        {rows.length > 0 ? (
          <div className="space-y-3">
            <p className="text-caption text-[var(--color-ink-muted)]">
              {barsCaption(sentence !== null, dcf.horizon_years)}
            </p>
            <MultipleBars rows={rows} years={dcf.horizon_years} />
          </div>
        ) : null}

        {sentence ? <RangeLine dcf={dcf} /> : null}

        {showsCaveats(dcf) ? (
          <ul className="space-y-1 border-t border-[var(--color-border)] pt-3">
            {(dcf.caveats ?? []).map((c, i) => (
              <li key={i} className="text-caption leading-snug text-[var(--color-ink-muted)]">
                {c}
              </li>
            ))}
          </ul>
        ) : null}

        {/* The API's own words, not a paraphrase — it states that the discount
            rate is a setting rather than a fact about this company. */}
        <p className="border-t border-[var(--color-border)] pt-3 text-caption leading-relaxed text-[var(--color-ink-faint)]">
          {dcf.attribution}
        </p>

        {/* AC 13: an insufficient run gets NO grid unless some cells resolved, but it
            keeps its inputs — they are how a reader checks why it did not resolve. */}
        <SensitivityDetails
          title="For analysts · How sensitive is this?"
          teaser={teaserText(resolvedCells.length > 0 ? cells : [], dcf.historical_revenue_cagr, companyName)}
        >
          {resolvedCells.length > 0 ? (
            <SensitivityGrid dcf={dcf} cells={cells} companyName={companyName} />
          ) : null}
          <Assumptions dcf={dcf} />
          {dcf.operands && dcf.operands.length > 0 ? (
            <Operands operands={dcf.operands} cik={cik} fiscalYear={dcf.fiscal_year} />
          ) : null}
          <p className="text-caption leading-relaxed text-[var(--color-ink-faint)]">
            Not a valuation and not a price target. Free cash flow is held at its FY{dcf.fiscal_year}{" "}
            share of revenue, so revenue growth and cash-flow growth are the same number.
            {hasNoFigure(dcf) ? null : (
              <>
                {" "}
                <span data-testid="cash-flow-proxy-analyst">{CASH_FLOW_PROXY_NOTE}</span>
              </>
            )}
          </p>
        </SensitivityDetails>
      </Card>
    </section>
  );
}

/** "FY2026 · price 341.07 USD on 2026-09-25" (Ops 8), from the stored operand. */
function PriceLine({ dcf }: { dcf: ReverseDcf }) {
  const basis = priceBasis(dcf);
  return (
    <span className="text-caption text-[var(--color-ink-faint)]">
      FY{dcf.fiscal_year}
      {basis ? (
        <>
          {" · price "}
          <span className="font-mono tabular-nums">
            {basis.price}
            {basis.unit ? ` ${basis.unit}` : ""}
          </span>
          {` on ${basis.date}`}
        </>
      ) : null}
    </span>
  );
}

/** AD-16: absence is SHOWN, with the reason. The track-record bars still render
 *  below it, because the company's own growth exists whether or not the DCF
 *  resolves — Suncor's is 7.7% a year since FY2016. */
function InsufficientData({ dcf }: { dcf: ReverseDcf }) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-headline font-semibold tabular-nums text-[var(--color-ink-faint)]">—</span>
        <Badge variant="pending">Insufficient data</Badge>
      </div>
      {dcf.reason ? (
        <p className="text-label leading-relaxed text-[var(--color-ink-muted)]">
          There is no answer for FY{dcf.fiscal_year}: {dcf.reason}.
        </p>
      ) : null}
      {/* A base can be insufficient while some grid cells still resolve. No filer
          does this today, so this is unobserved rather than verified — but
          dropping a resolved band would hide cells the contract says are shown. */}
      {dcf.range_low !== null && dcf.range_high !== null ? (
        <p className="text-caption text-[var(--color-ink-muted)]">
          Some assumption combinations still resolve:{" "}
          <span className="font-medium tabular-nums text-[var(--color-ink)]">
            {formatRate(dcf.range_low)} to {formatRate(dcf.range_high)}
          </span>{" "}
          <span className="text-[var(--color-ink-faint)]">
            ({dcf.resolved_cells} of {dcf.total_cells})
          </span>
        </p>
      ) : null}
    </div>
  );
}

/** The three ×-bars on one shared axis (AC 9). Filed rows are solid; the price's
 *  requirement is outlined in brand, with its range as a whisker, so what the
 *  company did and what the price assumes can never be read as the same kind of
 *  figure. Positioned divs, no charting library. */
function MultipleBars({ rows, years }: { rows: BarRow[]; years: number }) {
  const max = scaleMax(rows);
  const one = trackPct(1, max);
  return (
    <div
      role="img"
      aria-label={barsAriaLabel(rows, years)}
      className="grid grid-cols-[1fr_5.5rem] items-center gap-x-3.5 gap-y-3 sm:grid-cols-[14rem_1fr_5.75rem]"
    >
      {rows.map((r) => (
        <div key={r.key} className="contents">
          <div className="col-span-2 -mb-2 text-caption text-[var(--color-ink-muted)] sm:col-span-1 sm:mb-0">
            <span className="block text-label font-semibold text-[var(--color-ink)]">{r.label}</span>
            {r.sub}
          </div>
          <div className="relative h-[22px] rounded-[2px] bg-[var(--color-canvas)]">
            <div
              className={
                r.kind === "assumed"
                  ? "absolute inset-y-0 left-0 rounded-[2px] border-2 border-dashed border-[var(--color-brand-500)] bg-[var(--color-brand-50)]"
                  : "absolute inset-y-0 left-0 rounded-[2px] bg-[color-mix(in_srgb,var(--color-ink)_55%,var(--color-surface))]"
              }
              style={{ width: `${trackPct(r.multiple, max)}%` }}
            />
            <div
              className="absolute -inset-y-1 border-l border-dashed border-[var(--color-ink-faint)]"
              style={{ left: `${one}%` }}
            />
            {r.whisker ? (
              <div
                className="absolute top-1/2 border-t-2 border-[var(--color-ink)] before:absolute before:-top-[7px] before:left-0 before:h-3 before:border-l-2 before:border-[var(--color-ink)] after:absolute after:-top-[7px] after:right-0 after:h-3 after:border-l-2 after:border-[var(--color-ink)]"
                style={{
                  left: `${trackPct(r.whisker.low, max)}%`,
                  width: `${trackPct(r.whisker.high, max) - trackPct(r.whisker.low, max)}%`,
                }}
                title={`${formatMultiple(r.whisker.low)} to ${formatMultiple(r.whisker.high)} under other reasonable assumptions`}
              />
            ) : null}
          </div>
          <div
            className={`text-right font-mono text-label font-semibold leading-tight tabular-nums ${
              r.kind === "assumed" ? "text-[var(--color-brand-link)]" : "text-[var(--color-ink)]"
            }`}
          >
            {formatMultiple(r.multiple)}
            <small className="block text-caption font-normal text-[var(--color-ink-faint)]">
              {r.rate < 0 ? "−" : ""}
              {pct(r.rate)}/yr
            </small>
          </div>
        </div>
      ))}
      <div className="relative col-start-1 -mt-1.5 h-4 text-[10.5px] text-[var(--color-ink-faint)] sm:col-start-2">
        {axisTicks(max).map((t) => {
          const at = trackPct(t.at, max);
          const shift = t.at === 0 ? "" : t.at === max ? "-translate-x-full" : "-translate-x-1/2";
          return (
            <span key={t.label} className={`absolute top-0 whitespace-nowrap ${shift}`} style={{ left: `${at}%` }}>
              {t.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** AC 10: the range in both units, and what the card does not claim. */
function RangeLine({ dcf }: { dcf: ReverseDcf }) {
  const r = rangeFigures(dcf);
  return (
    <p className="text-caption leading-relaxed text-[var(--color-ink-muted)]">
      {r ? (
        <>
          <span aria-hidden="true">├──┤ </span>
          How sure is this? It depends on assumptions. Under other reasonable settings the price needs
          between <b className="text-[var(--color-ink)]">{r.low}</b> and{" "}
          <b className="text-[var(--color-ink)]">{r.high}</b> a year
          {r.lowMultiple && r.highMultiple
            ? ` (${r.lowMultiple} to ${r.highMultiple} over ${dcf.horizon_years} years)`
            : ""}
          .{" "}
          {dcf.resolved_cells < dcf.total_cells
            ? `${dcf.resolved_cells} of ${dcf.total_cells} settings resolved. `
            : ""}
        </>
      ) : null}
      ThesisTrace shows what the price assumes; it doesn&apos;t say whether the market is right.
    </p>
  );
}

/** Rates are compared within a tolerance: they arrive as floats from NUMERIC(18,10). */
function sameRate(a: number, b: number): boolean {
  return Math.abs(a - b) < 1e-9;
}

/** The 35 stored cells (AC 11). Rows are discount rates, columns growth-forever
 *  rates; stronger colour = more growth needed; the default pair is outlined; a
 *  green inset underline marks a cell needing no more than the long-run pace (an
 *  underline, not a dot — the dot collided with the digits at phone width). */
function SensitivityGrid({
  dcf,
  cells,
  companyName,
}: {
  dcf: ReverseDcf;
  cells: SensitivityCell[];
  companyName: string;
}) {
  const rates = [...new Set(cells.map((c) => c.discount_rate))].sort((a, b) => a - b);
  const growths = [...new Set(cells.map((c) => c.terminal_growth))].sort((a, b) => a - b);
  const values = cells.flatMap((c) => (c.implied_growth === null ? [] : [c.implied_growth]));
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const longRun = dcf.historical_revenue_cagr;
  const find = (r: number, t: number) =>
    cells.find((c) => sameRate(c.discount_rate, r) && sameRate(c.terminal_growth, t));

  return (
    <div className="space-y-2">
      <h4 className="text-label font-semibold text-[var(--color-ink)]">
        Growth per year the price needs, under each assumption pair
      </h4>
      <p className="max-w-[78ch] text-caption text-[var(--color-ink-muted)]">
        Each cell re-solves the same discounted cash flow backwards with a different discount rate (rows)
        and growth-forever rate after year {dcf.horizon_years} (columns). The outlined cell is the default
        used above.
      </p>
      <div className="overflow-x-auto">
        <table className="border-separate border-spacing-[2px] text-caption sm:border-spacing-[3px]">
          <thead>
            <tr>
              <th />
              <th
                colSpan={growths.length}
                className="pb-0 text-left text-[11px] font-medium text-[var(--color-ink-muted)]"
              >
                Growth forever after year {dcf.horizon_years} →
              </th>
            </tr>
            <tr>
              {/* 10px on phones: in monospace "Discount" cannot wrap narrower, and at 11px
                  this column alone pushed the grid 1px past a 360px screen. */}
              <th className="w-10 px-0.5 text-right align-bottom text-[10px] leading-tight sm:text-[11px] font-medium text-[var(--color-ink-muted)] sm:w-auto sm:whitespace-nowrap">
                Discount rate ↓
              </th>
              {growths.map((t) => (
                <th key={t} className="px-0.5 py-1 text-center text-[11px] font-medium text-[var(--color-ink-faint)]">
                  {pct(t)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rates.map((r) => (
              <tr key={r}>
                <th className="px-0.5 text-right text-[11px] font-medium text-[var(--color-ink-faint)]">
                  {pct(r, 0)}
                </th>
                {growths.map((t) => {
                  const cell = find(r, t);
                  const g = cell?.implied_growth ?? null;
                  const isBase = sameRate(r, dcf.discount_rate) && sameRate(t, dcf.terminal_growth);
                  const met = g !== null && longRun !== null && g <= longRun;
                  // Capped at 58% so the cell's text stays readable in both themes.
                  const strength = g === null || hi === lo ? 8 : 8 + (50 * (g - lo)) / (hi - lo);
                  return (
                    <td
                      key={t}
                      title={g === null ? (cell?.reason ?? "no answer") : undefined}
                      className={`h-8 min-w-[40px] rounded-[2px] px-0.5 text-center tabular-nums text-[var(--color-ink)] sm:h-[34px] sm:w-[74px] ${
                        isBase ? "font-bold outline-2 -outline-offset-2 outline-[var(--color-ink)]" : ""
                      } ${met ? "shadow-[inset_0_-3px_0_var(--color-signal-pass)]" : ""}`}
                      style={{
                        background: `color-mix(in srgb, var(--color-brand-500) ${strength.toFixed(1)}%, transparent)`,
                      }}
                    >
                      {g === null ? "—" : `${g < 0 ? "−" : ""}${pct(g)}`}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-x-[18px] gap-y-1 text-caption text-[var(--color-ink-muted)]">
        <span>stronger colour = the price needs more growth</span>
        {longRun !== null ? (
          <span>
            <span className="mr-1 inline-block w-3.5 border-b-[3px] border-[var(--color-signal-pass)] align-middle" />
            needs no more than {shortName(companyName)}&apos;s long-run pace ({pct(longRun)}/yr)
          </span>
        ) : null}
        <span>
          □ default: {pct(dcf.discount_rate, 0)} / {pct(dcf.terminal_growth)}
        </span>
      </div>
    </div>
  );
}

/** The assumptions that produced the figure. Without these the number means
 *  nothing, so they are visible without interaction. */
function Assumptions({ dcf }: { dcf: ReverseDcf }) {
  const items: { label: string; termId: TermId; value: string }[] = [
    { label: "Discount rate", termId: "discount-rate", value: formatRate(dcf.discount_rate, 0) },
    { label: "Terminal growth", termId: "terminal-growth", value: formatRate(dcf.terminal_growth) },
    { label: "Horizon", termId: "reverse-dcf-horizon", value: `${dcf.horizon_years} years` },
  ];
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-1 border-t border-[var(--color-border)] pt-3">
      {items.map((it) => (
        <div key={it.label} className="flex items-baseline gap-1.5">
          {/* dt is the whole Term (label ends the element, nothing trailing
              inside it) so the definition panel can expand without pushing
              the dd value onto a new line — they are separate flex items. */}
          <dt className="text-caption text-[var(--color-ink-faint)]">
            <Term id={it.termId}>{it.label}</Term>
          </dt>
          <dd className="font-mono text-caption font-medium tabular-nums text-[var(--color-ink-muted)]">
            {it.value}
          </dd>
        </div>
      ))}
      <div className="flex items-baseline gap-1.5">
        <dt className="text-caption text-[var(--color-ink-faint)]">Spec</dt>
        <dd className="font-mono text-caption text-[var(--color-ink-faint)]">{dcf.spec_version}</dd>
      </div>
    </dl>
  );
}

/** Every operand, so enterprise value and free cash flow can be recomputed from
 *  the page rather than taken on trust (risk-assessment finding 3.5). Inside the
 *  analyst accordion because it is verification detail, not the headline. */
function Operands({
  operands,
  cik,
  fiscalYear,
}: {
  operands: ReverseDcfOperand[];
  cik?: string;
  fiscalYear: number;
}) {
  return (
    // Already inside the analyst accordion (Ops 9), so not collapsed a second time.
    <div className="border-t border-[var(--color-border)] pt-3">
      <h4 className="text-caption text-[var(--color-ink-muted)]">Inputs ({operands.length})</h4>
      <ul className="mt-2 space-y-1.5">
        {operands.map((op) => {
          const termId = OPERAND_TERM[op.name];
          return (
          <li key={op.name} className="flex flex-wrap items-center gap-2 text-caption">
            <span className="w-40 flex-shrink-0 text-[var(--color-ink-muted)]">
              {termId ? <Term id={termId}>{labelFor(op.name)}</Term> : labelFor(op.name)}
            </span>
            <span className="font-medium tabular-nums text-[var(--color-ink)]">
              {compactAmount(op.value)}
              {op.unit ? <span className="ml-1 text-[var(--color-ink-faint)]">{op.unit}</span> : null}
            </span>
            {/* A filed figure gets a citation; a computed one gets its derivation
                and NO accession, so the two can never be confused (AD-19). */}
            {op.accession_number ? (
              cik ? (
                <CitationChip
                  cik={cik}
                  accessionNumber={op.accession_number}
                  canonicalConcept={op.name}
                  fiscalYear={fiscalYear}
                  derivation={null}
                />
              ) : (
                // Without a cik the chip cannot build its EDGAR link, but the
                // operand IS filed and saying so beats rendering nothing —
                // silent loss of provenance is the worse failure.
                <span className="text-[var(--color-ink-faint)]">as filed, FY{fiscalYear}</span>
              )
            ) : op.derived_from && op.derived_from.length > 0 ? (
              <span className="text-[var(--color-ink-faint)]">
                computed from {joinList(op.derived_from.map(inlineLabel))}
              </span>
            ) : op.source ? (
              <span className="text-[var(--color-ink-faint)]">
                {op.source}
                {op.observed_on ? `, ${op.observed_on}` : ""}
              </span>
            ) : null}
            {/* The displayed price is the CONVERTED one — CP files in CAD but is
                quoted in USD — so without the rate a reader checking it against
                the exchange sees a mismatch and no explanation. Recomputability
                is the whole point of this list. */}
            {op.conversion_rate ? (
              <span className="text-[var(--color-ink-faint)]">
                converted at {op.conversion_rate}
                {op.conversion_rate_source ? ` (${op.conversion_rate_source}` : ""}
                {op.conversion_rate_source && op.conversion_rate_date
                  ? `, ${op.conversion_rate_date})`
                  : op.conversion_rate_source
                    ? ")"
                    : ""}
              </span>
            ) : null}
          </li>
          );
        })}
      </ul>
    </div>
  );
}

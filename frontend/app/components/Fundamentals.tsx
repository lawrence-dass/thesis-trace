// Fundamentals: "out of every $1 of revenue" (Ops 19, #204; replaces Story 10.4's
// waterfall). Canonical facts only, and no ThesisTrace judgment, so there is no
// `attribution` field (AD-8).
//
// THE CENTS ARE THE API'S. Each part's `cents` is a decimal string the backend
// computed so the parts sum to exactly 100.0 (D-19-1). The page prints that string
// and sizes the bar segment from it, and does no arithmetic on figures, so the
// label and the width cannot disagree.

import { type Breakdown, FundamentalsBreakdown } from "./FundamentalsBreakdown";
import { Card } from "./ui/Card";
import { CitationChip } from "./ui/CitationChip";
import { compactAmount } from "./ui/format";
import { Term } from "./ui/Term";
import type { TermId } from "./ui/termDefinitions";

export type Provenance = {
  accession_number: string;
  canonical_concept: string;
  fiscal_year: number;
  derivation?: string | null;
};

export type FundamentalsFigure = {
  value: number | null;
  provenance: Provenance | null;
  reason: string | null;
  as_of: string | null;
  source: string | null;
};

export type WaterfallStage = "revenue" | "cost_of_revenue" | "gross_profit" | "other" | "earnings";

/** Still served (D-19-4); the page reads only an absent stage's reason from it. */
export type WaterfallBar = {
  stage: WaterfallStage;
  bar_type: "total" | "decrease";
  figure: FundamentalsFigure;
};

export type PerDollarStage = "cost_of_revenue" | "other" | "earnings";

export type PerDollarPart = {
  stage: PerDollarStage;
  /** Cents of each revenue dollar, one decimal place: "38.4", "-10.0". */
  cents: string;
  figure: FundamentalsFigure;
};

export type PerDollar = {
  parts: PerDollarPart[];
  /** False when a part is zero or negative: no bar, `bar_reason` instead. */
  bar: boolean;
  bar_reason: string | null;
};

export type Fundamentals = {
  fiscal_year: number;
  revenue: FundamentalsFigure;
  earnings: FundamentalsFigure;
  market_value: FundamentalsFigure;
  waterfall: WaterfallBar[];
  /** Optional: an `/overview` cached from before Ops 19 has none, and the API sends
   *  null when there is no honest split (D-19-5). The card then shows no bar. */
  per_dollar?: PerDollar | null;
  /** Ops 20. Optional for the same stale-cache reason: no disclosure without it. */
  breakdown?: Breakdown | null;
};

const PART_STYLE: Record<PerDollarStage, { fill: string; text: string }> = {
  // WCAG AA for the label on each fill, both themes (Ops 19, computed): cost
  // 4.71 dark / 4.95 light, other 8.16 / 14.17, earnings 7.23 / 4.67.
  cost_of_revenue: { fill: "var(--color-ink-faint)", text: "var(--color-surface)" },
  other: { fill: "var(--color-brand-100)", text: "var(--color-ink)" },
  earnings: { fill: "var(--color-brand-500)", text: "var(--color-surface)" },
};

const OTHER_FROM_REVENUE = "fundamentals_v1.other_from_revenue_minus_earnings";

function otherTermId(part: PerDollarPart): TermId {
  return part.figure.provenance?.derivation === OTHER_FROM_REVENUE
    ? "running-the-business-from-revenue"
    : "running-the-business-from-gross-profit";
}

/** Plain text for one part, used in the bar's accessible name. */
function partName(stage: PerDollarStage, lost: boolean): string {
  if (stage === "cost_of_revenue") return "cost of making what it sold";
  if (stage === "other") return "running the business, interest and tax";
  return lost ? "lost" : "kept as earnings";
}

/** "-10.0" → "10.0", for the "it lost N¢" sentence. Text only, no arithmetic. */
function unsigned(cents: string): string {
  return cents.startsWith("-") ? cents.slice(1) : cents;
}

function Chip({ figure, cik }: { figure: FundamentalsFigure; cik?: string }) {
  if (!cik || !figure.provenance) return null;
  return (
    <CitationChip
      cik={cik}
      accessionNumber={figure.provenance.accession_number}
      canonicalConcept={figure.provenance.canonical_concept}
      fiscalYear={figure.provenance.fiscal_year}
      derivation={figure.provenance.derivation ?? null}
    />
  );
}

function StatTile({ label, figure, cik }: { label: string; figure: FundamentalsFigure; cik?: string }) {
  return (
    <div className="space-y-1">
      <div className="text-caption font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-ink-faint)]">
        {label}
      </div>
      {figure.value !== null ? (
        <>
          <div className="font-mono text-title font-semibold tabular-nums text-[var(--color-ink)]">
            {compactAmount(figure.value)}
          </div>
          {figure.provenance && cik ? (
            <Chip figure={figure} cik={cik} />
          ) : figure.as_of ? (
            <p className="text-caption text-[var(--color-ink-faint)]">
              As of {figure.as_of}
              {figure.source ? ` · ${figure.source}` : ""}
            </p>
          ) : null}
        </>
      ) : (
        <p className="text-label text-[var(--color-ink-faint)]">{figure.reason ?? "Not available"}</p>
      )}
    </div>
  );
}

function PerDollarBar({ parts, lost }: { parts: PerDollarPart[]; lost: boolean }) {
  const label = `Of each dollar of revenue: ${parts
    .map((p) => `${p.cents} cents ${partName(p.stage, lost)}`)
    .join(", ")}`;
  return (
    // role="img" is safe here, unlike the old SVG: the bar holds no links, and the
    // chips live in the legend below.
    <div
      role="img"
      aria-label={label}
      data-testid="per-dollar-bar"
      className="flex h-11 overflow-hidden rounded border border-[var(--color-border)]"
    >
      {parts
        // A part whose cents round to 0.0 has no width (AD-16); its row still shows.
        .filter((p) => p.cents !== "0.0")
        .map((p) => (
          <div
            key={p.stage}
            data-stage={p.stage}
            style={{ width: `${p.cents}%`, background: PART_STYLE[p.stage].fill, color: PART_STYLE[p.stage].text }}
            // A container query hides the label when the segment is narrower than
            // the label (CCJ's 11.0¢ at phone width): pure CSS, no measuring and no
            // arithmetic on the figure. The legend and aria-label still give it.
            className="@container flex items-center justify-center overflow-hidden whitespace-nowrap font-mono text-label font-semibold tabular-nums"
          >
            <span className="@max-[3rem]:invisible">{p.cents}¢</span>
          </div>
        ))}
    </div>
  );
}

function LegendRow({
  swatch,
  name,
  figure,
  cents,
  cik,
  total = false,
}: {
  swatch: string | null;
  name: React.ReactNode;
  figure: FundamentalsFigure;
  cents: string;
  cik?: string;
  total?: boolean;
}) {
  const rule = total ? "border-t border-[var(--color-border)] pt-2" : "";
  return (
    <div className={`col-span-4 grid grid-cols-subgrid items-baseline ${rule}`} data-testid="legend-row">
      {/* Top-aligned, so an open Term definition doesn't pull the swatch down. */}
      <span aria-hidden className="mt-1 h-3 w-3 self-start rounded-sm" style={swatch ? { background: swatch } : undefined} />
      <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1 text-label text-[var(--color-ink)]">
        {name}
        <Chip figure={figure} cik={cik} />
      </span>
      <span className="text-right font-mono text-label tabular-nums text-[var(--color-ink-muted)]">
        {figure.value !== null ? compactAmount(figure.value) : ""}
      </span>
      <span className="text-right font-mono text-label tabular-nums text-[var(--color-ink)]">{cents}</span>
    </div>
  );
}

function PerDollarView({
  data,
  perDollar,
  companyName,
  cik,
}: {
  data: Fundamentals;
  perDollar: PerDollar;
  companyName: string;
  cik?: string;
}) {
  const earnings = perDollar.parts.find((p) => p.stage === "earnings");
  // Rounding can allocate 0.0 cents to a small loss. Choose words from the
  // served amount's sign; continue printing the served cents without arithmetic.
  const lost = earnings !== undefined && earnings.figure.value !== null && earnings.figure.value < 0;

  return (
    <div className="space-y-3">
      {earnings ? (
        <p className="text-body leading-relaxed text-[var(--color-ink)]" data-testid="per-dollar-sentence">
          Out of every <b>$1.00</b> {companyName} brought in, it{" "}
          {lost ? (
            <>
              lost <b>{unsigned(earnings.cents)}¢</b>.
            </>
          ) : (
            <>
              kept <b>{earnings.cents}¢</b> as earnings.
            </>
          )}
        </p>
      ) : null}

      {perDollar.bar ? (
        <PerDollarBar parts={perDollar.parts} lost={lost} />
      ) : (
        <p className="text-caption leading-relaxed text-[var(--color-ink-faint)]" data-testid="per-dollar-bar-reason">
          {perDollar.bar_reason}
        </p>
      )}
      {/* minmax(0,1fr): the name column shrinks and wraps at phone width rather than
          pushing the amount and cents out of the card. */}
      <div className="grid grid-cols-[0.75rem_minmax(0,1fr)_auto_auto] gap-x-3 gap-y-2">
        {perDollar.parts.map((p) => (
          <LegendRow
            key={p.stage}
            swatch={PART_STYLE[p.stage].fill}
            name={
              p.stage === "cost_of_revenue" ? (
                "Cost of making what it sold"
              ) : p.stage === "other" ? (
                <Term id={otherTermId(p)}>Running the business, interest &amp; tax</Term>
              ) : lost ? (
                "Lost"
              ) : (
                "Kept as earnings"
              )
            }
            figure={p.figure}
            cents={`${p.cents}¢`}
            cik={cik}
          />
        ))}
        <LegendRow swatch={null} name="Revenue" figure={data.revenue} cents="$1.00" cik={cik} total />
      </div>
    </div>
  );
}

export function FundamentalsCard({
  data,
  cik,
  companyName,
}: {
  data: Fundamentals | null | undefined;
  cik?: string;
  companyName?: string;
}) {
  if (!data) return null;
  const perDollar = data.per_dollar ?? null;
  const breakdown = data.breakdown ? <FundamentalsBreakdown data={data.breakdown} cik={cik} /> : null;
  const absentCost = data.waterfall.find((b) => b.stage === "cost_of_revenue" && b.figure.value === null);
  const costReason = absentCost?.figure.reason ? (
    <p className="text-caption leading-relaxed text-[var(--color-ink-faint)]">{absentCost.figure.reason}</p>
  ) : null;

  return (
    <Card className="space-y-4">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-ink)]">
          Fundamentals
        </h3>
        <span className="text-caption text-[var(--color-ink-faint)]">FY{data.fiscal_year}</span>
      </div>

      {perDollar ? (
        <>
          <PerDollarView data={data} perDollar={perDollar} companyName={companyName ?? "The company"} cik={cik} />
          {costReason}
          {breakdown}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatTile label="Market value" figure={data.market_value} cik={cik} />
          </div>
          <p className="border-t border-[var(--color-border)] pt-2 text-caption leading-relaxed text-[var(--color-ink-faint)]">
            Cents are each figure ÷ revenue, computed by ThesisTrace from the filed figures (one decimal, so
            they sum to $1.00).
          </p>
        </>
      ) : (
        // No split to show (a stale cached response, or D-19-5): the filed figures
        // alone, never cents computed here.
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatTile label="Revenue" figure={data.revenue} cik={cik} />
            <StatTile label="Earnings" figure={data.earnings} cik={cik} />
          </div>
          {costReason}
          {breakdown}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatTile label="Market value" figure={data.market_value} cik={cik} />
          </div>
        </>
      )}
    </Card>
  );
}

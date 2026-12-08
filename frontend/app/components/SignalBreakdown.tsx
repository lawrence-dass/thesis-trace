// The expanded model card's breakdown (Ops 14, mockup C). Two layouts, chosen by the
// API's `signal_kind` (Ops 13), never by the model name:
//
// - condition (Piotroski, Sloan): each signal is a test, met or not. Result, Condition,
//   Sources, and for a multi-condition model a "N of M met" footer.
// - component (Altman, Beneish): each signal is a term of a formula. Input × Weight =
//   Adds, with the score as the total. No status badge: a component is never "passed",
//   the claim Ops 12 took out of the sentence.
//
// Every number is a display string the API built from stored Decimals (Ops 11, 13); this
// file formats no float and does no arithmetic (AD-1, AD-8). The one exception prints a
// stored `value` exactly as it arrives, as the page always has: Sloan's single ratio.
//
// A component with no arithmetic strings (a run written before Ops 13, or any run until
// `make rescore` has run in production) shows dashes, never its `value`: what `value` means
// differs by model (Altman's weighted term, Beneish's raw index), and printing Beneish's
// index under "Adds" would be a wrong figure (Codex round 1 of #178, F1).
//
// Sources (Ops 17): both tables cite each signal's filing facts, and a component also
// its market data (the Tiingo close, and the Bank of Canada rate that converted it). The
// arithmetic table shows the column only when the API sends `market_sources`, which
// every API since Ops 17 does, even when empty. Vercel ships on merge, ahead of Render:
// an older API's page stays exactly the four-column table Ops 14 drew, rather than a
// Sources column of dashes the API never had the data to fill.
import type { ReactNode } from "react";
import conceptLabels from "../lib/conceptLabels.json";
import signalLabels from "../lib/signalLabels.json";
import { Badge, signalVariant } from "./ui/Badge";
import { unavailableText, type ScoreRange, type SignalCoverage } from "./ui/scoreFormat";
import { CitationChip } from "./ui/CitationChip";
import { MarketSourceChip, type MarketSourceData } from "./ui/MarketSourceChip";
import { Term } from "./ui/Term";
import { TERM_DEFINITIONS, type TermId } from "./ui/termDefinitions";

export type BreakdownProvenance = {
  accession_number: string;
  canonical_concept: string;
  fiscal_year: number;
  derivation?: string | null;
};

export type BreakdownSignal = {
  signal_key: string;
  status: string;
  value: number | null;
  provenance: BreakdownProvenance[];
  /** Absent only from an API older than Ops 17 (see the header comment). */
  market_sources?: MarketSourceData[];
  input_display?: string | null;
  weight_display?: string | null;
  contribution_display?: string | null;
};

export type BreakdownLens = {
  model: string;
  aggregate_value: number | null;
  display_value?: string | null;
  /** An incomplete Piotroski year's possible scores (Ops 37); null otherwise. */
  score_range?: ScoreRange | null;
  signal_coverage?: SignalCoverage | null;
  signals: BreakdownSignal[];
  /** Absent only while an API older than Ops 13 is deployed: read as "component",
   *  the neutral layout, so nothing is ever claimed to be met by default. */
  signal_kind?: "condition" | "component";
  constant_display?: string | null;
};

const SIGNAL_LABEL: Record<string, string> = signalLabels;
export const CONCEPT_LABEL: Record<string, string> = conceptLabels;

const INPUT_HEADING: Record<string, string> = { altman: "Input ratio", beneish: "Index" };
const RESULT_TEXT: Record<string, string> = { pass: "Met", fail: "Not met", insufficient_data: "No data" };
const DASH = "—";

function isTermId(key: string): key is TermId {
  return Object.prototype.hasOwnProperty.call(TERM_DEFINITIONS, key);
}

/** A signal's label, `Term`-linked where a definition exists. Shared with WhatChanged (Ops 15). */
export function SignalName({ signalKey }: { signalKey: string }) {
  const label = SIGNAL_LABEL[signalKey] ?? signalKey;
  return isTermId(signalKey) ? <Term id={signalKey}>{label}</Term> : <>{label}</>;
}

/** The column name, shown inside each cell only while the table is stacked. */
function StackLabel({ children }: { children: string }) {
  return <span className="mr-2 text-[var(--color-ink-faint)] @3xl:hidden">{children}</span>;
}

// Stacked or table follows the CARD's width, not the viewport's (Ops 29, D-29-1). The
// component table needs ~725 px (Component, Input, Weight, Adds, and a 260 px source
// chip), and at a 768 px viewport its card is only 678 px wide, so no viewport breakpoint
// fits it without guessing the page's padding. `@3xl` is 48 rem (768 px) of card. The
// scroll wrapper is a fallback only: a future, longer source label scrolls inside the
// card rather than the page. The container is this div, never the table: an inline-size
// container cannot size itself from its contents.
function Fit({ children }: { children: ReactNode }) {
  return (
    <div className="@container" data-breakdown-container>
      <div className="overflow-x-auto">{children}</div>
    </div>
  );
}

const TABLE = "w-full border-collapse text-sm";
const HEAD = "hidden @3xl:table-header-group";
const TH =
  "border-b border-[var(--color-border)] px-2 py-1.5 text-left text-[0.6875rem] font-medium uppercase tracking-[var(--tracking-label)] text-[var(--color-ink-faint)]";
const TH_NUM = `${TH} text-right`;
const ROW = "block border-b border-[var(--color-border)] py-2 last:border-0 @3xl:table-row @3xl:py-0";
const TD = "block px-0 py-0.5 @3xl:table-cell @3xl:px-2 @3xl:py-2 @3xl:align-middle";
const TD_NUM = `${TD} font-mono tabular-nums text-[var(--color-ink-muted)] @3xl:text-right`;
const FOOT = "block border-t border-[var(--color-border-strong)] pt-2 @3xl:table-row";

/** A signal's sources: filing chips (linked to EDGAR), then market-data chips. */
function SourcesCell({ signal, cik }: { signal: BreakdownSignal; cik?: string }) {
  const filings = cik ? signal.provenance : [];
  const market = signal.market_sources ?? [];
  return (
    <td className={TD} data-cell="sources">
      <StackLabel>Sources</StackLabel>
      {filings.length + market.length > 0 ? (
        <span className="flex flex-wrap gap-1">
          {filings.map((p, i) => (
            <CitationChip
              key={`f${i}`}
              cik={cik as string}
              accessionNumber={p.accession_number}
              canonicalConcept={p.canonical_concept}
              label={CONCEPT_LABEL[p.canonical_concept]}
              fiscalYear={p.fiscal_year}
              derivation={p.derivation ?? null}
            />
          ))}
          {market.map((m, i) => (
            <MarketSourceChip key={`m${i}`} source={m} />
          ))}
        </span>
      ) : (
        <span className="text-[var(--color-ink-faint)]">{DASH}</span>
      )}
    </td>
  );
}

function ConditionTable({ lens, cik }: { lens: BreakdownLens; cik?: string }) {
  const coverage = lens.signal_coverage ?? lens.score_range;
  const met = coverage?.passed ?? lens.signals.filter((s) => s.status === "pass").length;
  // Earlier cached API responses include the rows even when they lack coverage counts.
  const allUnavailable = coverage
    ? coverage.unavailable === lens.signals.length
    : lens.signals.every((signal) => signal.status === "insufficient_data");
  return (
    <Fit>
    <table className={TABLE} data-breakdown="condition">
      <thead className={HEAD}>
        <tr>
          <th className={TH}>Result</th>
          <th className={TH}>Condition</th>
          <th className={TH}>Sources</th>
        </tr>
      </thead>
      <tbody className="block @3xl:table-row-group">
        {lens.signals.map((s) => (
          <tr key={s.signal_key} className={ROW} data-signal={s.signal_key}>
            <td className={TD} data-cell="result">
              <StackLabel>Result</StackLabel>
              <Badge variant={signalVariant(s.status)}>{RESULT_TEXT[s.status] ?? s.status}</Badge>
            </td>
            <td className={`${TD} font-medium text-[var(--color-ink)]`} data-cell="condition">
              <StackLabel>Condition</StackLabel>
              <SignalName signalKey={s.signal_key} />
              {s.value !== null ? (
                <span className="ml-2 font-mono font-normal tabular-nums text-[var(--color-ink-muted)]" data-value>
                  {s.value}
                </span>
              ) : null}
            </td>
            <SourcesCell signal={s} cik={cik} />
          </tr>
        ))}
      </tbody>
      {lens.signals.length > 1 ? (
        <tfoot className="block @3xl:table-footer-group">
          <tr className={FOOT}>
            <td className={`${TD} font-medium text-[var(--color-ink)]`} colSpan={3} data-footer>
              {allUnavailable
                ? `Insufficient data · ${unavailableText({ unavailable: lens.signals.length })}`
                : `${met} of ${lens.signals.length} met${coverage?.unavailable ? `, ${unavailableText(coverage)}` : ""}`}
            </td>
          </tr>
        </tfoot>
      ) : null}
    </table>
    </Fit>
  );
}

function ArithmeticTable({ lens, cik }: { lens: BreakdownLens; cik?: string }) {
  const inputHeading = INPUT_HEADING[lens.model] ?? "Input";
  // The field's PRESENCE, not its contents: see the header comment.
  const withSources = lens.signals.some((s) => s.market_sources !== undefined);
  // Computed, but its breakdown was never stored (see the header comment).
  const unbroken = lens.signals.some((s) => s.status !== "insufficient_data" && s.contribution_display == null);
  return (
    <>
    <Fit>
    <table className={TABLE} data-breakdown="component">
      <thead className={HEAD}>
        <tr>
          <th className={TH}>Component</th>
          <th className={TH_NUM}>{inputHeading}</th>
          <th className={TH_NUM}>× Weight</th>
          <th className={TH_NUM}>= Adds</th>
          {withSources ? <th className={TH}>Sources</th> : null}
        </tr>
      </thead>
      <tbody className="block @3xl:table-row-group">
        {lens.signals.map((s) => {
          const missing = s.status === "insufficient_data";
          return (
            <tr key={s.signal_key} className={ROW} data-signal={s.signal_key}>
              {/* One line as a table: with the Sources column (Ops 17) a long name like
                  "Market Value of Equity" wrapped, and its Term button centred the lines. */}
              <td className={`${TD} font-medium text-[var(--color-ink)] @3xl:whitespace-nowrap`} data-cell="component">
                <SignalName signalKey={s.signal_key} />
                {missing ? <span className="sr-only"> (insufficient data)</span> : null}
              </td>
              <td className={TD_NUM} data-cell="input">
                <StackLabel>{inputHeading}</StackLabel>
                {s.input_display ?? DASH}
              </td>
              <td className={TD_NUM} data-cell="weight">
                <StackLabel>× Weight</StackLabel>
                {s.weight_display ?? DASH}
              </td>
              <td className={TD_NUM} data-cell="adds">
                <StackLabel>= Adds</StackLabel>
                {s.contribution_display ?? DASH}
              </td>
              {withSources ? <SourcesCell signal={s} cik={cik} /> : null}
            </tr>
          );
        })}
        {lens.constant_display ? (
          <tr className={ROW} data-signal="constant">
            <td className={`${TD} text-[var(--color-ink-muted)]`}>Constant</td>
            <td className={`${TD_NUM} hidden @3xl:table-cell`} />
            <td className={`${TD_NUM} hidden @3xl:table-cell`} />
            <td className={TD_NUM} data-cell="adds">
              <StackLabel>= Adds</StackLabel>
              {lens.constant_display}
            </td>
            {withSources ? <td className={`${TD} hidden @3xl:table-cell`} /> : null}
          </tr>
        ) : null}
      </tbody>
      <tfoot className="block @3xl:table-footer-group">
        <tr className={FOOT}>
          <td className={`${TD} font-medium text-[var(--color-ink)]`}>Score</td>
          <td className={`${TD} hidden @3xl:table-cell`} colSpan={2} />
          <td className={`${TD_NUM} font-semibold text-[var(--color-ink)]`} data-footer>
            {lens.aggregate_value === null ? "Insufficient data" : (lens.display_value ?? DASH)}
          </td>
          {withSources ? <td className={`${TD} hidden @3xl:table-cell`} /> : null}
        </tr>
      </tfoot>
    </table>
    </Fit>
    {unbroken ? (
      <p className="text-xs text-[var(--color-ink-faint)]" data-unbroken-note>
        The breakdown of this score was not stored when it was computed, so its parts are not shown.
      </p>
    ) : null}
    </>
  );
}

export function SignalBreakdown({ lens, cik }: { lens: BreakdownLens; cik?: string }) {
  return lens.signal_kind === "condition" ? <ConditionTable lens={lens} cik={cik} /> : <ArithmeticTable lens={lens} cik={cik} />;
}

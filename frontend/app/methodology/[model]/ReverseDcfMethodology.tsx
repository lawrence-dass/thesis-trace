// The reverse DCF's own methodology sections (Ops 10, mockup B).
//
// reverse_dcf_v2.yaml promises that each `rationale` "is rendered verbatim on
// /methodology". This component is where that promise is kept: every rationale,
// the authorship statement, the caveats and the attribution come straight off the
// payload. The only text authored here is headings, row labels and the "our choice"
// cells, and those are built from published fields alone (AD-8).

import { CASH_FLOW_PROXY_NOTE } from "../../components/reverseDcfCard";
import { Card } from "../../components/ui/Card";

type Assumption = { id?: string; rationale?: string } & Record<string, unknown>;
type Caveat = { id: string; applies_when: string; rationale: string };
type Expression = { expression: string; operands?: string[] };

export type ReverseDcfMethodologyPayload = {
  description?: string;
  inputs?: string[];
  assumptions?: Record<string, Assumption>;
  solver?: { method?: string; lower_bound?: string; upper_bound?: string };
  enterprise_value?: Expression;
  free_cash_flow?: Expression;
  caveats?: Caveat[];
  comparison?: { rationale?: string };
  authorship?: { statement?: string; is_published_academic_model?: boolean };
  attribution?: string;
};

/** YAML folded scalars arrive with a trailing newline and wrapped spacing. */
export function collapse(text: string | undefined): string {
  return (text ?? "").split(/\s+/).filter(Boolean).join(" ");
}

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;

/**
 * A spec constant such as "0.025" as "2.5%". These are declared settings, not
 * computed figures, so formatting them on read is presentation (AD-1 not engaged).
 *
 * Exact: the decimal point is moved two places as a STRING operation, so no digit
 * is lost to float error or a rounding cap ("0.000000001" is 0.0000001%, not 0%).
 * Anything that is not a plain decimal, including "" and " ", returns null: the
 * caller shows nothing rather than inventing a setting (Ops 10 Codex review).
 */
export function percent(decimal: string, signed = false): string | null {
  const match = DECIMAL.exec(decimal);
  if (!match) return null;
  const [, sign, whole, fraction = ""] = match;
  const padded = fraction.padEnd(2, "0");
  const integerPart = (whole + padded.slice(0, 2)).replace(/^0+(?=\d)/, "");
  const fractionPart = padded.slice(2).replace(/0+$/, "");
  const magnitude = `${integerPart}${fractionPart ? `.${fractionPart}` : ""}%`;
  if (/^0+$/.test(whole + fraction)) return "0%";
  if (sign) return `−${magnitude}`;
  return signed ? `+${magnitude}` : magnitude;
}

const AXIS_LABELS: Record<string, string> = {
  discount_rate: "Discount rate",
  terminal_growth: "Long-run growth",
};

type Row = { label: string; choice: React.ReactNode };

// Known assumptions get a plain label and a choice built from their own fields. An
// unknown key still renders (AC 4): a new spec assumption must never vanish here.
function describeAssumption(key: string, a: Assumption): Row {
  switch (key) {
    case "forecast_horizon":
      return { label: "Forecast horizon", choice: typeof a.years === "number" ? `${a.years} years` : null };
    case "terminal_value_method": {
      const growth = typeof a.default_terminal_growth === "string" ? percent(a.default_terminal_growth) : null;
      return { label: "After year five", choice: growth ? `Grows forever at ${growth}` : null };
    }
    case "discount_rate": {
      const rate = typeof a.default === "string" ? percent(a.default) : null;
      return {
        label: "Discount rate",
        choice: (
          <>
            {rate ? `${rate}, your setting` : "Your setting"}
            {a.default_origin === "convention_not_computed" ? (
              <>
                <br />
                <JudgmentBadge>Convention</JudgmentBadge>
              </>
            ) : null}
          </>
        ),
      };
    }
    case "solve_target":
      return { label: "What it solves for", choice: "Revenue growth, cash margin held" };
    case "sensitivity_axes":
      return {
        label: "The range shown",
        choice: Array.isArray(a.axes)
          ? a.axes.map((axis) => AXIS_LABELS[String(axis)] ?? String(axis)).join(" × ")
          : null,
      };
    default:
      return { label: key, choice: null };
  }
}

function JudgmentBadge({ children }: { children: React.ReactNode }) {
  return (
    <span className="mt-1 inline-block rounded-[var(--radius-control)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-[var(--color-signal-caveat)]">
      {children}
    </span>
  );
}

function SectionHeading({ children }: { children: React.ReactNode }) {
  return (
    <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">{children}</h2>
  );
}

const prose = "text-sm leading-relaxed text-[var(--color-ink-muted)]";

export function ReverseDcfMethodology({ m }: { m: ReverseDcfMethodologyPayload }) {
  const assumptions = Object.entries(m.assumptions ?? {});
  const lowerBound = m.solver?.lower_bound ? percent(m.solver.lower_bound, true) : null;
  const upperBound = m.solver?.upper_bound ? percent(m.solver.upper_bound, true) : null;

  return (
    <>
      <Card className="space-y-3">
        <p className={prose}>{collapse(m.description)}</p>
        {m.attribution ? (
          <p className={`border-l-[3px] border-[var(--color-ink)] pl-3 ${prose}`}>
            <span className="font-semibold text-[var(--color-ink)]">Not a valuation. </span>
            {collapse(m.attribution)}
          </p>
        ) : null}
      </Card>

      {m.authorship?.statement ? (
        <section className="space-y-3">
          <SectionHeading>Who chose these assumptions</SectionHeading>
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <JudgmentBadge>Our judgment</JudgmentBadge>
              {m.authorship.is_published_academic_model === false ? (
                <span className="text-xs text-[var(--color-ink-faint)]">Not a published academic model</span>
              ) : null}
            </div>
            <p className={prose}>{collapse(m.authorship.statement)}</p>
          </Card>
        </section>
      ) : null}

      {assumptions.length > 0 ? (
        <section className="space-y-3">
          <SectionHeading>What we assumed, and why</SectionHeading>
          <Card className="p-0">
            {/* Below 640px the rows stack. The headers are then hidden VISUALLY only
                (sr-only, never display:none, which would drop them from the
                accessibility tree), and the explicit roles keep table semantics in
                browsers that discard them once CSS changes a table's display. */}
            <table role="table" className="w-full border-collapse text-sm">
              <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
                <tr
                  role="row"
                  className="border-b border-[var(--color-border)] text-left text-xs uppercase tracking-wide text-[var(--color-ink-faint)]"
                >
                  <th role="columnheader" scope="col" className="px-4 py-2.5 font-semibold">Assumption</th>
                  <th role="columnheader" scope="col" className="px-4 py-2.5 font-semibold">Our choice</th>
                  <th role="columnheader" scope="col" className="px-4 py-2.5 font-semibold">Why</th>
                </tr>
              </thead>
              <tbody role="rowgroup">
                {assumptions.map(([key, a], i) => {
                  const row = describeAssumption(key, a);
                  const last = i === assumptions.length - 1;
                  return (
                    <tr
                      key={key}
                      role="row"
                      data-assumption={key}
                      className={`block py-2 sm:table-row sm:py-0 ${last ? "" : "border-b border-[var(--color-border)]"}`}
                    >
                      <td role="cell" className="block px-4 py-1 align-top text-[var(--color-ink-muted)] sm:table-cell sm:py-3">
                        {row.label}
                      </td>
                      <td role="cell" className="block px-4 py-1 align-top font-semibold text-[var(--color-ink)] sm:table-cell sm:whitespace-nowrap sm:py-3">
                        {row.choice}
                      </td>
                      <td role="cell" className={`block px-4 py-1 align-top sm:table-cell sm:py-3 ${prose}`}>
                        {collapse(a.rationale)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
        </section>
      ) : null}

      {m.comparison?.rationale ? (
        <section className="space-y-3">
          <SectionHeading>What the price is compared against</SectionHeading>
          <Card>
            <p className={prose}>{collapse(m.comparison.rationale)}</p>
          </Card>
        </section>
      ) : null}

      {m.caveats && m.caveats.length > 0 ? (
        <section className="space-y-3">
          <SectionHeading>Read it with care when…</SectionHeading>
          <div className="space-y-3">
            {m.caveats.map((c) => (
              <div
                key={c.id}
                className="rounded-[var(--radius-control)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] px-3.5 py-3 text-sm leading-relaxed text-[var(--color-signal-caveat)]"
              >
                {/* Continues the section heading "Read it with care when…". */}
                <p className="font-semibold">…{collapse(c.applies_when)}</p>
                <p>{collapse(c.rationale)}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-3">
        <SectionHeading>Inputs and arithmetic</SectionHeading>
        <Card className="space-y-3">
          {m.inputs && m.inputs.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {m.inputs.map((i) => (
                <span
                  key={i}
                  className="rounded-[var(--radius-control)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-1.5 font-mono text-xs text-[var(--color-ink-muted)]"
                >
                  {i}
                </span>
              ))}
            </div>
          ) : null}
          {m.enterprise_value ? (
            <p className="break-words font-mono text-sm text-[var(--color-ink-muted)]">
              enterprise_value = {m.enterprise_value.expression}
            </p>
          ) : null}
          {m.free_cash_flow ? (
            <p className="break-words font-mono text-sm text-[var(--color-ink-muted)]">
              free_cash_flow = {m.free_cash_flow.expression}
            </p>
          ) : null}
          {m.free_cash_flow ? (
            <p data-testid="cash-flow-proxy" className="text-sm text-[var(--color-ink-muted)]">
              {CASH_FLOW_PROXY_NOTE} Enterprise value includes what lenders are owed, so it
              strictly pairs with cash flow before interest; this figure is not adjusted for
              that.
            </p>
          ) : null}
          {lowerBound && upperBound ? (
            <p className="text-xs text-[var(--color-ink-faint)]">
              The implied growth is searched for between {lowerBound} and {upperBound} a year.
            </p>
          ) : null}
        </Card>
      </section>
    </>
  );
}

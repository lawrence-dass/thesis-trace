// Methodology page per score (FR-11): formula, inputs, version, cited source.
// Presentation only — renders exactly what the read API returns (AD-8).

import { Card } from "../../components/ui/Card";
import { Term } from "../../components/ui/Term";
import { TERM_DEFINITIONS, type TermId } from "../../components/ui/termDefinitions";
import { ADAPTATION, BENEISH_COEFFICIENTS, BENEISH_CONSTANT, WHY_IT_WORKS, WORKED_EXAMPLE_TICKER } from "./narratives";
import { ReverseDcfMethodology, type ReverseDcfMethodologyPayload } from "./ReverseDcfMethodology";
import { SourceSelection } from "./SourceSelection";

import { apiGet } from "../../lib/api";
import { modelLabel } from "../../lib/modelLabels";
import { scoreText, unavailableText, type ScoreRange } from "../../components/ui/scoreFormat";

// No generateStaticParams here, deliberately: it would mark the route static,
// and the root layout reads the theme cookie, so every request would then fail
// with DYNAMIC_SERVER_USAGE (found rendering this page, 2026-11-24). Its API
// reads are served from the data cache instead — see app/lib/api.ts.

// Every sub-signal key across all four models is wired to Term (Story 11.7) —
// a runtime check because `signal_key` is a string off the wire, not the
// fixed TermId union.
function isTermId(key: string): key is TermId {
  return Object.prototype.hasOwnProperty.call(TERM_DEFINITIONS, key);
}

type OverviewSignal = { signal_key: string; status: string; value: number | null };
type OverviewScore = {
  model: string;
  fiscal_year: number;
  aggregate_value: number | null;
  display_value?: string | null;
  score_range?: ScoreRange | null;
  band_label?: string | null;
  applicability: string;
  caveat_reason: string | null;
  signals: OverviewSignal[];
};
type Overview = {
  state: string;
  ticker?: string;
  name?: string;
  verdict?: { model: string; fiscal_year: number }[];
  scores?: OverviewScore[];
};

type WorkedExample =
  | { status: "ok"; name: string; ticker: string; run: OverviewScore }
  | { status: "unavailable"; ticker: string };

// Never silently drops the whole section (Story 11.9 code review, converged
// finding across three review layers): every early-return here still names
// the ticker so the page can render an explicit "not available" state rather
// than omitting the section with no explanation, matching getMethodology's
// own not_available/unreachable convention below.
async function getWorkedExample(model: string): Promise<WorkedExample | null> {
  const ticker = WORKED_EXAMPLE_TICKER[model];
  if (!ticker) return null;
  const unavailable: WorkedExample = { status: "unavailable", ticker };
  try {
    const overview = await apiGet<Overview>(`/api/companies/${ticker}/overview`);
    if (overview.state !== "ok" || !overview.verdict || !overview.scores) return unavailable;
    const fiscalYear = overview.verdict.find((v) => v.model === model)?.fiscal_year;
    if (fiscalYear === undefined) return unavailable;
    const run = overview.scores.find((s) => s.model === model && s.fiscal_year === fiscalYear);
    if (!run || (run.aggregate_value == null && !run.score_range)) return unavailable;
    return { status: "ok", name: overview.name ?? ticker, ticker, run };
  } catch {
    return unavailable;
  }
}

type Signal = { key: string; description: string };
type Derivation = {
  concept: string;
  rule: string;
  kind: "identity" | "decision";
  expression: string;
  rationale: string;
  only_when: string[];
};
type Methodology = ReverseDcfMethodologyPayload & {
  state: string;
  model?: string;
  formula_version?: string;
  signals?: Signal[];
  source?: string;
  threshold?: Record<string, unknown> | null;
  derivations?: Derivation[];
};

// Primary data: throws when the API is unreachable (app/lib/api.ts); the worked
// example above stays supplementary and still degrades to "unavailable".
async function getMethodology(model: string): Promise<Methodology> {
  return apiGet<Methodology>(`/api/methodology/${model}`);
}

export default async function MethodologyPage({ params }: { params: Promise<{ model: string }> }) {
  const { model } = await params;
  const [m, workedExample] = await Promise.all([getMethodology(model), getWorkedExample(model)]);

  if (m.state !== "ok") {
    return (
      <main className="mx-auto w-full max-w-5xl space-y-3">
        <h1 className="text-2xl font-semibold text-[var(--color-ink)]">{modelLabel(model)}</h1>
        <Card>
          <p className="text-[var(--color-ink-muted)]">
            {m.state === "not_available" ? "No methodology for this model." : "No methodology data."}
          </p>
        </Card>
      </main>
    );
  }

  return (
    <main className="mx-auto w-full max-w-5xl space-y-8">
      <section className="space-y-2">
        <p className="text-sm font-semibold uppercase tracking-wide text-[var(--color-brand-link)]">Methodology</p>
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--color-ink)] sm:text-3xl">{modelLabel(m.model ?? model)}</h1>
        <p className="font-mono text-sm text-[var(--color-ink-faint)]">{m.formula_version}</p>
      </section>

      {m.assumptions ? (
        // The reverse DCF is a ThesisTrace rule, not an academic formula: its payload
        // carries assumptions, caveats and rationales instead of signals (Ops 10).
        <ReverseDcfMethodology m={m} />
      ) : (
        <Card className="space-y-2">
          <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">{m.description}</p>
        </Card>
      )}

      {WHY_IT_WORKS[model] ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
            Why this works
          </h2>
          <Card className="space-y-3 text-sm leading-relaxed text-[var(--color-ink-muted)]">
            {WHY_IT_WORKS[model]}
          </Card>
        </section>
      ) : null}

      {!m.assumptions && m.inputs && m.inputs.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
            Inputs (canonical concepts)
          </h2>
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
        </section>
      ) : null}

      {m.signals && m.signals.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">Signals</h2>
          <Card className="p-0">
            <ul>
              {m.signals.map((s, i) => (
                <li
                  key={s.key}
                  className={`p-4 text-sm ${i !== m.signals!.length - 1 ? "border-b border-[var(--color-border)]" : ""}`}
                >
                  <span className="font-mono font-medium text-[var(--color-ink)]">{s.key}</span>
                  <span className="text-[var(--color-ink-muted)]">: {s.description}</span>
                </li>
              ))}
            </ul>
          </Card>
        </section>
      ) : null}

      {ADAPTATION[model] ? (
        // The report links here at its first mention of the model (Ops 39b).
        <section id="adaptation" className="scroll-mt-20 space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
            {ADAPTATION[model].heading}
          </h2>
          <Card className="space-y-3 text-sm leading-relaxed text-[var(--color-ink-muted)]">
            {ADAPTATION[model].body}
          </Card>
        </section>
      ) : null}

      {m.derivations && m.derivations.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
            Computed inputs
          </h2>
          <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">
            Some filers do not report every input this model needs as a tagged line item. Where that
            happens, ThesisTrace computes the input rather than reading it, and says so here. A
            figure computed this way is never presented as a reported one.
          </p>
          <div className="space-y-3">
            {m.derivations.map((d) => (
              <Card key={d.rule} className="space-y-3">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                  <span className="font-mono text-sm font-medium text-[var(--color-ink)]">
                    {d.concept}
                  </span>
                  <span
                    className={`rounded-[var(--radius-control)] border px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${
                      d.kind === "decision"
                        ? "border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] text-[var(--color-signal-caveat)]"
                        : "border-[var(--color-border)] bg-[var(--color-surface)] text-[var(--color-ink-faint)]"
                    }`}
                  >
                    {d.kind === "decision" ? "Our judgment" : "Accounting identity"}
                  </span>
                </div>

                <p className="font-mono text-sm text-[var(--color-ink-muted)]">
                  {d.concept} = {d.expression}
                </p>

                {d.only_when.length > 0 ? (
                  <p className="text-xs text-[var(--color-ink-faint)]">
                    Applied only when {d.only_when.join("; ")}.
                  </p>
                ) : null}

                <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">
                  {d.rationale}
                </p>
              </Card>
            ))}
          </div>
        </section>
      ) : null}

      <SourceSelection />

      {workedExample ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
            Worked example
            {workedExample.status === "ok" && m.signals && m.signals.length > 0
              ? ` — ${workedExample.name} (${workedExample.ticker}), FY${workedExample.run.fiscal_year}`
              : null}
          </h2>
          {workedExample.status === "ok" && m.signals && m.signals.length > 0 ? (
            <Card className="space-y-3">
              <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">
                Every figure below is {workedExample.ticker}&rsquo;s actual stored value for this fiscal
                year — the same data feeding {workedExample.ticker}&rsquo;s own report, not an
                illustrative example.
              </p>
              {workedExample.run.caveat_reason ? (
                <p className="rounded-[var(--radius-control)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] px-3 py-2 text-xs text-[var(--color-signal-caveat)]">
                  {workedExample.run.caveat_reason}
                </p>
              ) : null}
              <ul className="space-y-1.5 text-sm text-[var(--color-ink-muted)]">
                {renderWorkedExampleRows(model, m.signals, workedExample.run)}
              </ul>
              <p className="border-t border-[var(--color-border)] pt-3 text-sm font-semibold text-[var(--color-ink)]">
                = {workedExample.run.score_range ? scoreText(workedExample.run) : workedExample.run.aggregate_value} — {modelLabel(m.model ?? model)}, as shown on{" "}
                {workedExample.ticker}&rsquo;s report for this year.
              </p>
            </Card>
          ) : (
            <Card>
              <p className="text-sm text-[var(--color-ink-muted)]">
                A live worked example for {workedExample.ticker} is not available right now.
              </p>
            </Card>
          )}
        </section>
      ) : null}

      {m.source ? (
        <p className="text-sm text-[var(--color-ink-muted)]">
          <span className="font-semibold text-[var(--color-ink)]">Source: </span>
          {m.source}
        </p>
      ) : null}
    </main>
  );
}

// Term is always the LAST child passed to a row — see the layout-constraint
// note at the top of narratives.tsx. Every row below puts the description,
// value, and outcome first, with the signal's Term trailing as a labeled
// reference back to its definition.
function signalLabel(key: string) {
  return isTermId(key) ? <Term id={key}>{key}</Term> : <span className="font-mono">{key}</span>;
}

function renderWorkedExampleRows(model: string, methodologySignals: Signal[] | undefined, run: OverviewScore) {
  const byKey = new Map((run.signals ?? []).map((s) => [s.signal_key, s]));
  const signals = methodologySignals ?? [];
  const describe = (key: string) => signals.find((s) => s.key === key)?.description ?? key;

  if (model === "piotroski") {
    const passCount = (run.signals ?? []).filter((s) => s.status === "pass").length;
    return (
      <>
        {signals.map((sig) => {
          const found = byKey.get(sig.key);
          const outcome =
            found?.status === "pass" ? "PASS (+1)" : found?.status === "fail" ? "FAIL (+0)" : "insufficient data";
          return (
            <li key={sig.key}>
              {sig.description} → <span className="font-mono">{outcome}</span> — {signalLabel(sig.key)}
            </li>
          );
        })}
        <li className="pt-1 text-[var(--color-ink)]">
          {run.score_range ? (
            <>{run.score_range.passed} of {signals.length} signals passed · {unavailableText(run.score_range)}.
              {" "}Possible F-Score: {scoreText(run)}{run.band_label ? ` (${run.band_label})` : ""}.</>
          ) : <>{passCount} of {signals.length} signals passed → F_SCORE = {run.aggregate_value}.</>}
        </li>
      </>
    );
  }

  if (model === "altman") {
    // Order comes from the already-fetched methodology payload (the same
    // order altman_v1.yaml declares) rather than a second hardcoded list, so
    // it can't drift from the backend spec.
    return signals.map((sig) => {
      const value = byKey.get(sig.key)?.value;
      return (
        <li key={sig.key}>
          ({describe(sig.key)}) = <span className="font-mono">{value ?? "—"}</span> — {signalLabel(sig.key)}
        </li>
      );
    });
  }

  if (model === "beneish") {
    const rows = signals.map((sig) => {
      const raw = byKey.get(sig.key)?.value;
      const coeff = BENEISH_COEFFICIENTS[sig.key];
      const contribution = raw !== null && raw !== undefined && coeff !== undefined ? raw * coeff : null;
      return (
        <li key={sig.key}>
          {raw ?? "—"} &times; {coeff !== undefined ? coeff.toFixed(3) : "—"} ={" "}
          <span className="font-mono">{contribution !== null ? contribution.toFixed(6) : "—"}</span> —{" "}
          {signalLabel(sig.key)}
        </li>
      );
    });
    return [
      ...rows,
      <li key="constant" className="text-[var(--color-ink)]">
        Plus Beneish&rsquo;s constant, {BENEISH_CONSTANT}.
      </li>,
    ];
  }

  if (model === "sloan") {
    // A single ratio that IS the aggregate — no further arithmetic to show.
    return signals.map((sig) => {
      const value = byKey.get(sig.key)?.value;
      return (
        <li key={sig.key}>
          {sig.description} = <span className="font-mono">{value ?? "—"}</span> — {signalLabel(sig.key)}
        </li>
      );
    });
  }

  return null;
}

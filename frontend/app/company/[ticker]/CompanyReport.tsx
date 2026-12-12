// Company overview (FR-9, FR-10): transparent per-model Verdict juxtaposition,
// in-page expandable sub-factor breakdown, data-quality warnings, cited
// explanation. Presentation only — renders exactly what the read API returns,
// no scoring logic (AD-8).

import Link from "next/link";
import AddToCompare from "../../components/AddToCompare";
import { ReportNav, type ReportSection } from "../../components/ReportNav";
import { WhatChanged, type Changes } from "../../components/WhatChanged";
import { Badge, applicabilityLabel, applicabilityVariant, bandTone } from "../../components/ui/Badge";
import { Card } from "../../components/ui/Card";
import { SignalBreakdown } from "../../components/SignalBreakdown";
import { ModelTrendCard, type ModelHistory } from "../../components/ModelTrendCard";
import { Gauge, type BandClass } from "../../components/ui/Gauge";
import { TrajectoryChip, type Trajectory } from "../../components/ui/TrajectoryChip";
import {
  NearTermDebtShareCard,
  type NearTermDebtShare,
} from "../../components/NearTermDebtShare";
import {
  MaturityProfileCard,
  type MaturityProfile,
} from "../../components/MaturityProfile";
import { ReverseDcfCard, type ReverseDcf } from "../../components/ReverseDcf";
import { AcquiredBrandsSection } from "../../components/AcquiredBrands";
import type { AcquiredBrands } from "../../components/acquiredBrandsCard";
import { Term } from "../../components/ui/Term";
import { VerdictGlyph, type VerdictItem } from "../../components/VerdictGlyph";
import { caveatReasonText } from "../../components/CaveatReason";
import { RewardsRisks, type RewardRiskItem } from "../../components/RewardsRisks";
import { FundamentalsCard, type Fundamentals } from "../../components/Fundamentals";
import { ProvenanceFooter, type ReportFooter } from "../../components/ProvenanceFooter";
import { ChevronIcon } from "../../components/ui/icons";
import signalLabels from "../../lib/signalLabels.json";
import { MODEL_LABEL } from "../../lib/modelLabels";
import type { DataQualityItem } from "../../components/ui/dataQuality";
import { DataQualityWarnings } from "../../components/DataQualityWarnings";
import { ReadStamp } from "../../components/ReadStamp";
import { apiGet, apiGetAtBuild, type ApiSnapshot } from "../../lib/api";
import { CitationProvider } from "../../components/ui/CitationContext";
import type { CitationMap } from "../../components/ui/citations";
import {
  exactScore,
  hasResult,
  scoreText,
  unavailableText,
  type ScoreRange,
  type SignalCoverage,
} from "../../components/ui/scoreFormat";
import { isBackdated, newestVerdictYear, verdictYearLabel } from "../../components/ui/verdictYear";

// Report sections (Story 10.1, D12). Order is the reading order AND the nav
// order — Overview first (the Verdict, and from Story 10.2 the four-model
// glyph), Integrity & Evidence last, matching the four academic models'
// existing quality_health/integrity split onto Financial Health / Integrity
// & Evidence one-to-one.
const SECTIONS: ReportSection[] = [
  { id: "overview", label: "Overview" },
  { id: "valuation", label: "Valuation" },
  { id: "past-performance", label: "Past Performance" },
  { id: "acquired-brands", label: "Acquired Brands" },
  { id: "financial-health", label: "Financial Health" },
  { id: "integrity-evidence", label: "Integrity & Evidence" },
];

// The page itself renders per request (the root layout reads the theme cookie),
// so this does not make it static. What it does: the build renders every
// covered ticker once, which fills the data cache with each company's API
// responses before the first visitor arrives, so no visit ever waits on a cold
// API (app/lib/api.ts). Verified 2026-11-24: with the API stopped, every company
// page still served in full.
export async function generateStaticParams(): Promise<{ ticker: string }[]> {
  const companies = await apiGetAtBuild<{ ticker: string }[]>("/api/companies", []);
  return companies.map((c) => ({ ticker: c.ticker }));
}

type Provenance = {
  accession_number: string;
  canonical_concept: string;
  fiscal_year: number;
  // The balance-sheet date this fact reflects — NOT the filing date (a filing
  // can be submitted months after its own period end). Already sent by the
  // API's Provenance schema; only newly consumed here (Story 10.5), not a
  // contract change.
  period_end?: string | null;
  // null = filed tag; set = computed by ThesisTrace (see CitationChip).
  derivation?: string | null;
};
type Signal = {
  signal_key: string;
  status: string;
  value: number | null;
  provenance: Provenance[];
  // A component's arithmetic as display strings (Ops 13); null for conditions.
  input_display?: string | null;
  weight_display?: string | null;
  contribution_display?: string | null;
};
export type LensScore = {
  model: string;
  category: string;
  fiscal_year: number;
  aggregate_value: number | null;
  /** The formatted score (Ops 11). Optional only while an older API is deployed. */
  display_value?: string | null;
  /** An incomplete Piotroski year's possible scores (Ops 37); null otherwise. */
  score_range?: ScoreRange | null;
  signal_coverage?: SignalCoverage | null;
  band_label: string | null;
  applicability: string;
  signals: Signal[];
  /** Met-or-not tests vs parts of a formula, from the run's spec (Ops 13). */
  signal_kind?: "condition" | "component";
  /** Beneish's published constant, as a string (Ops 13). */
  constant_display?: string | null;
  caveat_reason: string | null;
  // ThesisTrace presentation rule (PRD OQ9) — shown next to the level, never
  // in place of it.
  trajectory?: Trajectory | null;
};
type DataQuality = DataQualityItem;
type Overview = ApiSnapshot & {
  state: string;
  cik?: string;
  ticker?: string;
  name?: string;
  /** The readable name (Ops 9), for prose; `name` is EDGAR's registry form. */
  display_name?: string | null;
  scores?: LensScore[];
  model_histories?: ModelHistory[];
  // ThesisTrace presentation rule (PRD OQ9, Story 5.6). Newest year first.
  near_term_debt_share?: NearTermDebtShare[];
  // Story 5.7. Empty for most of the universe by structure — the component
  // renders nothing rather than a "missing" state.
  debt_maturity_profile?: MaturityProfile[];
  // Story 6.6. Latest resolvable fiscal year only. `null` when the filer
  // resolves no year at all; a filer that ran without resolving comes back as
  // an object carrying `insufficient_data` and its reason (AD-16).
  reverse_dcf?: ReverseDcf | null;
  // Story 13.7b. Always sent; absent only from an older API, which renders nothing.
  acquired_brands?: AcquiredBrands | null;
  data_quality?: DataQuality[];
  verdict?: VerdictItem[];
  lenses_pending?: string[];
  // Story 10.3. Empty when nothing qualifies — an honest empty state.
  rewards_risks?: RewardRiskItem[];
  // Story 10.4. Null when no fiscal year resolves both revenue and net income.
  fundamentals?: Fundamentals | null;
  // Story 10.6. Always present for a covered issuer.
  footer?: ReportFooter | null;
};
type Explanation = { model: string; fiscal_year: number; text: string; citations: string[] };


// Plain-language teaching copy per model — what it measures and which
// direction is favorable. Presentational content, not a scoring input.
const MODEL_CAPTION: Record<string, string> = {
  piotroski: "Financial strength, scored 0–9. Higher is stronger.",
  altman: "Bankruptcy-risk score. Higher means safer.",
  beneish: "Earnings-manipulation risk. Lower (more negative) means safer.",
  sloan: "Accrual-based earnings quality. Lower means higher quality.",
};

// Plain-language names for a model's own sub-signals — used only to explain
// WHY an aggregate is missing (e.g. "Missing: Gross Margin, SG&A Ratio")
// rather than showing a bare dash with no reason. Presentational only; the
// underlying pass/fail/insufficient_data classification is never recomputed
// here (AD-8, AD-16). The map is `lib/signalLabels.json`, which the compare page
// also reads. It must equal the backend's `explanation/signal_labels.py`, which
// builds the explanation sentence: `test_signal_labels.py` compares the two as
// parsed JSON, so there is no TypeScript to mis-parse.
export const SIGNAL_LABEL: Record<string, string> = signalLabels;

const MODELS = ["piotroski", "altman", "beneish", "sloan"];

// Section-level data freshness (Story 10.5 AC): the latest fiscal year any
// score in this section reflects, and the latest balance-sheet date among
// its signals' own provenance. Computed purely from data already on the
// wire — no new query, no API contract change — the same "project over
// already-fetched rows" shape as every other presentation rule on this page.
export function sectionFreshness(lenses: LensScore[]): { fiscalYear: number | null; periodEnd: string | null } {
  let fiscalYear: number | null = null;
  let periodEnd: string | null = null;
  for (const lens of lenses) {
    if (fiscalYear === null || lens.fiscal_year > fiscalYear) fiscalYear = lens.fiscal_year;
    for (const signal of lens.signals) {
      for (const p of signal.provenance) {
        if (p.period_end && (periodEnd === null || p.period_end > periodEnd)) periodEnd = p.period_end;
      }
    }
  }
  return { fiscalYear, periodEnd };
}

// Whether a Verdict card should show its caveat explanation box. A model can
// be BOTH computed_with_caveat AND missing this year's aggregate at once (the
// cross-filer comparability layer in scoring/runner.py's _applicability can
// promote an insufficient_data run to computed_with_caveat) — this is
// intentionally independent of aggregate_value/missing_signals, not an
// alternative to them. A nullable reason still gets an explicit fallback in
// the box so legacy runs never regress to a bare caveat badge.
export function showsCaveatReason(v: Pick<VerdictItem, "applicability" | "caveat_reason">): boolean {
  return v.applicability === "computed_with_caveat";
}

function FreshnessNote({ fiscalYear, periodEnd }: { fiscalYear: number | null; periodEnd: string | null }) {
  if (fiscalYear === null) return null;
  return (
    <p className="text-xs text-[var(--color-ink-faint)]">
      Reflects FY{fiscalYear} data{periodEnd ? `, as of ${periodEnd}` : ""}.
    </p>
  );
}

function showsBand(score: VerdictItem | LensScore): boolean {
  if (!score.band_label || !hasResult(score)) return false;
  return score.applicability === "computed" || (score.applicability === "computed_with_caveat" &&
    (score.score_range != null || score.signal_coverage?.unavailable === 0));
}

export function CompactVerdictCard({
  verdict,
  bands,
  newestYear = null,
}: {
  verdict: VerdictItem;
  bands: BandClass[];
  newestYear?: number | null;
}) {
  return (
    <Card className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
        {MODEL_LABEL[verdict.model] ?? verdict.model}
      </div>
      <div
        className={`text-xs ${
          isBackdated(verdict.fiscal_year, newestYear)
            ? "font-semibold text-[var(--color-ink-muted)]"
            : "text-[var(--color-ink-faint)]"
        }`}
      >
        {verdictYearLabel(verdict.fiscal_year, newestYear)}
      </div>
      <div
        className="font-mono text-2xl font-semibold tabular-nums text-[var(--color-ink)]"
        title={verdict.aggregate_value !== null ? exactScore(verdict.aggregate_value) : undefined}
      >
        {scoreText(verdict) ?? "—"}
      </div>
      {!hasResult(verdict) ? (
        <Badge variant="pending">Insufficient data</Badge>
      ) : verdict.applicability !== "computed" ? (
        <Badge variant={applicabilityVariant(verdict.applicability)}>{applicabilityLabel(verdict.applicability)}</Badge>
      ) : null}
      {showsBand(verdict) ? (
        <Badge variant={bandTone(verdict.band_label)} icon={false}>
          {verdict.band_label}
        </Badge>
      ) : null}
      {verdict.aggregate_value === null && verdict.missing_signals.length > 0 ? (
        <p className="text-xs leading-snug text-[var(--color-ink-faint)]">
          {/* Ops 37: a range names its unavailable tests and whether the band holds. */}
          {verdict.score_range
            ? `${unavailableText(verdict.score_range)}: ${verdict.missing_signals.map((k) => SIGNAL_LABEL[k] ?? k).join(", ")}. ${
                verdict.band_label ? `${verdict.band_label} either way.` : "Its band depends on the missing result."
              }`
            : `Missing: ${verdict.missing_signals.map((k) => SIGNAL_LABEL[k] ?? k).join(", ")}`}
        </p>
      ) : null}
      {showsCaveatReason(verdict) ? (
        <p className="rounded-[var(--radius-control)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] px-3 py-2 text-xs leading-snug text-[var(--color-signal-caveat)]">
          <span className="font-semibold uppercase tracking-[var(--tracking-label)]">Caveat: </span>
          {caveatReasonText(verdict.caveat_reason)}
        </p>
      ) : null}
      {verdict.aggregate_value !== null && verdict.applicability !== "excluded_out_of_scope" && bands.length > 0 ? (
        <Gauge
          model={verdict.model}
          value={verdict.aggregate_value}
          shown={scoreText(verdict) ?? exactScore(verdict.aggregate_value)}
          bandLabel={verdict.band_label}
          bands={bands}
        />
      ) : null}
      {MODEL_CAPTION[verdict.model] ? (
        <p className="text-xs leading-snug text-[var(--color-ink-faint)]">{MODEL_CAPTION[verdict.model]}</p>
      ) : null}
    </Card>
  );
}

async function getBands(model: string): Promise<BandClass[]> {
  try {
    const body = await apiGet<{ bands?: { classes?: BandClass[] } }>(`/api/methodology/${model}`);
    return body.bands?.classes ?? [];
  } catch {
    return [];
  }
}

async function getAllBands(): Promise<Record<string, BandClass[]>> {
  const entries = await Promise.all(MODELS.map(async (m) => [m, await getBands(m)] as const));
  return Object.fromEntries(entries);
}

async function getExplanations(ticker: string): Promise<Explanation[]> {
  try {
    const body = await apiGet<{ explanations?: Explanation[] }>(`/api/companies/${ticker}/explanation`);
    return body.explanations ?? [];
  } catch {
    return [];
  }
}

// The page's primary data: an unreachable API throws (no catch here), so a
// background regeneration keeps the last good page instead of caching an error.
// Supplementary fetches (bands, explanations, changes) still degrade to absent.
async function getOverview(ticker: string): Promise<Overview> {
  return apiGet<Overview>(`/api/companies/${ticker}/overview`);
}

// FR-22. `since` is omitted so the API applies its default pivot — the instant
// before the most recent filing landed — which makes this section answer "what
// did the latest filing change?". A failure here must not take the page down:
// change detection is supplementary to the scores, so it degrades to absent
// rather than blocking the Verdict from rendering.
async function getChanges(ticker: string): Promise<Changes & ApiSnapshot> {
  try {
    return await apiGet<Changes & ApiSnapshot>(`/api/companies/${ticker}/changes`);
  } catch {
    return { state: "unreachable" };
  }
}

// Ops 18b (#207): the citation map every chip's card reads. Supplementary, like
// changes: a failure leaves every chip opening a card with its filing links only
// (D-18b-3), and the rest of the page is unaffected.
async function getCitations(ticker: string): Promise<CitationMap | null> {
  try {
    const body = await apiGet<CitationMap & { state: string }>(`/api/companies/${ticker}/citations`);
    return body.state === "ok" ? body : null;
  } catch {
    return null;
  }
}

/** One model-year card with its in-page breakdown (FR-10). Exported from this
 *  ordinary module (Next route files permit only route entry points), like
 *  CompactVerdictCard, so a test can render the page's real wiring: Codex round 1
 *  of #178 found that dropping `cik` here removed every breakdown citation
 *  without failing a test. */
export function LensCard({ lens, explanation, cik }: { lens: LensScore; explanation?: string; cik?: string }) {
  return (
    <Card className="p-0">
      {/* In-page expandable breakdown (FR-10) via native <details>. */}
      <details className="group">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 p-5">
          <span className="flex flex-wrap items-center gap-2.5">
            <span className="font-medium text-[var(--color-ink)]">{MODEL_LABEL[lens.model] ?? lens.model}</span>
            <span className="text-xs text-[var(--color-ink-faint)]">FY{lens.fiscal_year}</span>
            {hasResult(lens) ? (
              <span
                className="font-mono text-sm tabular-nums text-[var(--color-ink-muted)]"
                title={
                  lens.aggregate_value !== null
                    ? exactScore(lens.aggregate_value)
                    : lens.score_range
                      ? unavailableText(lens.score_range)
                      : undefined
                }
              >
                {scoreText(lens)}{lens.score_range ? ` · ${unavailableText(lens.score_range)}` : ""}
              </span>
            ) : null}
            {!hasResult(lens) ? (
              <Badge variant="pending">Insufficient data</Badge>
            ) : lens.applicability !== "computed" ? (
              <Badge variant={applicabilityVariant(lens.applicability)}>
                {applicabilityLabel(lens.applicability)}
              </Badge>
            ) : null}
            {showsBand(lens) ? (
              <Badge variant={bandTone(lens.band_label)} icon={false}>
                {lens.band_label}
              </Badge>
            ) : null}
            {/* Alongside the level and the band, never replacing either —
                and visually quieter than both, because this is our
                annotation rather than the model's own classification
                (Story 5.5). */}
            <TrajectoryChip trajectory={lens.trajectory} />
          </span>
          <ChevronIcon className="h-4 w-4 flex-shrink-0 text-[var(--color-ink-faint)] transition-transform group-open:rotate-180" />
        </summary>

        <div className="space-y-4 border-t border-[var(--color-border)] p-5">
          <LensYearContent lens={lens} explanation={explanation} cik={cik} />
        </div>
      </details>
    </Card>
  );
}

/** The original yearly body, shared by trend rows and the old-API fallback. */
export function LensYearContent({ lens, explanation, cik }: { lens: LensScore; explanation?: string; cik?: string }) {
  return <>
    {explanation ? <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">{explanation}</p> : null}
    {showsCaveatReason(lens) ? <p className="rounded-[var(--radius-control)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] px-3 py-2 text-xs leading-snug text-[var(--color-signal-caveat)]">
      <span className="font-semibold">Caveat: </span>{caveatReasonText(lens.caveat_reason)}
    </p> : null}
    <SignalBreakdown lens={lens} cik={cik} />
    <a href={`/methodology/${lens.model}`} className="inline-flex items-center gap-1 text-sm font-medium text-[var(--color-brand-link)] hover:text-[var(--color-brand-link-hover)]">Methodology →</a>
  </>;
}

export default async function CompanyPage({ params }: { params: Promise<{ ticker: string }> }) {
  const { ticker } = await params;
  const [data, changes, citationMap] = await Promise.all([
    getOverview(ticker), getChanges(ticker), getCitations(ticker),
  ]);
  // The three URLs retain their own stale-while-revalidate cache and last-good
  // responses. Never pair a newer report with an older map whose restated guard
  // predates a correction, even when the accession is unchanged. Missing generation
  // (an older API/cache entry) safely follows the same filing-only fallback.
  const citations = data.generation && citationMap?.generation === data.generation
    && (changes.state !== "ok" || changes.generation === data.generation)
    ? citationMap : null;
  const [explanations, bandsByModel]: [Explanation[], Record<string, BandClass[]>] = data.state === "ok"
    ? await Promise.all([getExplanations(ticker), getAllBands()])
    : [[], {}];
  // Keep each year's explanation with its own breakdown, including folded years.
  const explanationByModel = new Map(explanations.map((e) => [`${e.model}-${e.fiscal_year}`, e]));
  if (data.state !== "ok") {
    return (
      <main className="mx-auto w-full max-w-5xl space-y-3">
        <h1 className="text-2xl font-semibold text-[var(--color-ink)]">{ticker.toUpperCase()}</h1>
        <Card>
          <p className="text-[var(--color-ink-muted)]">
            {data.state === "not_available" ? "Not yet covered by ThesisTrace." : "No data for this company."}
          </p>
        </Card>
        <ReadStamp />
      </main>
    );
  }

  // Renders one category's model cards — called once per report section
  // below rather than looped generically, now that each category has a
  // fixed, named home (quality_health -> Financial Health, integrity ->
  // Integrity & Evidence) instead of a page-order-derived heading.
  function renderLensCards(cat: string) {
    const lenses = data.scores?.filter((l) => l.category === cat) ?? [];
    const histories = data.model_histories?.filter((h) => h.category === cat) ?? [];
    const historyModels = new Set(histories.map((h) => h.model));
    return [...histories.map((history) => (
      <ModelTrendCard
        key={history.model}
        history={history}
        label={MODEL_LABEL[history.model] ?? history.model}
        lenses={lenses.filter((lens) => lens.model === history.model)}
        renderYear={(lens) => <LensYearContent
          lens={lens}
          explanation={explanationByModel.get(`${lens.model}-${lens.fiscal_year}`)?.text}
          cik={data.cik}
        />}
      />
    )), ...lenses.filter((lens) => !historyModels.has(lens.model)).map((lens) => (
      <LensCard
        key={`${lens.model}-${lens.fiscal_year}`}
        lens={lens}
        explanation={explanationByModel.get(`${lens.model}-${lens.fiscal_year}`)?.text}
        cik={data.cik}
      />
    ))];
  }

  const financialHealthLenses = renderLensCards("quality_health");
  const integrityLenses = renderLensCards("integrity");
  // Story 10.5: each section states its own freshness. Same category filter
  // `renderLensCards` uses internally, applied to the raw rows rather than
  // the rendered cards so the underlying fiscal years/provenance are visible.
  const financialHealthFreshness = sectionFreshness(
    data.scores?.filter((l) => l.category === "quality_health") ?? []
  );
  const integrityFreshness = sectionFreshness(data.scores?.filter((l) => l.category === "integrity") ?? []);

  return (
    <CitationProvider map={citations}>
    <main className="mx-auto w-full max-w-7xl space-y-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-brand-link)]">
            {data.ticker}
          </p>
          <h1 className="text-title font-semibold tracking-tight text-[var(--color-ink)] sm:text-headline">
            {data.name}
          </h1>
        </div>
        <AddToCompare ticker={data.ticker ?? ticker.toUpperCase()} />
      </div>

      {/* Persistent, scroll-tracking section nav (Story 10.1). -mx-6 cancels
          the page's own side padding so the bar spans full width like the
          site header above it, while its inner list still aligns to the
          same max-w-7xl content measure. */}
      <ReportNav sections={SECTIONS} />

      <section id="overview" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Overview</h2>
        {/* Story 10.4 / Ops 19: the scale and shape of the business, as "out of
            every $1 of revenue" — canonical facts only, no ThesisTrace judgment. */}
        <FundamentalsCard
          data={data.fundamentals}
          cik={data.cik}
          companyName={data.display_name ?? data.name}
        />
        {/* Verdict: each live model's own cited classification, side by side (FR-9, AD-12). */}
        {data.verdict && data.verdict.length > 0 ? (
          <>
            {/* Introduce the adaptation before the verdict names the model (Ops 39b). */}
            {data.verdict.some((v) => v.model === "piotroski") ? (
              <p className="text-sm text-[var(--color-ink-faint)]" data-testid="piotroski-adaptation">
                This report uses the{" "}
                <Link className="underline text-[var(--color-brand-link)]" href="/methodology/piotroski#adaptation">
                  ThesisTrace adaptation of the Piotroski F-Score
                </Link>
                .
              </p>
            ) : null}
            {/* Story 10.2: the at-a-glance hero — four independent axes,
                never blended. Sits above the detail cards below, which are
                unchanged and still the place for the full per-model read. */}
            <VerdictGlyph verdict={data.verdict} />
            {/* Story 10.3: readable in ten seconds, evidence one click away —
                a SELECTION of the already-computed states above, not a new
                figure. Sits between the glyph and the full detail cards. */}
            <RewardsRisks items={data.rewards_risks ?? []} />
            <p className="text-sm text-[var(--color-ink-faint)]">
              Each model&apos;s own published threshold classification, shown side by side — not a
              buy/sell recommendation. Not blended into one score — see{" "}
              <Term id="why-not-blended">why not</Term>
            </p>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {data.verdict.map((v) => (
                <CompactVerdictCard
                  key={v.model}
                  verdict={v}
                  bands={bandsByModel[v.model] ?? []}
                  newestYear={newestVerdictYear(data.verdict ?? [])}
                />
              ))}
            </div>
            {data.lenses_pending && data.lenses_pending.length > 0 ? (
              <p className="text-sm text-[var(--color-ink-faint)]">
                Pending lenses (future phase): {data.lenses_pending.join(", ")}.
              </p>
            ) : null}
          </>
        ) : (
          <RewardsRisks items={data.rewards_risks ?? []} />
        )}
      </section>

      {/* Story 6.6. A separate section from the Verdict grid, deliberately:
          these assumptions are ThesisTrace's own, and sitting beside the
          four published models would let the page read as though one of
          them produced the figure. */}
      <section id="valuation" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Valuation</h2>
        <FreshnessNote
          fiscalYear={data.reverse_dcf?.fiscal_year ?? null}
          periodEnd={
            data.reverse_dcf?.operands?.find((o) => o.period_end)?.period_end ?? null
          }
        />
        <ReverseDcfCard dcf={data.reverse_dcf} cik={data.cik} companyName={data.display_name ?? data.name} />
      </section>

      {/* What changed since the latest filing (FR-22) now lives in its own
          section rather than above the Verdict — in a sectioned report the
          reader can jump straight to "what moved" via the nav, so physical
          position no longer has to carry that priority. */}
      <section id="past-performance" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Past Performance</h2>
        <WhatChanged changes={changes} cik={data.cik ?? ""} />
      </section>

      {/* Story 13.7b: what the company itself says each acquired brand is still
          worth, side by side and never combined (D12), or the declared reason
          there is nothing to show. */}
      <section id="acquired-brands" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Acquired Brands</h2>
        {data.acquired_brands?.status === "ok" ? (
          <FreshnessNote
            fiscalYear={data.acquired_brands.latest_fiscal_year ?? null}
            periodEnd={data.acquired_brands.latest_period_end ?? null}
          />
        ) : null}
        <AcquiredBrandsSection
          data={data.acquired_brands}
          cik={data.cik ?? ""}
          displayName={data.display_name ?? data.name ?? ticker.toUpperCase()}
        />
      </section>

      <section id="financial-health" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Financial Health</h2>
        <FreshnessNote
          fiscalYear={financialHealthFreshness.fiscalYear}
          periodEnd={financialHealthFreshness.periodEnd}
        />
        <div className="space-y-3">
          {financialHealthLenses}
          {/* Near-term debt share sits inside Financial Health (Story 5.6),
              beneath the model cards — a standalone figure shown beside the
              scores, never blended into one. */}
          <NearTermDebtShareCard rows={data.near_term_debt_share ?? []} />
          {/* Supplementary detail beneath the share (Story 5.7). Renders
              nothing at all for a filer without a published schedule. */}
          <MaturityProfileCard profiles={data.debt_maturity_profile ?? []} cik={data.cik} />
        </div>
      </section>

      <section id="integrity-evidence" className="scroll-mt-28 space-y-3">
        <h2 className="text-title font-semibold text-[var(--color-ink)]">Integrity & Evidence</h2>
        <FreshnessNote fiscalYear={integrityFreshness.fiscalYear} periodEnd={integrityFreshness.periodEnd} />
        <div className="space-y-3">
          <DataQualityWarnings items={data.data_quality ?? []} />
          {integrityLenses}
        </div>
      </section>

      {/* Story 10.6: the report ends with what the data is and when it last
          moved, so the report's honesty is inspectable in one place. Not a
          tracked ReportNav section — it applies to the whole report, not one
          question within it. */}
      <ProvenanceFooter footer={data.footer} cik={data.cik} />
      <ReadStamp />
    </main>
    </CitationProvider>
  );
}

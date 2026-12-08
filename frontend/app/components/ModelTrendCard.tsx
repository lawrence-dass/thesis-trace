import type { ReactNode } from "react";
import type { LensScore } from "../company/[ticker]/CompanyReport";
import { Badge, applicabilityLabel, applicabilityVariant, bandTone } from "./ui/Badge";
import { Card } from "./ui/Card";
import { DISPLAY_DOMAIN, TONE_BG, TONE_SOLID, type BandClass } from "./ui/Gauge";
import { TrajectoryChip } from "./ui/TrajectoryChip";
import { exactScore, hasResult, rangeText, scoreText, unavailableText, type ScoreRange } from "./ui/scoreFormat";
import { ChevronIcon } from "./ui/icons";

export type HistoryYear = {
  fiscal_year: number;
  aggregate_value: number | null;
  display_value: string | null;
  /** An incomplete Piotroski year's possible scores (Ops 37); null otherwise. */
  score_range?: ScoreRange | null;
  band_label: string | null;
  formula_version: string | null;
  applicability: string | null;
  missing_reason: string | null;
};
export type ModelHistory = {
  model: string;
  category: string;
  latest_observed_fiscal_year: number;
  latest_scored_fiscal_year: number | null;
  scored_count: number;
  total_count: number;
  reading: string;
  years: HistoryYear[];
  bands: BandClass[];
  bands_citation: string | null;
  bands_unavailable_reason: string | null;
};

function ScoreState({ year }: { year: HistoryYear }) {
  return <>
    {hasResult(year) && year.band_label ? (
      <Badge variant={bandTone(year.band_label)} icon={false}>{year.band_label}</Badge>
    ) : null}
    {year.applicability && year.applicability !== "computed" && year.applicability !== "insufficient_data" ? (
      <Badge variant={applicabilityVariant(year.applicability)}>{applicabilityLabel(year.applicability)}</Badge>
    ) : null}
    {year.score_range ? (
      <span className="text-xs text-[var(--color-ink-faint)]">
        {unavailableText(year.score_range)}: {year.score_range.unavailable_signals.join(", ")}
      </span>
    ) : year.aggregate_value === null ? (
      <span className="text-xs text-[var(--color-ink-faint)]">{year.missing_reason}</span>
    ) : null}
  </>;
}

/** Every numeric operation here places marks in SVG space. Values, bands,
 * counts and reading come from Python; no score is formatted or classified. */
export function HistoryChart({ history, label }: { history: ModelHistory; label: string }) {
  const years = [...history.years].reverse();
  // A range year contributes both bounds to the scale; it is drawn as a bar, never a point.
  const values = years.flatMap((y) =>
    y.aggregate_value !== null ? [y.aggregate_value] : y.score_range ? [y.score_range.low, y.score_range.high] : []);
  if (values.length === 0) return null;
  const edges = history.bands.flatMap((b) => [b.min, b.max, b.above, b.below].filter((n): n is number => n != null));
  const domain = DISPLAY_DOMAIN[history.model] ?? [Math.min(...values), Math.max(...values)];
  const low = Math.min(...values, ...edges, domain[0]);
  const high = Math.max(...values, ...edges, domain[1]);
  const padding = (high - low || 1) * 0.08;
  const lo = low - padding, hi = high + padding;
  const x = (i: number) => years.length === 1 ? 252 : 24 + i * 456 / (years.length - 1);
  const y = (v: number) => 16 + (hi - v) / (hi - lo) * 130;
  const segments: string[][] = [];
  let segment: string[] = [];
  years.forEach((year, i) => {
    if (year.aggregate_value === null) {
      if (segment.length) segments.push(segment);
      segment = [];
    } else segment.push(`${x(i)},${y(year.aggregate_value)}`);
  });
  if (segment.length) segments.push(segment);
  const zones = history.bands.flatMap((band) => {
    const bottom = Math.max(lo, band.min ?? band.above ?? lo);
    const top = Math.min(hi, band.max ?? band.below ?? hi);
    const centre = (y(top) + y(bottom)) / 2;
    return top > bottom ? [{ band, bottom, top, centre, labelY: centre }] : [];
  }).sort((a, b) => a.centre - b.centre);
  // Label placement alone moves when an outlier compresses neighbouring zones.
  // The backgrounds and leaders' starting points retain their true coordinates.
  zones.forEach((zone, i) => {
    zone.labelY = Math.max(zone.centre, i === 0 ? 22 : zones[i - 1].labelY + 16);
  });
  for (let i = zones.length - 1; i >= 0; i--) {
    zones[i].labelY = Math.min(zones[i].labelY, i === zones.length - 1 ? 140 : zones[i + 1].labelY - 16);
  }
  return <figure className="space-y-2" aria-label={`${label} score history`}>
    <div className="max-w-full overflow-x-auto" role="region" tabIndex={0} aria-label={`${label} chart; scroll horizontally on smaller screens`}>
    <svg viewBox="0 0 720 178" className="block w-full min-w-[720px]" role="img" aria-label={`${label} by fiscal year; missing years break the line. Exact values are in the year table.`}>
      {zones.map(({ band, top, bottom }) => <rect key={band.label} data-history-zone-background={band.label} x="24" y={y(top)} width="672" height={y(bottom) - y(top)} fill={TONE_BG[bandTone(band.label)]} />)}
      {zones.map(({ band, centre, labelY }) => <g key={band.label} data-history-zone={band.label}>
        <line data-zone-leader x1="492" y1={centre} x2="506" y2={labelY} stroke="var(--color-ink-faint)" />
        <text x="510" y={labelY} dominantBaseline="middle" fontSize="11" fill="var(--color-ink-muted)">{band.label}</text>
      </g>)}
      {history.bands.flatMap((b) => [b.min, b.max, b.above, b.below]).filter((v, i, all): v is number => v != null && all.indexOf(v) === i).map((edge) => (
        <line key={edge} x1="24" x2="696" y1={y(edge)} y2={y(edge)} stroke="var(--color-border)" strokeDasharray="3 4" />
      ))}
      {segments.map((s, i) => <polyline key={i} data-history-segment points={s.join(" ")} fill="none" stroke="var(--color-ink-muted)" strokeWidth="2" />)}
      {years.map((year, i) => year.aggregate_value === null && year.score_range ? (
        // Ops 37: an incomplete year spans its possible scores. A point at either end
        // would draw a bound as the score.
        <line key={year.fiscal_year} data-history-range={year.fiscal_year} tabIndex={0}
          x1={x(i)} x2={x(i)} y1={y(year.score_range.high)} y2={y(year.score_range.low)}
          stroke={TONE_SOLID[bandTone(year.band_label)]} strokeWidth="4" strokeLinecap="round"
          aria-label={`FY${year.fiscal_year}: ${rangeText(year.score_range)}, ${unavailableText(year.score_range)}; ${year.band_label ?? "band depends on the missing result"}`}>
          <title>{`FY${year.fiscal_year}: ${rangeText(year.score_range)}, ${unavailableText(year.score_range)}; ${year.band_label ?? "band depends on the missing result"}`}</title>
        </line>
      ) : year.aggregate_value === null ? (
        <text key={year.fiscal_year} x={x(i)} y="150" textAnchor="middle" fill="var(--color-ink-faint)" fontSize="12" aria-label={`FY${year.fiscal_year}: ${year.missing_reason}`}>×</text>
      ) : (
        <circle key={year.fiscal_year} cx={x(i)} cy={y(year.aggregate_value)} r="4" tabIndex={0}
          fill={TONE_SOLID[bandTone(year.band_label)]} stroke="var(--color-surface)" strokeWidth="1.5"
          aria-label={`FY${year.fiscal_year}: ${year.display_value}; ${year.band_label ?? "No stored band"}`}>
          <title>{`FY${year.fiscal_year}: ${year.display_value}; ${year.band_label ?? "No stored band"}`}</title>
        </circle>
      ))}
      {years.length === 1 ? <text x="252" y="172" textAnchor="middle" fill="var(--color-ink-faint)" fontSize="11">FY{years[0].fiscal_year}</text> : <>
        <text x="24" y="172" fill="var(--color-ink-faint)" fontSize="11">FY{years[0].fiscal_year}</text>
        <text x="480" y="172" textAnchor="end" fill="var(--color-ink-faint)" fontSize="11">FY{years[years.length - 1].fiscal_year}</text>
      </>}
    </svg>
    </div>
    <figcaption className="space-y-1 text-xs text-[var(--color-ink-faint)]">
      {history.bands.length > 0 ? <p className="flex flex-wrap gap-x-4 gap-y-1">{history.bands.map((band) => (
        <span key={band.label} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 border border-[var(--color-border)]" style={{ background: TONE_BG[bandTone(band.label)] }} />{band.label}</span>
      ))}</p> : null}
      {history.bands_citation ? <p>Published bands: {history.bands_citation}.</p> : null}
      {history.bands_unavailable_reason ? <p>{history.bands_unavailable_reason}</p> : null}
      <p>
        Gaps mark years without a score.
        {years.some((y) => y.aggregate_value === null && y.score_range)
          ? " Bars mark years with a test unavailable: they span every score the year could have."
          : ""}{" "}
        Open the year table for exact values and sources.
      </p>
    </figcaption>
  </figure>;
}

export function ModelTrendCard({ history, label, lenses, renderYear }: {
  history: ModelHistory;
  label: string;
  lenses: LensScore[];
  renderYear: (lens: LensScore) => ReactNode;
}) {
  const latest = history.years.find((y) => y.fiscal_year === history.latest_scored_fiscal_year);
  const latestLens = lenses.find((l) => l.fiscal_year === history.latest_scored_fiscal_year);
  const latestStored = history.years.find((year) => year.formula_version !== null);
  const byYear = new Map(lenses.map((lens) => [lens.fiscal_year, lens]));
  return <Card className="min-w-0 space-y-4" >
    <div data-model-trend={history.model} className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <h3 className="font-semibold text-[var(--color-ink)]">{label}</h3>
      {latest ? <>
        <span className="font-mono text-2xl font-semibold tabular-nums" title={latest.aggregate_value !== null ? exactScore(latest.aggregate_value) : undefined}>{scoreText(latest)}</span>
        <ScoreState year={latest} />
        <span className="text-sm text-[var(--color-ink-faint)]">FY{latest.fiscal_year}</span>
        <TrajectoryChip trajectory={latestLens?.trajectory} />
      </> : <>
        <Badge variant="pending">No scored year</Badge>
        {latestStored ? <>
          <span className="text-sm text-[var(--color-ink-faint)]">Latest stored run: FY{latestStored.fiscal_year}</span>
          <ScoreState year={latestStored} />
        </> : null}
      </>}
    </div>
    <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">{history.reading}</p>
    <HistoryChart history={history} label={label} />
    <details className="group/history border-t border-[var(--color-border)] pt-3">
      <summary className="flex cursor-pointer items-center justify-between gap-2 text-sm font-medium text-[var(--color-brand-link)]">
        See every year ({history.scored_count} scored of {history.total_count})
        <ChevronIcon className="h-4 w-4 shrink-0 transition-transform group-open/history:rotate-180" />
      </summary>
      <table className="mt-3 w-full table-fixed text-sm" aria-label={`${label} every fiscal year`}>
        <thead><tr><th className="pb-2 text-left text-xs font-normal text-[var(--color-ink-faint)]">Fiscal year · Score · Band / applicability · Breakdown</th></tr></thead>
        <tbody>{history.years.map((year) => {
          const lens = byYear.get(year.fiscal_year);
          const trajectory = lens?.trajectory;
          const rowName = [
            `FY${year.fiscal_year} ${label} breakdown`, scoreText(year) ?? "No score",
            hasResult(year) ? year.band_label : null,
            year.score_range ? unavailableText(year.score_range) : null,
            year.applicability && year.applicability !== "computed" && year.applicability !== "insufficient_data" ? applicabilityLabel(year.applicability) : null,
            year.missing_reason, trajectory?.label,
            trajectory && trajectory.direction !== "insufficient_history" ? `${trajectory.from_fiscal_year !== null ? `FY${trajectory.from_fiscal_year} → ` : ""}FY${trajectory.to_fiscal_year}` : null,
          ].filter(Boolean).join("; ");
          const summary = <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 py-3">
            <span className="font-medium">FY{year.fiscal_year}</span>
            <span className="font-mono tabular-nums" title={year.aggregate_value !== null ? exactScore(year.aggregate_value) : undefined}>{scoreText(year) ?? "—"}</span>
            <ScoreState year={year} />
            {lens ? <><TrajectoryChip trajectory={lens.trajectory} /><span className="text-xs text-[var(--color-brand-link)]">Breakdown ↓</span></> : null}
          </span>;
          return <tr key={year.fiscal_year} data-history-year={year.fiscal_year} className="border-t border-[var(--color-border)]"><td className="min-w-0 break-words align-top">
            {lens ? <details>
              <summary aria-label={rowName} className="cursor-pointer list-none">{summary}</summary>
              <div className="min-w-0 space-y-4 border-t border-[var(--color-border)] py-4">
                {year.formula_version ? <p className="text-xs text-[var(--color-ink-faint)]">Formula version: {year.formula_version}</p> : null}
                {renderYear(lens)}
              </div>
            </details> : summary}
          </td></tr>;
        })}</tbody>
      </table>
    </details>
  </Card>;
}

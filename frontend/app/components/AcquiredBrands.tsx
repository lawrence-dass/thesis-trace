// The Acquired Brands section (Story 13.7b, mockup C, chosen 2026-12-04).
//
// The answer first (a sentence built from stored figures), then one bar per brand on a
// scale shared within this filer only, then every year for analysts, then the filer's
// own 10%-or-less statement. Brands are shown side by side and never combined (D12).
// Every amount is a cited, stored value; an uncited one is shown as withheld, never as
// a number (AD-19). Status is an icon AND words, never colour alone (AD-16).

import { Card } from "./ui/Card";
import { edgarFilingUrl } from "./ui/CitationChip";
import { ScrollToNewest } from "./ui/ScrollToNewest";
import { Term } from "./ui/Term";
import type { TermId } from "./ui/termDefinitions";
import { SensitivityDetails } from "./SensitivityDetails";
import { possessive, shortName } from "./reverseDcfCard";
import {
  type AcquiredBrands,
  type BarRow,
  type BrandSeries,
  type BrandYear,
  type MemberFigure,
  FAIR_VALUE_AFTER_WRITE_DOWN,
  PRE_ACQUISITION,
  acquiredBrandsSentence,
  barAriaLabel,
  barRows,
  disclosureFigures,
  isAggregateOnly,
  impairmentUnavailable,
  unavailableWords,
  moneyText,
  segmentNote,
  writeDownStatus,
  writeDownParts,
} from "./acquiredBrandsCard";

export const ACQUIRED_BRANDS_DETAIL_ANCHOR = "acquired-brands-detail";

const STATUS_CLASS: Record<string, string> = {
  down: "font-semibold text-[var(--color-signal-fail)]",
  none: "text-[var(--color-ink-muted)]",
  not_per_brand: "text-[var(--color-ink-faint)]",
};
const ICON_CLASS: Record<string, string> = {
  down: "",
  none: "text-[var(--color-signal-pass)]",
  not_per_brand: "",
};

/** "XBRL concept · member · period, accession": the citation a reader can check. */
function citationText(figure: MemberFigure): string {
  const p = figure.provenance;
  if (!p) return "";
  const member = p.member ? `${p.member.xbrl_concept}, member ${p.member.member}, ` : "";
  return `${member}period ending ${p.period_end ?? "?"}, filing ${p.accession_number}`;
}

function CitedAmount({ figure, cik, className = "" }: { figure: MemberFigure; cik: string; className?: string }) {
  const text = moneyText(figure);
  if (!text || !figure.provenance) return null;
  const citation = citationText(figure);
  return (
    <a
      href={edgarFilingUrl(cik, figure.provenance.accession_number)}
      target="_blank"
      rel="noopener noreferrer"
      title={`From the 10-K: ${citation}`}
      aria-label={`${text}, from the 10-K: ${citation}`}
      className={`underline decoration-dotted decoration-[var(--color-border-strong)] underline-offset-2 hover:decoration-[var(--color-ink-muted)] ${className}`}
    >
      {text}
    </a>
  );
}

/** Jargon, each defined in place (AC 8). A flex row, where Term's collapsed panel
 *  takes no width (Term.tsx, COLLAPSED_WIDTH), so the terms sit side by side. */
function TermRow({ ids }: { ids: [TermId, string][] }) {
  return (
    <div className="mt-2 flex flex-wrap items-start gap-x-4 gap-y-1 text-caption text-[var(--color-ink-faint)]">
      <span>{ids.length > 1 ? "Terms:" : "Term:"}</span>
      {ids.map(([id, label]) => (
        <Term key={id} id={id}>
          {label}
        </Term>
      ))}
    </div>
  );
}

function StatusLine({ series, cik }: { series: BrandSeries; cik: string }) {
  const status = writeDownStatus(series);
  return (
    <span className={`block text-caption font-normal ${STATUS_CLASS[status.tone]}`}>
      <span aria-hidden="true" className={`mr-1 inline-block w-[1.1em] text-center ${ICON_CLASS[status.tone]}`}>
        {status.icon}
      </span>
      {writeDownParts(series).map((part, i) => part.figure
        ? <CitedAmount key={i} figure={part.figure} cik={cik} />
        : <span key={i}>{part.text}</span>)}
    </span>
  );
}

function Bars({ rows, cik }: { rows: BarRow[]; cik: string }) {
  return (
    <div className="grid grid-cols-[1fr_5.5rem] items-center gap-x-3.5 gap-y-3 sm:grid-cols-[13rem_1fr_5.75rem]">
      {rows.map((r) => (
        <div key={r.series.key} className="contents">
          <div className="col-span-2 -mb-2 sm:col-span-1 sm:mb-0">
            <span className="block text-label font-semibold text-[var(--color-ink)]">{r.series.label}</span>
            <StatusLine series={r.series} cik={cik} />
          </div>
          <div role="img" aria-label={barAriaLabel(r)} className="relative h-5 rounded-[2px] bg-[var(--color-canvas)]">
            <div
              className="absolute inset-y-0 left-0 rounded-[2px] bg-[color-mix(in_srgb,var(--color-ink)_55%,var(--color-surface))]"
              style={{ width: `${r.widthPct}%` }}
            />
            {r.lost > 0 ? (
              // The amount written down in that year, beyond what is still carried.
              <div
                className="absolute inset-y-0 border-2 border-l-0 border-dashed border-[var(--color-signal-fail)] bg-[var(--color-signal-fail-bg)]"
                style={{ left: `${r.widthPct}%`, width: `${r.lostPct}%` }}
              />
            ) : null}
          </div>
          <div className="text-right font-mono text-label font-semibold leading-tight tabular-nums text-[var(--color-ink)]">
            {r.year ? <CitedAmount figure={r.year.carrying!} cik={cik} /> : "–"}
            <small className="block text-caption font-normal text-[var(--color-ink-faint)]">
              {r.year ? `FY${r.year.fiscal_year}${r.stale ? ", last filed" : ""}` : "not filed"}
            </small>
            {r.year?.basis === FAIR_VALUE_AFTER_WRITE_DOWN ? (
              <small className="block text-caption font-normal text-[var(--color-ink-muted)]">fair value after a write-down</small>
            ) : !r.year ? (
              <small className="block text-caption font-normal text-[var(--color-ink-muted)]">carrying value not filed separately</small>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

function YearCell({ year, cik, level }: { year: BrandYear | undefined; cik: string; level?: string | null }) {
  const td = "px-2 py-1.5 text-right align-top whitespace-nowrap border-b border-[var(--color-border)]";
  if (!year) return <td className={`${td} text-[var(--color-ink-faint)]`}>–</td>;
  const pre = (year.caveats ?? []).includes(PRE_ACQUISITION);
  const imp = year.impairment;
  const writeDown = imp && imp.value != null ? (
    <span className="block text-caption font-semibold text-[var(--color-signal-fail)]">
      <span aria-hidden="true">▼ </span>
      <CitedAmount figure={imp} cik={cik} /> written down
    </span>
  ) : level === "brand" && impairmentUnavailable(year) ? (
    <span className="block text-caption text-[var(--color-ink-faint)]" title={impairmentUnavailable(year) ?? undefined}>
      ◌ Write-down not shown ({unavailableWords(impairmentUnavailable(year))})
    </span>
  ) : null;
  let carrying: React.ReactNode = <span className="text-[var(--color-ink-faint)]">–</span>;
  if (pre) {
    carrying = <span className="italic text-[var(--color-ink-faint)]">not yet owned</span>;
  } else if (year.carrying && year.carrying.value != null) {
    carrying = (
      <>
        <CitedAmount figure={year.carrying} cik={cik} />
        {year.basis === FAIR_VALUE_AFTER_WRITE_DOWN ? <span title="Fair value after a write-down">*</span> : null}
      </>
    );
  } else if (year.carrying) {
    carrying = (
      <span className="text-[var(--color-ink-faint)]" title={year.carrying.reason ?? undefined}>
        not shown
      </span>
    );
  }
  return (
    <td className={td}>
      {carrying}
      {writeDown}
    </td>
  );
}

function YearTable({ data, cik }: { data: AcquiredBrands; cik: string }) {
  const extra = [data.residual, data.filer_total].filter((s): s is BrandSeries => Boolean(s));
  const all = [...data.brands, ...extra];
  const years = [...new Set(all.flatMap((s) => s.years.map((y) => y.fiscal_year)))].sort((a, b) => a - b);
  const sticky = "sticky left-0 z-[1] bg-[var(--color-surface)]";
  const row = (s: BrandSeries, separated: boolean) => (
    <tr key={s.key} className={separated ? "border-t-2 border-[var(--color-border)]" : ""}>
      <th
        scope="row"
        className={`${sticky} min-w-[7.5rem] border-b border-[var(--color-border)] px-2 py-1.5 text-left font-semibold ${
          s.kind === "named_brand" ? "text-[var(--color-ink)]" : "font-normal text-[var(--color-ink-muted)]"
        }`}
      >
        {s.label}
      </th>
      {years.map((fy) => (
        <YearCell key={fy} year={s.years.find((y) => y.fiscal_year === fy)} cik={cik} level={s.impairment_level} />
      ))}
    </tr>
  );
  return (
    <>
      <p className="text-caption text-[var(--color-ink-faint)] sm:hidden">
        Opens at the newest year. Scroll sideways for earlier years.
      </p>
      <ScrollToNewest>
        <table className="w-full border-collapse font-mono text-caption tabular-nums">
          <caption className="sr-only">Carrying value of each acquired brand, by fiscal year</caption>
          <thead>
            <tr>
              <th scope="col" className={`${sticky} px-2 py-1.5 text-left font-normal text-[var(--color-ink-faint)]`}>
                Carrying value
              </th>
              {years.map((fy) => (
                <th key={fy} scope="col" className="px-2 py-1.5 text-right font-normal text-[var(--color-ink-faint)]">
                  FY{fy}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.brands.map((s) => row(s, false))}
            {extra.map((s, i) => row(s, i === 0))}
          </tbody>
        </table>
      </ScrollToNewest>
      <p className="text-caption text-[var(--color-ink-faint)]">
        – = not filed for that year. * = filed as fair value after a write-down, not a year-end carrying value.
        Each amount links to the 10-K it comes from.
      </p>
    </>
  );
}

function DisclosureCallout({ series, name, cik }: { series: BrandSeries | null | undefined; name: string; cik: string }) {
  const d = disclosureFigures(series);
  if (!d) return null;
  const whose = possessive(name);
  return (
    <aside
      aria-label={`${whose} own early-warning disclosure`}
      className="rounded-[var(--radius-card)] border border-[var(--color-brand-500)] bg-[var(--color-brand-50)] px-5 py-4"
    >
      <p className="text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-brand-link)]">
        <span aria-hidden="true">⚑ </span>
        {whose} own statement · FY{d.latest.fiscal_year}
      </p>
      <p className="mt-1 text-[var(--color-ink)]">
        Trade names carried at{" "}
        <CitedAmount figure={d.latest.carrying!} cik={cik} className="font-semibold text-[var(--color-brand-link)]" /> have an
        estimated fair value no more than 10% above what they are carried at.
        {d.first !== d.latest ? <> That figure was <CitedAmount figure={d.first.carrying!} cik={cik} /> in FY{d.first.fiscal_year}.</> : null}
      </p>
      <p className="mt-1 text-caption text-[var(--color-ink-faint)]">
        The 10% line is {whose}, not ThesisTrace&apos;s. The filing does not say which brands these are.
      </p>
      <TermRow ids={[["trade-name", "trade name"]]} />
    </aside>
  );
}

function Absent({ data, name }: { data: AcquiredBrands; name: string }) {
  return (
    <Card>
      <p className="text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-ink-faint)]">
        Acquired brands
      </p>
      <p className="mt-2 font-semibold text-[var(--color-ink)]">
        <span aria-hidden="true" className="mr-1 text-[var(--color-ink-faint)]">◌</span>
        Not available for {name}
      </p>
      <p className="mt-2 max-w-prose text-[var(--color-ink-muted)]">{data.reason_note}</p>
      <p className="mt-2 text-caption text-[var(--color-ink-faint)]">Status: insufficient data.</p>
    </Card>
  );
}

export function AcquiredBrandsSection({
  data,
  cik,
  displayName,
}: {
  data: AcquiredBrands | null | undefined;
  cik: string;
  displayName: string;
}) {
  if (!data) return null;
  const name = shortName(displayName);
  if (data.status !== "ok") return <Absent data={data} name={name} />;

  const sentence = acquiredBrandsSentence(data, displayName);
  const note = segmentNote(data.segment_kind, displayName);
  const rows = barRows(data);
  return (
    <div className="space-y-3.5">
      <Card>
        <p className="text-label font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-ink-faint)]">
          Have its acquired brands held their value?
        </p>
        <p className="mt-2.5 max-w-[66ch] text-lg leading-relaxed text-[var(--color-ink)]">
          {sentence.map((part, i) =>
            part.figure ? (
              <CitedAmount key={i} figure={part.figure} cik={cik} className="font-semibold text-[var(--color-brand-link)]" />
            ) : (
              <span key={i}>{part.text}</span>
            ),
          )}
        </p>
        <p className="mt-2 mb-4 text-caption text-[var(--color-ink-muted)]">
          {note ? `${note} ` : ""}
          {isAggregateOnly(data) ? "" : "Brands are shown side by side, never added up into a score."}
        </p>
        <Bars rows={rows} cik={cik} />
        {/* Plain sentences, then the terms in their own row: a Term's definition panel is
            block-level, so text after one in a paragraph wraps under it (Term.tsx). */}
        <p className="mt-4 text-caption text-[var(--color-ink-muted)]">
          Bars show each brand&apos;s latest filed value, on one scale for {name} only; fair values after a write-down are labelled separately. A dashed red end is the
          amount written down that year. A change in carrying value is not a write-down unless {name} reports one.
        </p>
        <TermRow ids={[["carrying-value", "carrying value"], ["impairment", "written down"]]} />
        <div className="mt-5">
          <SensitivityDetails
            anchor={ACQUIRED_BRANDS_DETAIL_ANCHOR}
            title="For analysts · Every year, every brand"
            teaser={`The filed figures behind the bars${
              data.residual || data.filer_total ? `, plus ${possessive(name)} other trade names and its own total` : ""
            }.`}
          >
            <YearTable data={data} cik={cik} />
          </SensitivityDetails>
        </div>
      </Card>
      <DisclosureCallout series={data.disclosure} name={name} cik={cik} />
    </div>
  );
}

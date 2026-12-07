import { describeIssues, type DataQualityItem } from "./ui/dataQuality";
import { AlertIcon } from "./ui/icons";

/** The report's stored issues, including exact candidates and their sources. */
export function DataQualityWarnings({ items }: { items: DataQualityItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="flex gap-3 rounded-[var(--radius-card)] border border-[var(--color-signal-caveat-border)] bg-[var(--color-signal-caveat-bg)] p-4">
      <AlertIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-[var(--color-signal-caveat)]" />
      <div className="min-w-0 space-y-1 text-label">
        <p className="font-semibold uppercase tracking-[var(--tracking-label)] text-[var(--color-signal-caveat)]">
          Data-quality warnings
        </p>
        <ul aria-label="Data-quality warnings" className="space-y-2 text-[var(--color-ink-muted)]">
          {describeIssues(items).map((d, i) => (
            <li key={i} className="space-y-0.5 break-words">
              <div className="flex flex-wrap items-baseline gap-x-2">
                {d.when ? (
                  <span className="font-mono tabular-nums text-[var(--color-ink)]">{d.when}{" "}</span>
                ) : null}
                {/* XBRL names have no spaces (dei:EntityListingParValuePerShare pushed
                    the page 26 px past a 320 px screen). These spans are flex items, and a
                    flex item never shrinks below its longest word unless it has
                    min-w-0; only then can break-words wrap it (Ops 28, #222). */}
                {d.concept ? <span className="min-w-0 font-mono break-words text-[var(--color-ink)]">{d.concept}{" "}</span> : null}
                {d.member ? <span className="min-w-0 font-mono break-words text-caption">{d.member}{" "}</span> : null}
                <span>{d.label}{" "}</span>
                <span className="text-caption">({d.meta})</span>
              </div>
              {d.values.length > 0 ? (
                <p className="font-mono text-caption tabular-nums">{d.values.join("  vs  ")}</p>
              ) : null}
              {d.resolution ? <p className="text-caption">{d.resolution}</p> : null}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

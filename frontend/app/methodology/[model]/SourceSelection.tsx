// How ThesisTrace chooses between annual reports that disagree about one year's figure.
// The published form of AD-3's report-level rules (canonicalization/canonicalize.py);
// change the two together. Plain language, no internal story or rule numbers.

import { Card } from "../../components/ui/Card";

export function SourceSelection() {
  return (
    <section className="space-y-3">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]">
        Which report a figure comes from
      </h2>
      <Card className="space-y-3 text-sm leading-relaxed text-[var(--color-ink-muted)]">
        <p>
          For company-wide annual figures, ThesisTrace chooses between conflicting reports
          using these rules:
        </p>
        <ol className="list-decimal space-y-2 pl-5">
          <li>The year&rsquo;s own annual report wins over any later report that repeats it.</li>
          <li>
            An amendment must match exactly one original report for the same reporting period.
            It replaces only the same line items for the same dates, measured the same way,
            including earlier years. No figures means nothing is replaced. Two amendments
            of one report that disagree remain a conflict.
          </li>
          <li>
            Without an original figure, the preferred line item comes first, then the earliest
            later report showing it. An amendment linked to one original report counts as filed
            when that original was filed; otherwise, use its own filing date.
          </li>
          <li>
            If the rules still cannot choose, for example two reports filed on the same day disagree,
            the company&rsquo;s report shows a data-quality warning. An unselected figure is left
            blank. If a figure was selected before the conflict arose, that earlier selection is
            kept alongside the warning.
            ThesisTrace never guesses.
          </li>
        </ol>
      </Card>
    </section>
  );
}

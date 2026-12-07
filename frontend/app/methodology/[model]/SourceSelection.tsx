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
          A company reports each year&rsquo;s figures in that year&rsquo;s annual report, then
          repeats them beside the next years&rsquo; figures in later reports, sometimes changed.
          When those reports disagree about company-wide annual figures, ThesisTrace applies
          these report-selection rules:
        </p>
        <ol className="list-decimal space-y-2 pl-5">
          <li>The year&rsquo;s own annual report wins over any later report that repeats it.</li>
          <li>
            An amended report replaces the matching figures in the report it amends, including
            earlier years. It must match one original report for the same reporting period.
            Only figures with the same SEC concept, unit and exact period are replaced.
            An amendment that shows no figures, such as one that only adds governance information,
            replaces nothing. When comparing report dates, a matched amendment takes its
            original&rsquo;s date; otherwise it keeps its own. Two amendments of one report that
            disagree remain a conflict.
          </li>
          <li>
            When the year&rsquo;s own report has no figure, because it predates the SEC&rsquo;s
            machine-readable data or labels the figure in a way ThesisTrace does not read, the
            preferred SEC concept for that figure is considered first. Among reports using that
            concept, the earliest later report that shows it wins. That is the closest to the figure as first
            reported, and it is the one printed beside the following year&rsquo;s figures under the
            same accounting, so a year-over-year change compares like with like.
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

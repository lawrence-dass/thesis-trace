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
          When those reports disagree, ThesisTrace chooses one figure by these rules, in order:
        </p>
        <ol className="list-decimal space-y-2 pl-5">
          <li>The year&rsquo;s own annual report wins over any later report that repeats it.</li>
          <li>
            An amended report replaces the report it amends, for every year that report shows, not
            only its own. An amendment that shows no figures, such as one that only adds governance
            information, replaces nothing.
          </li>
          <li>
            When the year&rsquo;s own report has no figure, because it predates the SEC&rsquo;s
            machine-readable data or labels the figure in a way ThesisTrace does not read, the
            earliest later report that shows it wins. That is the closest to the figure as first
            reported, and it is the one printed beside the following year&rsquo;s figures under the
            same accounting, so a year-over-year change compares like with like.
          </li>
          <li>
            If the rules still cannot choose, for example two reports filed on the same day disagree,
            the figure is left blank and the company&rsquo;s report shows a data-quality warning.
            ThesisTrace never guesses.
          </li>
        </ol>
      </Card>
    </section>
  );
}

// A non-filing source a component used (Ops 17, AD-19): the fiscal-year-end close from
// Tiingo, or the Bank of Canada rate that converted it. Same outline as CitationChip so
// the two read as one family of references, but NOT a link and no external-link icon:
// neither source publishes a page per date, and the chip must never look like an SEC
// filing. The value the scorer multiplied is in the tooltip, printed as the API sent it.

export type MarketSourceData = {
  kind: "market_price" | "fx_rate";
  source: string;
  date: string;
  value_display: string;
};

export const MARKET_SOURCE_LABEL: Record<string, string> = {
  tiingo: "Tiingo close",
  bank_of_canada: "Bank of Canada rate",
};

const WHAT: Record<MarketSourceData["kind"], string> = {
  market_price: "Fiscal-year-end closing price",
  fx_rate: "Exchange rate used to convert that price",
};

export function MarketSourceChip({ source }: { source: MarketSourceData }) {
  const label = MARKET_SOURCE_LABEL[source.source] ?? source.source;
  return (
    <span
      data-market-source={source.kind}
      title={`${WHAT[source.kind]}: ${source.value_display} (${label}, ${source.date}). Market data, not an SEC filing.`}
      className="inline-flex max-w-full flex-wrap items-center gap-1 rounded-[var(--radius-chip)] border border-dashed border-[var(--color-border)] px-2 py-0.5 text-[var(--text-caption)] text-[var(--color-ink-faint)]"
    >
      <span>{label}</span>
      <span aria-hidden>·</span>
      <span className="font-mono tabular-nums">{source.date}</span>
    </span>
  );
}

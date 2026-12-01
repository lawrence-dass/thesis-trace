/** @vitest-environment jsdom */

// Ops 11. Codex review of #172:
// - round 1, finding 1: the changes panel formatted aggregate scores itself
//   (toLocaleString), so an Altman 2.512345 read "2.51" in the headline and "2.512345"
//   here. It now prints the API's per-side strings.
// - round 2, finding 3: toContain("2.40") also matched "2.401234", so reverting only
//   the PRIOR side to num() went unnoticed. Each side's exact text is asserted now.
// - round 2, finding 1: when both sides round alike, the exact values must be visible,
//   not hover-only, and screen readers get a plain sentence.

import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { WhatChanged, type Changes, type FactChange, type RunChange, type SignalChange } from "./WhatChanged";

afterEach(cleanup);

function run(overrides: Partial<RunChange> = {}): RunChange {
  return {
    model: "altman",
    fiscal_year: 2025,
    kinds: ["aggregate_change"],
    prior_accession_number: "0000000001-25-000001",
    current_accession_number: "0000000001-25-000002",
    prior_aggregate: 2.401234,
    current_aggregate: 2.512345,
    prior_display: "2.40",
    current_display: "2.51",
    prior_band_label: "Grey",
    current_band_label: "Grey",
    signal_changes: [],
    fact_changes: [],
    version_caveat: null,
    ...overrides,
  };
}

function changes(r: RunChange): Changes {
  return { state: "ok", comparison_state: "changes", since: "2025-01-01", since_basis: "explicit", run_changes: [r] };
}

/** The visible from/to text and the screen-reader sentence of the one Score line. */
function scoreLine(r: RunChange) {
  const { container } = render(<WhatChanged changes={changes(r)} cik="0000000001" />);
  const line = container.querySelector<HTMLElement>("[data-score-line]");
  if (!line) throw new Error("no Score line rendered");
  const visible = line.querySelector<HTMLElement>("[aria-hidden] .line-through")?.parentElement;
  return {
    line,
    from: visible?.querySelector(".line-through")?.textContent,
    to: visible?.querySelector(".font-semibold")?.textContent,
    spoken: line.querySelector(".sr-only")?.textContent,
  };
}

describe("WhatChanged score transition", () => {
  it("prints the API's display string on EACH side, with the exact pair on hover", () => {
    const s = scoreLine(run());
    expect(s.from).toBe("2.40");
    expect(s.to).toBe("2.51");
    expect(s.line.getAttribute("title")).toBe("2.401234 → 2.512345");
  });

  it("gives screen readers a plain from/to sentence with the exact values", () => {
    expect(scoreLine(run()).spoken).toBe("Score changed from 2.401234 to 2.512345.");
  });

  it("shows the exact values visibly when both sides round to the same string", () => {
    const s = scoreLine(
      run({ prior_aggregate: 2.401234, current_aggregate: 2.401235, prior_display: "2.40", current_display: "2.40" }),
    );
    expect(s.from).toBe("2.401234");
    expect(s.to).toBe("2.401235");
  });

  it("keeps the rounded strings when the score did not move at all", () => {
    const s = scoreLine(
      run({ prior_aggregate: 2.4, current_aggregate: 2.4, prior_display: "2.40", current_display: "2.40" }),
    );
    expect([s.from, s.to]).toEqual(["2.40", "2.40"]);
  });

  it("falls back to the exact value on each side, never a re-rounded one, for an older API", () => {
    const s = scoreLine(run({ prior_display: undefined, current_display: undefined }));
    expect([s.from, s.to]).toEqual(["2.401234", "2.512345"]);
  });

  it("shows a dash for a side with no score", () => {
    const s = scoreLine(run({ prior_aggregate: null, prior_display: null }));
    expect([s.from, s.to]).toEqual(["—", "2.51"]);
    expect(s.spoken).toBe("Score changed from — to 2.512345.");
  });
});

// Ops 15: the panel reads in words. Every fixture is a real OTEX row from the dev store,
// the only dev filer with changes (2026-12-01); every expected string is a literal.
describe("WhatChanged reads in words (Ops 15)", () => {
  const OTEX_CIK = "0001002638";

  function sigChange(signal_key: string, kind: string, prior_value: number | null, current_value: number | null): SignalChange {
    return { kind, signal_key, prior_status: "pass", current_status: "pass", prior_value, current_value };
  }

  const SGAI = run({
    model: "beneish", fiscal_year: 2025, kinds: ["signal_value_change"],
    signal_changes: [sigChange("sgai", "signal_value_change", 0.827624, 0.97054)],
  });
  const X4_LOST = run({
    model: "altman", fiscal_year: 2011, kinds: ["coverage_lost"],
    signal_changes: [sigChange("x4_market_value_equity", "coverage_lost", 1.445447, null)],
  });
  const DILUTION_GAINED = run({
    model: "piotroski", fiscal_year: 2009, kinds: ["coverage_gained"],
    signal_changes: [sigChange("shares_not_diluted", "coverage_gained", null, null)],
  });
  const SHARES_FACT: FactChange = {
    kind: "fact_change",
    signal_key: "shares_not_diluted",
    canonical_concept: "shares_outstanding",
    prior_value: 52030,
    current_value: 52716751,
    prior_provenance: { accession_number: "0001193125-09-179839", canonical_concept: "shares_outstanding", fiscal_year: 2009 },
    current_provenance: { accession_number: "0001193125-10-193608", canonical_concept: "shares_outstanding", fiscal_year: 2009 },
  };
  const SHARES = run({ model: "piotroski", fiscal_year: 2010, kinds: ["fact_change"], fact_changes: [SHARES_FACT] });

  function panel(...runs: RunChange[]) {
    const { container } = render(
      <WhatChanged
        changes={{ state: "ok", comparison_state: "changes", since: "2025-01-01", since_basis: "explicit", run_changes: runs }}
        cik={OTEX_CIK}
      />,
    );
    return container;
  }
  const signalRow = (c: HTMLElement) => c.querySelector<HTMLElement>("[data-signal-row]");
  /** The row's words without Term's definition note, which sits in the DOM collapsed. */
  const rowText = (row: HTMLElement | null) => {
    const copy = row?.cloneNode(true) as HTMLElement | undefined;
    copy?.querySelectorAll('[role="note"]').forEach((n) => n.remove());
    return copy?.textContent;
  };
  const factRow = (c: HTMLElement) => c.querySelector<HTMLElement>("[data-fact-row]");
  const chips = (c: HTMLElement) =>
    [...(factRow(c)?.querySelectorAll<HTMLAnchorElement>("a") ?? [])].map((a) => [a.textContent, a.getAttribute("href")]);

  it("names a moved signal in words, keeping its numbers", () => {
    const row = signalRow(panel(SGAI));
    expect(rowText(row)).toBe("SG&A Ratio0.827624→0.97054");
    expect(row?.firstElementChild?.className).not.toContain("font-mono"); // a name, not a code
  });

  it("keeps the signal's definition one click away, as on the model card", () => {
    const row = signalRow(panel(SGAI));
    const button = row?.querySelector<HTMLButtonElement>("button[aria-expanded]");
    if (!button) throw new Error("SG&A Ratio has no definition button");
    fireEvent.click(button);
    expect(row?.querySelector('[role="note"]')?.textContent).toContain(
      "SG&A Index — year-over-year change in SG&A expense relative to sales.",
    );
  });

  it("names lost and gained coverage in words", () => {
    expect(rowText(signalRow(panel(X4_LOST)))).toBe("Market Value of EquityData no longer available");
    cleanup();
    expect(rowText(signalRow(panel(DILUTION_GAINED)))).toBe("No Share DilutionData now available");
  });

  it("names a source figure in words, and its chips say only which filing", () => {
    const c = panel(SHARES);
    expect(factRow(c)?.querySelector("span")?.textContent).toBe("Shares outstanding");
    expect(chips(c)).toEqual([
      ["Was·FY2009", "https://www.sec.gov/Archives/edgar/data/1002638/000119312509179839/"],
      ["Now·FY2009", "https://www.sec.gov/Archives/edgar/data/1002638/000119312510193608/"],
    ]);
  });

  it("names a chip's concept when it differs from its row's", () => {
    const c = panel(
      run({
        model: "piotroski", fiscal_year: 2010, kinds: ["fact_change"],
        fact_changes: [{
          ...SHARES_FACT,
          canonical_concept: "long_term_debt",
          prior_provenance: { ...SHARES_FACT.prior_provenance!, canonical_concept: "total_liabilities" },
          current_provenance: { ...SHARES_FACT.current_provenance!, canonical_concept: null },
        }],
      }),
    );
    expect(chips(c).map(([text]) => text)).toEqual(["Was · Total liabilities·FY2009", "Now·FY2009"]);
  });

  it("falls back to the raw name for a key or concept no map knows", () => {
    const c = panel(
      run({
        model: "piotroski", fiscal_year: 2010, kinds: ["signal_value_change", "fact_change"],
        signal_changes: [sigChange("future_signal", "signal_value_change", 1, 2)],
        fact_changes: [{
          ...SHARES_FACT,
          canonical_concept: "future_concept",
          prior_provenance: { ...SHARES_FACT.prior_provenance!, canonical_concept: "other_concept" },
        }],
      }),
    );
    expect(rowText(signalRow(c))).toBe("future_signal1→2");
    expect(factRow(c)?.querySelector("span")?.textContent).toBe("future_concept");
    expect(chips(c).map(([text]) => text)).toEqual(["Was · other_concept·FY2009", "Now · Shares outstanding·FY2009"]);
  });

  it("shows no raw signal key or concept anywhere in the panel", () => {
    const text = panel(SGAI, X4_LOST, DILUTION_GAINED, SHARES).textContent ?? "";
    for (const raw of ["sgai", "x4_market_value_equity", "shares_not_diluted", "shares_outstanding", "was:", "now:"]) {
      expect(text).not.toContain(raw);
    }
  });
});

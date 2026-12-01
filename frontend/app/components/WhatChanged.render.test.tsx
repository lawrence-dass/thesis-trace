/** @vitest-environment jsdom */

// Ops 11. Codex review of #172:
// - round 1, finding 1: the changes panel formatted aggregate scores itself
//   (toLocaleString), so an Altman 2.512345 read "2.51" in the headline and "2.512345"
//   here. It now prints the API's per-side strings.
// - round 2, finding 3: toContain("2.40") also matched "2.401234", so reverting only
//   the PRIOR side to num() went unnoticed. Each side's exact text is asserted now.
// - round 2, finding 1: when both sides round alike, the exact values must be visible,
//   not hover-only, and screen readers get a plain sentence.

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { WhatChanged, type Changes, type RunChange } from "./WhatChanged";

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

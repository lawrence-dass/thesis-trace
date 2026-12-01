/** @vitest-environment jsdom */

// Ops 11, Codex review round 1, finding 1: the changes panel still formatted
// aggregate scores itself (toLocaleString), so an Altman 2.512345 read "2.51" in
// the headline and "2.512345" here. It now prints the API's per-side strings.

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

function scoreLine(container: HTMLElement): HTMLElement {
  const line = [...container.querySelectorAll("p")].find((p) => p.textContent?.startsWith("Score"));
  if (!line) throw new Error("no Score line rendered");
  return line;
}

describe("WhatChanged score transition", () => {
  it("prints the API's display strings, with the exact pair on hover", () => {
    const { container } = render(<WhatChanged changes={changes(run())} cik="0000000001" />);
    const line = scoreLine(container);
    expect(line.textContent).toContain("2.40");
    expect(line.textContent).toContain("2.51");
    expect(line.textContent).not.toContain("2.512345");
    expect(line.getAttribute("title")).toBe("2.401234 → 2.512345");
  });

  it("falls back to the exact value, never a re-rounded one, for an older API", () => {
    const old = run({ prior_display: undefined, current_display: undefined });
    const { container } = render(<WhatChanged changes={changes(old)} cik="0000000001" />);
    const line = scoreLine(container);
    expect(line.textContent).toContain("2.512345");
    expect(line.textContent).not.toMatch(/2\.51(?!2)/);
  });

  it("shows a dash for a side with no score", () => {
    const added = run({ prior_aggregate: null, prior_display: null });
    const { container } = render(<WhatChanged changes={changes(added)} cik="0000000001" />);
    expect(scoreLine(container).textContent).toContain("—");
  });
});

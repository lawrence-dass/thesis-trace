/** @vitest-environment jsdom */

// Ops 10. reverse_dcf_v2.yaml says each rationale "is rendered verbatim on
// /methodology". Nothing checked that claim, and for three stories it was false. The
// fixture is the exact API payload; the backend pins fixture == payload
// (test_reverse_dcf_methodology_fixture_matches_the_payload), so the claim is now
// tested end to end.

import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "./reverseDcfMethodology.fixture.json";
import { collapse, percent, ReverseDcfMethodology } from "./ReverseDcfMethodology";

// vi.mock is hoisted above every import and const, so the mock fn must be too.
const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }));
vi.mock("../../lib/api", () => ({ apiGet }));

afterEach(cleanup);

/** Every published sentence the spec promises a reader (AC 2). */
function publishedTexts(): string[] {
  return [
    fixture.description,
    fixture.attribution,
    fixture.authorship.statement,
    fixture.comparison.rationale,
    ...Object.values(fixture.assumptions).map((a) => a.rationale),
    ...fixture.caveats.map((c) => c.rationale),
  ].map(collapse);
}

function pageText(container: HTMLElement): string {
  return collapse(container.textContent ?? "");
}

describe("ReverseDcfMethodology", () => {
  it("renders every published rationale verbatim", () => {
    const { container } = render(<ReverseDcfMethodology m={fixture} />);
    const text = pageText(container);
    const missing = publishedTexts().filter((t) => !text.includes(t));
    expect(missing).toEqual([]);
  });

  it("fails the check when a rationale is dropped", () => {
    // Guards the guard: an assertion that cannot fail proves nothing.
    const withoutA3 = structuredClone(fixture);
    withoutA3.assumptions.discount_rate.rationale = "";
    const { container } = render(<ReverseDcfMethodology m={withoutA3} />);
    expect(pageText(container)).not.toContain(collapse(fixture.assumptions.discount_rate.rationale));
  });

  it("has one table row per published assumption, in payload order", () => {
    const { container } = render(<ReverseDcfMethodology m={fixture} />);
    const rows = [...container.querySelectorAll("tr[data-assumption]")].map((r) => r.getAttribute("data-assumption"));
    expect(rows).toEqual(Object.keys(fixture.assumptions));
  });

  it("builds each choice cell from published fields", () => {
    const { container } = render(<ReverseDcfMethodology m={fixture} />);
    const choice = (key: string) =>
      collapse(container.querySelector(`tr[data-assumption="${key}"] td:nth-child(2)`)?.textContent ?? "");
    expect(choice("forecast_horizon")).toBe("5 years");
    expect(choice("terminal_value_method")).toBe("Grows forever at 2.5%");
    expect(choice("discount_rate")).toMatch(/^10%, your setting/);
    expect(choice("discount_rate")).toContain("Convention");
    expect(choice("sensitivity_axes")).toBe("Discount rate × Long-run growth");
  });

  it("still renders an assumption it has no label for", () => {
    const withNew = structuredClone(fixture) as typeof fixture & {
      assumptions: Record<string, { rationale: string }>;
    };
    withNew.assumptions.exit_multiple = { rationale: "A sixth assumption nobody planned for." };
    const { container } = render(<ReverseDcfMethodology m={withNew} />);
    const row = container.querySelector('tr[data-assumption="exit_multiple"]');
    expect(row?.textContent).toContain("exit_multiple");
    expect(row?.textContent).toContain("A sixth assumption nobody planned for.");
  });

  it("heads each caveat with its published applies_when, verbatim", () => {
    const { container } = render(<ReverseDcfMethodology m={fixture} />);
    const text = pageText(container);
    for (const c of fixture.caveats) expect(text).toContain(`…${collapse(c.applies_when)}`);
    // Found rendering the page: "Read it with care when… …when the filer" said "when" twice.
    expect(text).not.toContain("…when");
  });

  it("states the solver's search range", () => {
    const { container } = render(<ReverseDcfMethodology m={fixture} />);
    expect(pageText(container)).toContain("between −50% and +100% a year");
  });
});

describe("percent", () => {
  it.each([
    ["0.025", false, "2.5%"],
    ["0.10", false, "10%"],
    ["0.07", false, "7%"],
    ["-0.50", true, "−50%"],
    ["1.00", true, "+100%"],
    ["0", true, "0%"],
  ])("%s → %s", (input, signed, expected) => {
    expect(percent(input, signed)).toBe(expected);
  });

  it("returns the input unchanged when it is not a number", () => {
    expect(percent("n/a")).toBe("n/a");
  });
});

describe("MethodologyPage", () => {
  // Braces matter: vitest calls a function RETURNED from beforeEach as a teardown,
  // and mockReset() returns the mock, so the bare arrow called apiGet() after each test.
  beforeEach(() => {
    apiGet.mockReset();
  });

  async function renderPage(model: string) {
    const { default: MethodologyPage } = await import("./page");
    const element = await MethodologyPage({ params: Promise.resolve({ model }) });
    return render(element);
  }

  it("renders the reverse DCF sections from the API payload", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/api/methodology/reverse_dcf") return fixture;
      throw new Error(`unexpected ${path}`);
    });
    const { container } = await renderPage("reverse_dcf");
    const text = pageText(container);
    expect(text).toContain("What we assumed, and why");
    expect(publishedTexts().filter((t) => !text.includes(t))).toEqual([]);
    // The description renders once, not once from the page and once from the section.
    expect(text.split(collapse(fixture.description)).length - 1).toBe(1);
  });

  it("leaves an academic model's page without the reverse DCF sections", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/api/methodology/piotroski") {
        return {
          state: "ok",
          model: "piotroski",
          formula_version: "piotroski_v1",
          description: "Nine binary signals.",
          inputs: ["net_income"],
          signals: [],
          derivations: [],
        };
      }
      throw new Error("worked example unavailable");
    });
    const { container } = await renderPage("piotroski");
    const text = pageText(container);
    expect(text).toContain("Nine binary signals.");
    expect(text).toContain("Inputs (canonical concepts)");
    for (const heading of ["What we assumed, and why", "Read it with care when", "Not a valuation."]) {
      expect(text).not.toContain(heading);
    }
  });
});

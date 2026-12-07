/** @vitest-environment jsdom */

// Ops 30 (#219): a methodology page names its model, never the machine key. Every
// expected name is a literal, never read back from MODEL_LABEL.

import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { modelLabel } from "../../lib/modelLabels";
import fixture from "./reverseDcfMethodology.fixture.json";

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }));
vi.mock("../../lib/api", () => ({ apiGet }));

afterEach(cleanup);
beforeEach(() => {
  apiGet.mockReset();
});

// The worked example renders only when the methodology lists at least one signal.
function academic(model: string) {
  return {
    state: "ok", model, formula_version: `${model}_v1`, description: "d", inputs: [],
    signals: [{ key: "s1", description: "d" }], derivations: [],
  };
}

function overview(model: string) {
  return {
    state: "ok",
    ticker: "QSR",
    name: "Restaurant Brands International",
    verdict: [{ model, fiscal_year: 2025 }],
    scores: [{ model, fiscal_year: 2025, aggregate_value: 7, applicability: "applicable", caveat_reason: null,
      signals: [{ signal_key: "s1", status: "pass", value: 1 }] }],
  };
}

async function renderPage(model: string) {
  const { default: MethodologyPage } = await import("./page");
  return render(await MethodologyPage({ params: Promise.resolve({ model }) }));
}

const heading = (c: HTMLElement) => c.querySelector("h1")?.textContent;

describe("a methodology page names its model (Ops 30)", () => {
  it.each([
    ["piotroski", "Piotroski F-Score"],
    ["altman", "Altman Z-Score"],
    ["beneish", "Beneish M-Score"],
    ["sloan", "Sloan Accruals"],
  ])("%s: heading and worked-example total", async (model, name) => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === `/api/methodology/${model}`) return academic(model);
      if (path === "/api/companies/QSR/overview") return overview(model);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = await renderPage(model);
    expect(heading(container)).toBe(name);
    const total = [...container.querySelectorAll("p")].find((p) => p.textContent?.startsWith("= 7"));
    expect(total?.textContent).toBe(`= 7 — ${name}, as shown on QSR’s report for this year.`);
    expect(container.textContent).not.toContain(`${model} score`);
  });

  it("reverse_dcf: Reverse DCF", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/api/methodology/reverse_dcf") return fixture;
      throw new Error(`unexpected ${path}`);
    });
    expect(heading((await renderPage("reverse_dcf")).container)).toBe("Reverse DCF");
  });

  it("an unknown key keeps its key as the heading, never blank", async () => {
    apiGet.mockImplementation(async () => ({ state: "not_available", model: "nope" }));
    expect(heading((await renderPage("nope")).container)).toBe("nope");
  });

  it("a known model with no methodology served still shows its name", async () => {
    // The unknown-key case above cannot tell a labelled heading from a raw one.
    apiGet.mockImplementation(async () => ({ state: "not_available", model: "altman" }));
    expect(heading((await renderPage("altman")).container)).toBe("Altman Z-Score");
  });

  it("a key that names an Object property is still just a key", () => {
    expect(modelLabel("constructor")).toBe("constructor");
    expect(modelLabel("toString")).toBe("toString");
  });
});

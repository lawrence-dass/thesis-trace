/** @vitest-environment jsdom */

// Ops 39b (#244): the report's first sentence naming the models says the Piotroski score
// is ThesisTrace's adaptation, and links to the methodology section that says how. Only
// that one sentence carries the phrase; later mentions keep the short name.

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CompanyPage from "./page";

function verdict(model: string) {
  return {
    model, fiscal_year: 2025, aggregate_value: 7, applicability: "computed",
    caveat_reason: null, band_label: "Middle", missing_signals: [],
  };
}

function overview(models: string[]) {
  return {
    state: "ok", generation: "g", cik: "0000021344", ticker: "KO", name: "Coca-Cola",
    verdict: models.map(verdict), scores: [],
  };
}

function stubApi(body: object) {
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    const payload = path.endsWith("/overview") ? body
      : path.endsWith("/changes") ? { state: "ok", generation: "g", comparison_state: "no_prior_state" }
        : path.endsWith("/citations") ? { state: "ok", generation: "g", facts: [], filings: {}, rules: {} }
          : {};
    return new Response(JSON.stringify(payload), { status: 200 });
  }));
}

beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", class {
    observe() {}
    disconnect() {}
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function renderReport() {
  return render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
}

describe("the report says the F-Score is adapted (Ops 39b)", () => {
  it("names the adaptation once, linked to the methodology section", async () => {
    stubApi(overview(["piotroski", "altman"]));
    const { container } = await renderReport();
    const note = screen.getByTestId("piotroski-adaptation");
    expect(note.textContent).toBe(
      "The Piotroski score is a ThesisTrace adaptation of the Piotroski F-Score: two of its variable definitions differ from the paper.",
    );
    const link = screen.getByRole("link", { name: "ThesisTrace adaptation of the Piotroski F-Score" });
    expect(link.getAttribute("href")).toBe("/methodology/piotroski#adaptation");
    expect(container.textContent?.match(/ThesisTrace adaptation/g)).toHaveLength(1);
  });

  it("says nothing when the page has no Piotroski score", async () => {
    stubApi(overview(["altman"]));
    await renderReport();
    expect(screen.queryByTestId("piotroski-adaptation")).toBeNull();
  });
});

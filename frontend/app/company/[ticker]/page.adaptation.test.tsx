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

function overview(models: string[], range = false) {
  return {
    state: "ok", generation: "g", cik: "0000021344", ticker: "KO", name: "Coca-Cola",
    verdict: models.map((model) => range && model === "piotroski"
      ? {
          ...verdict(model), aggregate_value: null, applicability: "insufficient_data",
          missing_signals: ["roa_increasing"],
          score_range: {
            low: 7, high: 8, passed: 7, failed: 1, unavailable: 1,
            unavailable_signals: ["roa_increasing"],
          },
        }
      : verdict(model)),
    scores: [],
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
  it.each([
    { year: "complete", range: false },
    { year: "range", range: true },
  ])("introduces the adaptation before the verdict for a $year year", async ({ range }) => {
    stubApi(overview(["piotroski", "altman"], range));
    const { container } = await renderReport();
    const note = screen.getByTestId("piotroski-adaptation");
    expect(note.textContent).toBe(
      "This report uses the ThesisTrace adaptation of the Piotroski F-Score.",
    );
    const link = screen.getByRole("link", { name: "ThesisTrace adaptation of the Piotroski F-Score" });
    expect(link.getAttribute("href")).toBe("/methodology/piotroski#adaptation");
    const axis = screen.getByRole("link", { name: /^Piotroski:/ });
    expect(note.compareDocumentPosition(axis) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("Piotroski F-Score", { exact: true })).toBeTruthy();
    expect(container.textContent?.match(/ThesisTrace adaptation/g)).toHaveLength(1);
  });

  it("says nothing when the page has no Piotroski score", async () => {
    stubApi(overview(["altman"]));
    await renderReport();
    expect(screen.queryByTestId("piotroski-adaptation")).toBeNull();
  });
});

/** @vitest-environment jsdom */

// Ops 39b (#244): the Piotroski methodology page says where ThesisTrace departs from the
// paper, with a Zoetis example a reader can reproduce. Every expected string is a
// literal; the backend's test_piotroski_adaptation.py pins the same ZTS figures against
// the scorer itself.

import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }));
vi.mock("../../lib/api", () => ({ apiGet }));

afterEach(cleanup);
beforeEach(() => {
  apiGet.mockReset();
  apiGet.mockImplementation(async (path: string) => {
    const model = path.split("/").pop();
    if (path.startsWith("/api/methodology/")) {
      return {
        state: "ok", model, formula_version: `${model}_v2`, description: "d", inputs: [],
        signals: [{ key: "s1", description: "d" }], derivations: [],
      };
    }
    if (path === "/api/companies/QSR/overview") return { state: "unavailable" };
    throw new Error(`unexpected ${path}`);
  });
});

async function renderPage(model: string) {
  const { default: MethodologyPage } = await import("./page");
  return render(await MethodologyPage({ params: Promise.resolve({ model }) }));
}

describe("the Piotroski adaptation section (Ops 39b)", () => {
  it("is anchored, headed and names every adapted test", async () => {
    const { container } = await renderPage("piotroski");
    const section = container.querySelector("section#adaptation");
    expect(section).not.toBeNull();
    expect(section!.querySelector("h2")?.textContent).toBe("How ThesisTrace adapts the F-Score");
    const text = section!.textContent ?? "";
    expect(text).toContain("Its adaptation uses closing total assets, the net change in shares outstanding and reported net income.");
    for (const key of [
      "roa_positive", "roa_increasing", "accruals", "leverage_decreasing",
      "asset_turnover_increasing", "shares_not_diluted",
    ]) {
      expect(text).toContain(key);
    }
  });

  it("gives the Zoetis FY2025 figures both ways", async () => {
    const { container } = await renderPage("piotroski");
    const text = container.querySelector("section#adaptation")!.textContent ?? "";
    for (const figure of [
      "$2,486M", "$2,673M", "$14,237M", "$15,467M", "$14,286M",
      "17.46%", "17.28%", "17.40%", "18.78%",
    ]) {
      expect(text).toContain(figure);
    }
    expect(text).toContain("20 of the 168 company-years");
  });

  it.each(["altman", "beneish", "sloan"])("%s has no adaptation section", async (model) => {
    const { container } = await renderPage(model);
    expect(container.querySelector("section#adaptation")).toBeNull();
  });
});

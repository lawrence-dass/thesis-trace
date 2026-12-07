/** @vitest-environment jsdom */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CompanyPage from "./page";

const ACCESSION = "0001628280-26-010047";
const OVERVIEW = {
  state: "ok", generation: "after-correction", cik: "0000021344", ticker: "KO", name: "Coca-Cola",
  scores: [{
    model: "piotroski", category: "quality_health", fiscal_year: 2025,
    aggregate_value: 1, applicability: "computed", caveat_reason: null, signal_kind: "condition",
    signals: [{
      signal_key: "roa_positive", status: "pass", value: 200,
      provenance: [{ accession_number: ACCESSION, canonical_concept: "net_income", fiscal_year: 2025 }],
    }],
  }],
};
const MAP = {
  state: "ok", generation: "after-correction",
  facts: [{
    canonical_concept: "net_income", fiscal_year: 2025, accession_number: ACCESSION,
    value: 200, unit: "USD", derivation: null, source_tag: "us-gaap:NetIncomeLoss", restated: false,
  }],
  filings: {
    [ACCESSION]: {
      form_type: "10-K", filing_date: "2026-02-20", fiscal_year: 2025, fiscal_year_end: "2025-12-31",
      primary_document: "ko-20251231.htm", is_inline_xbrl: true,
    },
  },
  rules: {},
};

function responses({
  overview = OVERVIEW,
  changes = { state: "ok", generation: "after-correction", comparison_state: "no_prior_state" },
  citations = MAP,
  citationsFail = false,
  changesFail = false,
}: {
  overview?: object;
  changes?: object;
  citations?: object;
  citationsFail?: boolean;
  changesFail?: boolean;
} = {}) {
  const fetcher = vi.fn<(input: string, init?: RequestInit) => Promise<Response>>(async (input) => {
    const path = new URL(input).pathname;
    if ((citationsFail && path.endsWith("/citations")) || (changesFail && path.endsWith("/changes"))) {
      throw new Error("API asleep");
    }
    const body = path.endsWith("/overview") ? overview
      : path.endsWith("/changes") ? changes
        : path.endsWith("/citations") ? citations : {};
    return new Response(JSON.stringify(body), { status: 200 });
  });
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

async function openSource() {
  render(await CompanyPage({ params: Promise.resolve({ ticker: "KO" }) }));
  fireEvent.click(screen.getByRole("button", { name: /Net income.*FY2025/ }));
  return screen.getByRole("dialog");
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

describe("company page citation snapshots", () => {
  it("rejects an older cached map even when its accession matches the refreshed report", async () => {
    responses({ citations: {
      ...MAP, generation: "before-correction", facts: [{ ...MAP.facts[0], value: 100 }],
    } });
    const card = await openSource();
    expect(card.textContent).not.toContain("100 USD");
    expect(card.textContent).toContain("details couldn't be loaded");
    expect(card.querySelector("a")?.getAttribute("href")).toBe(
      "https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/",
    );
    expect(screen.getByRole("heading", { name: "Coca-Cola" })).toBeTruthy();
  });

  it("keeps the card's value and main document when all cached generations agree", async () => {
    const fetcher = responses();
    const card = await openSource();
    expect(card.textContent).toContain("200 USD");
    expect(card.querySelector("a")?.getAttribute("href")).toBe(
      "https://www.sec.gov/ix?doc=/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm",
    );
    // Keep the existing last-good-response cache policy; matching must not require
    // bypassing it and reintroduce a live API round trip on every visit.
    expect(fetcher.mock.calls.every((call) => (
      (call[1] as { next?: { revalidate?: number } } | undefined)?.next?.revalidate === 3600
    ))).toBe(true);
  });

  it("rejects a map matching overview when successful changes came from another generation", async () => {
    responses({ changes: { state: "ok", generation: "before-correction", comparison_state: "no_prior_state" } });
    const card = await openSource();
    expect(card.textContent).not.toContain("200 USD");
    expect(card.textContent).toContain("details couldn't be loaded");
  });

  it.each([
    { overview: { ...OVERVIEW, generation: undefined } },
    { citations: { ...MAP, generation: undefined } },
    { changes: { state: "ok", comparison_state: "no_prior_state" } },
    { overview: { ...OVERVIEW, generation: "" }, citations: { ...MAP, generation: "" } },
  ])("falls back for cached responses without a trustworthy generation: %j", async (body) => {
    responses(body);
    const card = await openSource();
    expect(card.textContent).not.toContain("200 USD");
    expect(card.textContent).toContain("details couldn't be loaded");
  });

  it("keeps overview-matched cards when the supplementary changes fetch fails", async () => {
    responses({ changesFail: true });
    expect((await openSource()).textContent).toContain("200 USD");
  });

  it("keeps the report and filing-only cards when the map fetch fails", async () => {
    responses({ citationsFail: true });
    const card = await openSource();
    expect(card.textContent).not.toContain("200 USD");
    expect(card.textContent).toContain("details couldn't be loaded");
    expect(screen.getByRole("heading", { name: "Coca-Cola" })).toBeTruthy();
  });

  it("starts overview, changes and citations before overview resolves", async () => {
    const called: string[] = [];
    let resolveOverview!: (response: Response) => void;
    const overview = new Promise<Response>((resolve) => { resolveOverview = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (input: string) => {
      const path = new URL(input).pathname;
      called.push(path);
      return path.endsWith("/overview") ? overview : new Response("{}");
    }));
    const page = CompanyPage({ params: Promise.resolve({ ticker: "KO" }) });
    await Promise.resolve();
    const initial = [...called];
    // Resolve even if the assertion fails, leaving no pending page execution.
    resolveOverview(new Response(JSON.stringify({ state: "not_available" })));
    await page;
    expect(initial).toEqual([
      "/api/companies/KO/overview", "/api/companies/KO/changes", "/api/companies/KO/citations",
    ]);
  });
});

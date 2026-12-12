import { afterEach, describe, expect, it, vi } from "vitest";

// React's cache() memoizes only inside a server request; outside one it calls through,
// so every requestReads() would be a new empty map. Memoize it here like one request.
vi.mock("react", async (importOriginal) => {
  const react = await importOriginal<typeof import("react")>();
  return {
    ...react,
    cache: <T,>(fn: () => T) => {
      let value: T | undefined;
      return () => (value ??= fn());
    },
  };
});

import { formatReads, READ_STAMP_ID } from "./ReadStamp";
import { apiGet, readDigest, requestReads } from "../lib/api";

// Ops 47 (#255): scripts/prod_warm.py parses this stamp and hashes the API's bytes the
// same way. The digest literal is pinned in backend/tests/test_prod_warm.py too.
describe("read stamp", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hashes a body exactly as the warm script does, non-ASCII included", () => {
    expect(readDigest('{"name":"Nestlé","value":1.5}')).toBe("501392197fe5addf");
  });

  it("records the digest of the exact bytes each read returned", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response('{"state":"ok"}', { status: 200 })));
    await expect(apiGet("/api/companies/KO/overview")).resolves.toEqual({ state: "ok" });
    expect(requestReads().get("/api/companies/KO/overview")).toBe("d90b46008510d950");
  });

  it("lists every read as path=digest, sorted by path", () => {
    const reads = new Map([
      ["/api/methodology/altman", "bbbb"],
      ["/api/companies/KO/overview", "aaaa"],
    ]);
    expect(formatReads(reads)).toBe("/api/companies/KO/overview=aaaa;/api/methodology/altman=bbbb");
    expect(formatReads(new Map())).toBe("");
  });

  it("keeps the id the warm script looks for", () => {
    expect(READ_STAMP_ID).toBe("tt-reads");
  });
});

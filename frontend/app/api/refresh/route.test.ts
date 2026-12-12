import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Ops 47 (#255). The route must MARK every API read stale and never delete one: a purge
// while the API slept took every page to a 500 on 2026-11-24.
const revalidateTag = vi.fn();
vi.mock("next/cache", () => ({ revalidateTag: (...args: unknown[]) => revalidateTag(...args) }));

import { POST } from "./route";
import { apiGet } from "../../lib/api";
import { isAuthorizedRefresh } from "../../lib/refreshAuth";

const post = (authorization?: string) =>
  POST(new Request("http://localhost/api/refresh", {
    method: "POST",
    headers: authorization ? { authorization } : {},
  }));

describe("isAuthorizedRefresh", () => {
  it("accepts only the exact bearer secret", () => {
    expect(isAuthorizedRefresh("Bearer s3cret", "s3cret")).toBe(true);
    expect(isAuthorizedRefresh("Bearer s3cre", "s3cret")).toBe(false);
    expect(isAuthorizedRefresh("Bearer s3cret ", "s3cret")).toBe(false);
    expect(isAuthorizedRefresh("s3cret", "s3cret")).toBe(false);
    expect(isAuthorizedRefresh("bearer s3cret", "s3cret")).toBe(false);
  });

  it("refuses everything when no secret is configured", () => {
    expect(isAuthorizedRefresh("Bearer ", "")).toBe(false);
    expect(isAuthorizedRefresh("Bearer undefined", undefined)).toBe(false);
    expect(isAuthorizedRefresh(null, "s3cret")).toBe(false);
  });
});

describe("POST /api/refresh", () => {
  beforeEach(() => revalidateTag.mockClear());
  afterEach(() => vi.unstubAllEnvs());

  it("is absent while no secret is configured", async () => {
    vi.stubEnv("REFRESH_SECRET", "");
    const res = await post("Bearer ");
    expect(res.status).toBe(404);
    expect(revalidateTag).not.toHaveBeenCalled();
  });

  it("refuses a wrong secret and marks nothing", async () => {
    vi.stubEnv("REFRESH_SECRET", "s3cret");
    expect((await post("Bearer wrong")).status).toBe(401);
    expect((await post()).status).toBe(401);
    expect(revalidateTag).not.toHaveBeenCalled();
  });

  it("marks the api tag stale with the 'max' profile, never a purge", async () => {
    vi.stubEnv("REFRESH_SECRET", "s3cret");
    const res = await post("Bearer s3cret");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ marked_stale: "api" });
    expect(revalidateTag.mock.calls).toEqual([["api", "max"]]);
  });
});

describe("apiGet", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("tags every read so the route can mark it stale", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiGet("/api/companies/KO/overview");
    expect(fetchMock.mock.calls[0][1]).toEqual({ next: { revalidate: 3600, tags: ["api"] } });
  });
});

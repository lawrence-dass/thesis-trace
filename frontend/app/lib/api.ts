// Read-API client shared by every page (AD-8: presentation only).
//
// Every API read goes through Next.js's data cache rather than straight to the
// API. The data only changes when the nightly batch pipeline runs (AD-1), so a
// visitor never needs a live round-trip, and the free-tier Render API's ~45s
// cold start stops being something a visitor can see.
//
// The pages themselves still render per request: the root layout reads the
// theme cookie server-side (see its comment for why), which rules out static
// pages. That costs a few milliseconds per render, not resilience: a cached
// response is served stale-while-revalidate, and a failed background refresh
// keeps the last good response. The build fills the cache for every covered
// company up front (company/[ticker] generateStaticParams). Verified 2026-11-24
// against a production build: with the API stopped, every page served in full.
//
// The one rule that keeps the cache clean: an UNREACHABLE API THROWS rather than
// resolving to a fallback value. A thrown fetch is never written to the cache;
// a fallback rendered as "Backend unreachable" would look like real data.
// `not_available` is not an error: it is a 200 the API returns for a ticker it
// does not cover, and pages render it as before.

import { createHash } from "node:crypto";
import { cache } from "react";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

// How long a cached response counts as fresh. After that it is still served,
// and refreshed in the background; a failed refresh keeps the old response.
export const REVALIDATE_SECONDS = 3600;

// Every read carries this tag, so a data change can end the freshness hour early
// (Ops 47, #255). Inside that hour no visit refreshes an entry, so after a rescore a
// page kept old figures for up to an hour. `app/api/refresh/route.ts` marks the tag
// stale with revalidateTag(tag, "max"): the old response is STILL SERVED while a
// background refresh replaces it, and a sleeping or down API leaves it serving.
// Never the one-argument or `expire: 0` form: that deletes the entries, and a purge
// while the API slept took every page to a 500 on 2026-11-24 (Ops 1, #160).
export const API_CACHE_TAG = "api";

// Additive on company reads. Missing on older cached responses, whose citation map
// must fall back to filing-only cards until all successful reads agree again.
export type ApiSnapshot = { generation?: string | null };

export class ApiUnavailableError extends Error {
  constructor(path: string, cause: string) {
    super(`Read API unavailable for ${path}: ${cause}`);
    this.name = "ApiUnavailableError";
  }
}

// Which response each read on this request was rendered from (Ops 47). The cache keeps
// the API's bytes, so the digest of the bytes a page used equals the digest of what the
// API serves now exactly when that read is current. `make prod-warm` compares the two
// through the page's ReadStamp. React's cache() scopes the map to one server request;
// outside a request (the build's generateStaticParams) it records nowhere.
export const requestReads = cache((): Map<string, string> => new Map());

/** First 16 hex characters of the SHA-256 of a response body; scripts/prod_warm.py
 *  computes the same over the API's bytes. */
export function readDigest(body: string): string {
  return createHash("sha256").update(body, "utf8").digest("hex").slice(0, 16);
}

export async function apiGet<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      next: { revalidate: REVALIDATE_SECONDS, tags: [API_CACHE_TAG] },
    });
  } catch (err) {
    throw new ApiUnavailableError(path, err instanceof Error ? err.message : String(err));
  }
  if (!res.ok) throw new ApiUnavailableError(path, `HTTP ${res.status}`);
  const body = await res.text();
  requestReads().set(path, readDigest(body));
  return JSON.parse(body) as T;
}

// For data a page needs at BUILD time (the landing list, the tickers to
// prerender). CI builds the app with no API running (.github/workflows/ci.yml
// sets ALLOW_OFFLINE_BUILD=1): there, and only there, an unreachable API yields
// the fallback, so the build still proves the app compiles. On Vercel the flag
// is unset, so an unreachable API fails the build — which leaves the previous
// deployment serving, instead of shipping an empty site. A sleeping free-tier
// API is not "unreachable": the request waits out the cold start and succeeds.
export async function apiGetAtBuild<T>(path: string, offlineFallback: T): Promise<T> {
  try {
    return await apiGet<T>(path);
  } catch (err) {
    if (process.env.ALLOW_OFFLINE_BUILD === "1") return offlineFallback;
    throw err;
  }
}

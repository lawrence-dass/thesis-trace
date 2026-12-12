// POST /api/refresh: end the cache's freshness hour after a data change (Ops 47, #255).
//
// Called by `make prod-warm` after a production rescore, and by the nightly pipeline.
// It MARKS every cached API read stale; it deletes nothing. The next visit to a page is
// still served the old response at once, and that visit starts a background refresh
// that replaces it (see API_CACHE_TAG in lib/api.ts). If the API is asleep or down, the
// old response keeps serving, which is the guarantee Ops 1 (#160) built the cache for.

import { revalidateTag } from "next/cache";
import { API_CACHE_TAG } from "../../lib/api";
import { isAuthorizedRefresh, REFRESH_SECRET_ENV } from "../../lib/refreshAuth";

export async function POST(request: Request): Promise<Response> {
  const secret = process.env[REFRESH_SECRET_ENV];
  // Unconfigured is indistinguishable from absent: nothing to probe.
  if (!secret) return Response.json({ error: "not found" }, { status: 404 });
  if (!isAuthorizedRefresh(request.headers.get("authorization"), secret)) {
    return Response.json({ error: "unauthorized" }, { status: 401 });
  }
  // "max": stale content may be served for up to a year while the refresh runs, so no
  // request ever blocks on the API. Never `{ expire: 0 }` or the one-argument form.
  revalidateTag(API_CACHE_TAG, "max");
  return Response.json({ marked_stale: API_CACHE_TAG });
}

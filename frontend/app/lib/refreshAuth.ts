// Who may mark the cached API reads stale (Ops 47, #255). Pure, so it is tested without a
// running server. The route is harmless even if called by anyone (it never deletes a
// response, only schedules background refreshes), but each call can wake the free-tier
// API, so it still requires the shared secret.

import { createHash, timingSafeEqual } from "node:crypto";

/** The environment variable holding the shared secret. Unset means the route is off. */
export const REFRESH_SECRET_ENV = "REFRESH_SECRET";

/** True only for `Authorization: Bearer <secret>` with the exact secret. Compared in constant
 *  time over fixed-length digests, so neither the secret's content nor its length leaks. */
export function isAuthorizedRefresh(authorization: string | null, secret: string | undefined): boolean {
  if (!secret || !authorization) return false;
  const digest = (value: string) => createHash("sha256").update(value).digest();
  return timingSafeEqual(digest(authorization), digest(`Bearer ${secret}`));
}

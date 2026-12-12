// Ops 47 (#255): which API responses this page was rendered from, for `make prod-warm`.
// Invisible and inert. One `path=digest` pair per read, `;`-separated and sorted, so the
// script can compare each against the API's current bytes. Render it AFTER the page's
// reads have resolved: a read that lands later is not in the map.

import { requestReads } from "../lib/api";

export const READ_STAMP_ID = "tt-reads";

/** `path=digest;path=digest`, sorted by path. Exported for tests. */
export function formatReads(reads: ReadonlyMap<string, string>): string {
  return [...reads.entries()]
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([path, digest]) => `${path}=${digest}`)
    .join(";");
}

export function ReadStamp() {
  return <div hidden id={READ_STAMP_ID} data-reads={formatReads(requestReads())} />;
}

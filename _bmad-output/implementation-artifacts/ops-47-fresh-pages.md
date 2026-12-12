# Ops 47: pages show the current scores after a rescore

Status: in-progress
Date: 2026-12-12
Issue: closes #255 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

After a production rescore, a company page can keep serving figures from before it. The
frontend reads the API through Next.js's data cache (`frontend/app/lib/api.ts`: 3600 s,
stale-while-revalidate, last good response kept, never purged on purpose). Seen twice:

- **2026-12-10 (Ops 42, #255):** `/company/CCJ` served an overview older than the
  2026-12-08 rescore for about 15 minutes over three loads, while the same page's explanation
  had already refreshed. The API had slept (the next GET took 43 s).
- **2026-12-12 (Ops 38 production run, this session), UTC:**
  - 16:16:54: Vercel production deploy of `60c1885`. The build fills the cache for every
    company (`generateStaticParams`) from the API as it then was: the old backend `6863ed8`
    on pre-Ops 38 data.
  - 16:22-16:24: backend deploy. Then the rescore (more than 10 minutes) and the reverse DCF.
  - About 16:37: `/company/KO` first showed the old $300.82B. After two reloads it showed
    $300.75B, matching the API.
  - About 16:38: `/company/CPB` showed FY2010-19 share-count chips with no "derived" mark
    through three loads. That is the old weighted data: the API by then returned share
    counts for FY2020-26 only, all derived. The API was awake, since CPB's overview and
    citations had both just been fetched directly.
  - 16:39:56: a plain GET of `/company/CPB` (`x-vercel-cache: MISS`, `no-store`) carried
    `shares_issued_minus_treasury` 33 times: fresh.

The page is never served stale by the CDN: it renders on every request. The stale figures
come from the data cache, entry by entry. Each API read (overview, citations, explanation,
changes, methodology) is its own entry, refreshed on its own schedule, so one page can mix
fresh and stale reads. That is how CCJ contradicted itself.

## Boundaries

- **Never purge.** No on-demand revalidation, tag invalidation or cache clear: a purge while
  the API slept took every page to a 500 on 2026-11-24. A code change to caching is in scope
  only if T1 shows the cause requires it, and must keep this rule.
- **Time-boxed cause (about 1 hour).** If the cause is not confirmed in that time, the
  finding records what was ruled in and out, and the fix proceeds on the default.
- **Read-only against production.** Warming is GETs only: the API and the public pages.

## Acceptance criteria

1. **The cause is recorded** in `engineering-findings.yaml`, confirmed or bounded by the
   time-box, using both incidents above. That includes whether the build-time fill and the
   one-hour freshness window explain them.
2. **`make prod-warm`** wakes the API, then for every covered company:
   - GETs each API read the company page makes;
   - loads `/company/<T>` until the page agrees with the API, a bounded number of times;
   - prints one line per company: agrees, or which check disagreed.

   It exits non-zero if any page still disagrees. It writes nothing and purges nothing.
3. **What "agrees" means is a stored identity, not a visual impression.** The page and the
   API are compared on the overview's formula versions and on at least one figure per
   company, so a page with fresh text and a stale chart fails.
4. **The production order includes it.** Every place that lists the production sequence ends
   with `make prod-warm` after `make prod-reverse-dcf`.
5. **The nightly pipeline is answered.** The record states how pages refresh after the
   nightly run writes new scores. If they don't refresh reliably, the nightly workflow runs
   the same warm step.
6. **Verified on production:** all 13 company pages agree with the API after `make prod-warm`,
   with no purge.
7. **Tests with literals** for the agreement check (a fresh page passes; a stale version list,
   a stale figure or a stale read fails), each confirmed by a mutation.
8. **`make check`** after the last edit.

## Tasks

- [x] T0 Record Ops 38's production run (2026-12-12) in its story file, sprint status and
      finding: all seven steps, the live figures checked, and the cache delay seen.
- [x] T1 Cause, time-boxed (AC 1). Finding `pages_lag_the_api_after_a_rescore`:
      - Confirmed: the one-hour freshness window. The frontend build runs on merge, before
        the data steps, and refills entries from pre-change data. Those then count as fresh
        and no visit replaces them.
      - Confirmed: per-read entries, so a page can mix fresh and stale reads.
      - Unproven: a refresh failing against a sleeping API.
      - Ruled out: the CDN page cache.
      - Note: Next 16's `revalidateTag(tag, "max")` marks entries stale without purging.
- [ ] T2 Design the agreement check (AC 3); decide anything blocking with Lawrence.
- [ ] T3 `make prod-warm` and its tests (AC 2, 3, 7).
- [ ] T4 Production order and nightly pipeline (AC 4, 5).
- [ ] T5 Production verification (AC 6); records.
- [ ] T6 `make check`, mutations, PR closing #255 (AC 8).

## Review focus

(written at T6)

# Ops 47: pages show the current scores after a rescore

Status: review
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

## Decisions (Lawrence, 2026-12-12)

1. **Mark stale, then warm.** Every API read carries one cache tag. A secret-protected
   route calls `revalidateTag(tag, "max")`, which marks the reads stale without purging:
   visitors keep the old copy while a background refresh replaces it, and a sleeping or
   down API leaves the old copy serving. `make prod-warm` wakes the API, calls the route,
   then loads every page until it agrees with the API. **Gate:** a local production build
   must first show pages stay up with the API stopped after the route is called (the Ops 1
   test). If they don't, fall back to waiting out the hour with no caching change.
   Rejected: waiting out the hour (slow, and nightly pages unchecked); a shorter cache
   window (12x the background refreshes, against a sleeping API).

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
- [x] T2 Decision 1 taken. **Gate passed, 2026-12-12**, on a local production build
      (`make web-build`, then the new `make web-start`), reads counted in the API's request
      log:
      - Build, then three loads of /company/KO: 4 KO reads, all from the build. Loads inside
        the hour never reached the API (T1's cause reproduced).
      - Route with a wrong secret: 401. With the right secret: 200. The next load: 8 reads,
        so every KO read refreshed.
      - API stopped, route called, KO loaded twice and CPB once: all 200 at full size (KO
        3,832,798 B as before, same `generation` 6b3b542d...), with no error text.
      - API restarted: one load caused one refresh each of overview, citations,
        explanation and changes. The stale mark survived the failed attempts. A further
        load caused none.
- [x] T3 `make prod-warm` (`scripts/prod_warm.py`) and its tests (AC 2, 3, 7).
      - **Agreement is a stamp, not a reading of the page's text (AC 3).** `apiGet` records
        a 16-hex SHA-256 of each response body per request (React `cache()`). The company
        page renders `<div hidden id="tt-reads" data-reads="path=digest;...">`, listing all
        8 reads: the 4 company reads and the 4 methodology bands. The script hashes the
        API's current bytes for the same paths. The cache stores the API's bytes unchanged,
        so the two are equal exactly when the read is current.
      - `generation` alone could not serve: it fingerprints canonical facts, and a rescore
        does not change it.
      - The API was byte-stable on all four company reads, two fetches each.
      - A non-ASCII literal (`501392197fe5addf`) is pinned in both languages' tests.
      - **Local end to end, production build:**
        - fresh build: 14 of 14 agree;
        - `make rescore ARGS=0000021344` (KO, dev): KO DISAGREES, `overview: page
          c54f2d33179097fb, API 2b6c554686076efe`, exit 1;
        - after the route marked the reads stale: agrees in round 1.
- [x] T4 Production order and nightly pipeline (AC 4, 5).
      - project-context.md: an Ops 47 learning ends the order with prod-warm and supersedes
        "load twice".
      - `pipeline.yml` runs `python3 scripts/prod_warm.py` right after the pipeline, only
        once the `REFRESH_SECRET` repository secret exists, and fails the job if a page
        disagrees. Pinned by a test.
      - Its old "deliberately NO refresh step" comment described the purging form, and is
        replaced.
- [ ] T5 Production verification (AC 6), after merge; records.
      1. Lawrence makes one secret, without it ever appearing in a chat (`! openssl rand
         -hex 32 | pbcopy`), and pastes it as `REFRESH_SECRET` in three places:
         - Vercel (Production environment variables);
         - the repo's `.env`;
         - the GitHub repository secret.
      2. Merge. Vercel deploys on merge, and env changes need that deploy.
      3. `make prod-warm`: 13 of 13 agree, no purge.
      4. Record the result here and in the finding.
- [x] T6 `make check` after the last edit (test 1510 passed, lint clean, web-test 454, web-lint
      clean, web-types clean). Each mutation was caught by a test, then restored:
      - route `"max"` changed to `{ expire: 0 }`: `marks the api tag stale with the 'max'
        profile, never a purge`;
      - `tags` removed from apiGet: `tags every read so the route can mark it stale`;
      - digest not recorded: `records the digest of the exact bytes each read returned`;
      - the required company reads skipped:
        `test_a_page_missing_a_read_or_its_stamp_disagrees`;
      - digest cut to 15 characters: `test_the_digest_matches_the_frontends`, the only test
        that can catch it, since the fake site shares the script's digest;
      - `continue-on-error` added to the nightly step:
        `test_the_nightly_pipeline_warms_after_it_writes_and_fails_if_a_page_disagrees`.

## Review focus

- **Never-purge is the invariant.** `revalidateTag(tag, "max")` was proven on a local
  production build to keep serving with the API stopped (T2). Vercel's cache layer is not
  that build: production is verified only at T5.
- **The stamp relies on the API being byte-stable for unchanged data.** That was checked
  on dev, two fetches per read. Anything nondeterministic in a response (ordering, a
  timestamp) would make that page never agree; prod-warm would then fail loudly, not pass
  wrongly.
- `requestReads` uses React `cache()` as per-request storage. It must stay a server-only
  module (`node:crypto`), which today no client component imports.
- The nightly step is skipped until the GitHub secret exists. The test pins its position,
  its gate and that a failure fails the job.

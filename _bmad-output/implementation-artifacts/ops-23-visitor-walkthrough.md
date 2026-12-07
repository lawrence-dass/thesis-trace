# Ops 23: A visitor can walk the whole live site without hitting a broken page or a wrong figure

Status: in-progress
Date: 2026-12-07
Issue: closes #192 (M3: v1.0 released, due 2027-01-15).

## Intent

One full pass over the deployed site, https://thesis-trace.vercel.app, as a first-time
visitor would see it. Fix only what is broken or wrong; everything else goes to the backlog
(v1.0 release plan, rule 2: the list is frozen).

## Boundaries

- **Read-only on production.** No deploys, no database writes, no cache purge (a purge took
  every page to a 500 on 2026-11-24).
- No EDGAR fetches. The pass compares the site with its own API, not with SEC data.
- A stale layout is not a defect until the API has been called directly
  (project-context, Learnings 2026-12-06 and 2026-12-07).
- **Triage.** A finding blocks v1.0 only if it is a wrong figure, a security problem, or a
  broken page (a 500, an error boundary, a crash, content that cannot be reached). Each
  blocking finding gets its own fix story. Everything else becomes a backlog issue. This
  story ships no product code.

## Pages in scope

- `/`, `/compare`, `/architecture`
- `/methodology/<m>` for `piotroski`, `altman`, `beneish`, `sloan`, `reverse_dcf`
- `/company/<T>` for the 13 production filers: AAPL, BCE, CCJ, CP, CPB, KO, MSFT, NVDA,
  OTEX, QSR, SHOP, SU, ZTS
- `/company/NKE` (dev-only): must show the "not yet covered" state, not an error

## Acceptance criteria

1. Every page in scope returns HTTP 200 and renders without an error boundary.
2. On every page in scope, the browser console shows no errors after a reload.
3. Every page in scope is checked at desktop width and at 375 px, in light and dark theme.
   Nothing is cut off, overlaps, or needs horizontal scrolling at 375 px except deliberate
   scroll containers (tables).
4. For each company page, the headline figures checked (latest model scores, price card,
   fundamentals "$1" bar) agree with the production API's own response for that ticker.
5. Every finding is recorded below with its triage (blocking / backlog) and, for backlog
   items, the GitHub issue number.

## Tasks

- [ ] T1 HTTP status of every page in scope (curl), recorded.
- [ ] T2 Browser pass, desktop, light: OTEX and KO first, then the other company pages,
      then `/`, `/compare`, `/methodology/*`, `/architecture`. Console checked on each.
- [ ] T3 Same pages at 375 px; the dark theme on each page type (home, compare, company,
      methodology, architecture) at both widths.
- [ ] T4 Spot-check headline figures against the production API for each company.
- [ ] T5 Triage every finding; open backlog issues; ask Lawrence about any blocking one.
- [ ] T6 Record the results below; PR closing #192.

## Findings

(filled in during the pass)

## Verification

(filled in during the pass)

## Review focus

- No product code changes. Review the triage: is any finding filed as backlog actually a
  wrong figure or a broken page?
- Not verifiable here: browsers other than Chrome, real mobile devices (375 px is an emulated width),
  and pages that only appear on a different visit to the cache.

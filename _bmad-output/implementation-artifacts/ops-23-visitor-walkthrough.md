# Ops 23: A visitor can walk the whole live site without hitting a broken page or a wrong figure

Status: review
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

- [x] T1 HTTP status of every page in scope (curl), recorded.
- [x] T2 Browser pass, desktop: OTEX and KO first, then the other company pages,
      then `/`, `/compare`, `/methodology/*`, `/architecture`. Console checked on each.
- [x] T3 Every page at 375 px and 1280 px, light and dark (88 renders).
- [x] T4 Headline figures checked against the production API for each company.
- [x] T5 Triage every finding; open issues; ask Lawrence about any blocking one.
- [x] T6 Record the results below; PR closing #192.

**AC 3 is not met on seven company pages at 375 px.** That is F1; #218 tracks its required fix.
This story's job was to find and triage, so it closes with the finding recorded.

## Findings

- **F1: the repayment schedule pans the page sideways at 375 px.** Triage: **blocking,
  scheduled for v1.0 as its own story, #218; still open at review** (Lawrence, 2026-12-07: a page that pans sideways on
  every phone counts as broken there).
  AAPL, CP, CPB, MSFT overflow by 130 px; KO, QSR, ZTS by 101 px; both themes. Each
  `MaturityProfile.tsx` row (line 87) is one non-wrapping flex line: label `w-24`, bar,
  figure `w-20`, then the `CitationChip` (`debt_maturity_year_1 FY2026 ▾`). The chip runs
  past the card and the whole page, header included, scrolls horizontally. Every figure stays
  reachable by panning; no number is wrong. The six other filers have no schedule rows long
  enough to overflow. Desktop is clean.
- **F2: methodology pages title themselves with the model's machine key** (`piotroski`,
  `reverse_dcf`) rather than a readable name. Cosmetic. Triage: **backlog, #219**
  (Lawrence, 2026-12-07).

## Verification

Run 2026-12-07 against https://thesis-trace.vercel.app (Vercel) and
https://thesis-trace.onrender.com (API), read-only.

- **T1, HTTP**: all 22 pages in scope returned 200 (`curl`, 0.2–1.2 s).
- **T2, desktop (1920 px viewport), dark**: every page loaded in the tab with no error text,
  no horizontal overflow and an empty console. NKE renders "Not yet covered by
  ThesisTrace." `/architecture` renders 3 Mermaid SVGs, no syntax-error text. Compare was
  built as a visitor would (Add to comparison on OTEX, KO, CP → `/compare?tickers=OTEX,KO,CP`);
  bands and fiscal years match the API, including OTEX's Beneish FY2019 fallback and CP's
  Beneish `insufficient_data` (missing gross margin, SG&A).
- **T3, grid**: each of the 22 pages in a same-origin iframe at 375 px and 1280 px, with
  `data-theme` set to light and to dark (88 renders). Checked: error text, document
  overflow, any element past the right edge outside a scroll container, and the AC 4
  figures. **74 pass; the 14 failures are all F1** (7 filers × 2 themes, 375 px only).
  Console empty after all 88.
- **T4, figures**: for each of the 13 filers, the values the production API serves for the
  overview (each model's `display_value` and band, each "$1" bar part in cents; 7–11 per
  filer, 128 in all) were fetched with a script and looked for in the rendered page text.
  **0 missing** at every width and theme. Limit: a single-digit Piotroski score ("9") is a
  weak text match on its own; its band label beside it is the stronger check.

## Review focus

- No product code changes. Review the triage: is any finding filed as backlog actually a
  wrong figure or a broken page?
- Not verifiable here: browsers other than Chrome, real mobile devices (375 px is an emulated width),
  and pages that only appear on a different visit to the cache.

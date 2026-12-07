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
  figures. **74 renders have no document overflow; the 14 overflow cases are all F1**
  (7 filers × 2 themes, 375 px only). These geometry checks alone do not prove the absence
  of overlapping or internally clipped text.
  Console empty after all 88.
- **Original T4, figures**: for each of the 13 filers, the values the production API serves for the
  overview (each model's `display_value` and band, each "$1" bar part in cents; 7–11 per
  filer, 128 in all) were fetched with a script and looked for in the rendered page text.
  **0 missing** at every width and theme. Limit: a single-digit Piotroski score ("9") is a
  weak text match on its own; its band label beside it is the stronger check.
  This original check did not cover the price card and did not associate each value
  with its card. The independent review below supersedes it for AC 4.

## Codex review (2026-12-07)

**Verdict: approve this walkthrough record after the verification fixes below.**
This does not certify a clean mobile release: AC 3 remains unmet and #218 remains an
open release blocker. Its separate fix story is intentional; no product change belongs
in this PR. #219 remains cosmetic backlog. Neither decision was reopened.

### Review findings

- [x] **R1, should-fix: the figure check can accept a wrong headline and omits the price
  card** (original lines 90–94). All three substantive reviewers independently identified
  these AC 4 gaps; the verification-gap layer found no separate automated-test issue.
  A DOM-only mutation changed OTEX's Overview Altman score from `1.20` to `999.99`.
  `document.body.innerText.includes("1.20")` still returned true because the correct value
  remained elsewhere. The replacement check reported `overview altman score`, expected
  `1.20`, received `999.99`. A full navigation restored the page. The old verification
  method was wrong; no stored value or rendering code was changed to match it.
  Reproduction: `node /private/tmp/ops23-review.cjs mutation` (exit 0, negative control
  confirmed: `pageWidePass:true`, `scopedPass:false`).
- [x] **R2, nit: pending mobile work was described as fixed** (original lines 53–59).
  GitHub #218 was open, and the deployed seven-page overflow still reproduced. Corrected
  to "scheduled for v1.0; still open at review" in `12f4707`; this changes the progress
  wording, not Lawrence's decision or the fix's scope.

### Independent verification

- `make py F=_scratchpad/ops23_fetch.py`: 13 production overview responses and all 22
  scoped page responses returned 200. The one-off reader used only GET requests to
  the two declared product domains; no database or financial-provider client was used.
- `node /private/tmp/ops23-review.cjs`: repeated all 22 pages at true top-level viewport
  widths 1280 and 375, in both themes (88 full document loads). CDP Runtime/Log monitoring
  recorded no page exceptions or console errors; no error boundaries appeared. NKE
  displayed its not-covered state in every combination; all three Mermaid diagrams
  rendered in every architecture-page combination.
- AC 4 now compares each Overview model card's score, fiscal year and displayed band or
  applicability with its own API verdict. Separately checks every model's trend header
  inside `[data-model-trend]`, its selected scored year and unavailable reason; no match
  elsewhere on the page can satisfy these checks. Each fundamentals cents value is
  compared in the legend row identified by its citation concept.
- Within the price card only, checked the price operand's amount, currency and observed
  date, fiscal year, implied annual growth and direction, horizon, historical annual
  growth, and range endpoints against the saved API response. Suncor's unresolved run
  retains its explicit insufficient-data badge and exact reason instead of a figure.
  `node /private/tmp/ops23-review.cjs caps`: all 12 resolved cards' displayed market values
  and currency prefixes agree with their own stored market-cap operand at displayed
  precision; 0 failures, 0 console errors. The other card is Suncor's explicit absence.
- The viewport pass reproduced exactly F1: AAPL/CP/CPB/MSFT overflow by 130 px,
  KO/QSR/ZTS by 101 px, only at 375 in both themes (14 renders). The other 74 have no
  document overflow. Full-page screenshots of KO dark, SU light, reverse-DCF methodology
  light and architecture dark were visually inspected. This is representative visual
  evidence, not a claim that geometry checks prove every possible overlap or clipping.
- Repeated the visitor comparison flow using Add to comparison on OTEX, KO and CP,
  then the resulting `/compare?tickers=OTEX,KO,CP` link. Its model/company cells retain
  the API's bands, fiscal years, OTEX's FY2019 Beneish fallback and CP's missing inputs.
- No product code, schema or formula changed. No named mutation audit applies to this
  documentary story; the DOM-only false-pass control above exercises the review method.
  Final backend tests/lint are run after the last edit and reported with the review.
  Other browsers, physical phones, later cache contents and independent SEC correctness
  remain unverified. No deploy, database write, cache purge or external filing visit occurred.

### Review triage

The price-card and unscoped-score findings share the incomplete figure-verification
method (R1). The blind review's clipping/overlap concern is addressed by narrowing the
geometry claim and stating the visual limits; no additional clipped figure was confirmed.
The edge review initially resolved a reference relative to the wrong directory; it was
rerun with the existing skill-root reference and completed. All four review layers finished.

## Review focus

- No product code changes. Review the triage: is any finding filed as backlog actually a
  wrong figure or a broken page?
- Not verifiable here: browsers other than Chrome, real mobile devices (375 px is an emulated width),
  and pages that only appear on a different visit to the cache.

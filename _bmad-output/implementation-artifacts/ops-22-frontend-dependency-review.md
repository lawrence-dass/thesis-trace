# Ops 22: The deployed site has no known-vulnerable dependencies

Status: review
Date: 2026-12-07
Issue: closes #191 (M3: v1.0 released, due 2027-01-15).

## Intent

`npm audit` on `frontend/` (2026-12-07) reports 23 advisories. 7 are in the production tree,
which is what the deployed site runs: `next` 16.2.10 (critical, 25 advisories, fixed in
16.5.0), with `postcss`, `sharp` and `source-map-js` shipping inside it, and `mermaid` 11.16.0
(moderate, fixed in 11.16.1) with `dompurify` and `katex` inside it. The other 16 are dev-only
(vitest, eslint, vite). Clear every production advisory. Clear dev-only advisories only where
the fix is non-breaking.

## Boundaries

- No product behaviour change. Pages must render the same before and after.
- No semver-major upgrade. `vitest` 3 → 5 (the fix npm proposes for 4 dev-only advisories) goes
  to the backlog: it never ships to the site, and a test-runner migration is not on the v1.0 list.
- Never `npm audit fix --force`.
- Frontend only. No backend, data or deploy-configuration change.

## Acceptance criteria

1. `npm audit --omit=dev` reports no advisory above **low**. The one low advisory left,
   `katex` inside `mermaid` 11, is recorded below with its reason. (Amended 2026-12-07 from
   "0", Lawrence's option A: the fix needs mermaid 12, a major upgrade.)
2. `next` and `eslint-config-next` are at the same 16.x release that clears the `next`
   advisories; `mermaid` is a fixed 11.x.
3. `make web-test`, `make web-types`, `make web-lint` and `make web-build` pass after the last edit.
4. In a production build (`next build` + `next start`) against the dev API, OTEX (trend cards,
   citations), KO (full breakdown, citation card) and `/architecture` (mermaid diagrams) render
   with no console errors.
5. Remaining dev-only advisories are listed in this file with the reason each stays, and the
   major upgrade they need is a backlog issue.

## Tasks

- [x] T1 Upgrade `next` and `eslint-config-next` to 16.5.0; `mermaid` to the newest 11.x.
- [x] T2 `npm audit fix` (no `--force`) for in-range dev-only fixes.
- [x] T3 Re-run the audit (full and `--omit=dev`); record what remains and why.
- [x] T4 Suites, types, lint and build after the last edit.
- [x] T5 Production-build browser check of OTEX, KO and `/architecture`; console clean.
- [x] T6 Backlog issue for the vitest major upgrade; PR closing #191.

## Verification

**Audit, production tree** (`npm audit --omit=dev`): 7 → **1 low**. Cleared: `next` (25
advisories, 6 critical), `postcss`, `sharp`, `source-map-js`, `mermaid` (5), `dompurify`.
Left: `katex` 0.16.47 inside `mermaid` 11.17.2 (low, GHSA-238p-pmpm-9mq7, fixed in katex
0.18.2). mermaid 11 pins katex `^0.16`; only mermaid 12 takes `^0.18`. Unreachable in
practice: katex runs only for diagram math, the `/architecture` diagrams are repo-authored
with none, and the advisory needs an existing prototype-pollution bug. (npm also counts
`mermaid` itself, for katex.)

**Audit, full tree**: 23 → **5**. The other 4 are dev-only and need `vitest` 5 (a major):
`vitest`, `tinypool`, `@vitest/mocker`. Both majors are backlog issue **#215**.

**Versions**: `next` 16.2.10 → 16.5.0 and `eslint-config-next` 16.2.10 → 16.5.0 (both exact
pins, as before); `mermaid` ^11.16.0 → ^11.17.2. The lockfile changes 94 packages. Two
transitive packages cross a major version, both dev-only (absent from `npm ls --omit=dev`)
and within the range their parent declares: `vite` 6.4.3 → 7.3.8 (vitest 3.2.7 accepts
`^5 || ^6 || ^7`) and `minimatch` 10.2.5 → 11.0.10 under typescript-estree 8.74.0
(requires `^11.0.1`). npm blocks install scripts for `esbuild`, `fsevents` and
`unrs-resolver`, all dev tools, the same as before this change.

**Checks after the last edit**: `make web-test` **381 passed** (36 files); `make web-types`
and `make web-lint` clean. `next build` (Next.js 16.5.0, Turbopack) compiles and generates
19 pages when pointed at the dev API. `make web-build` alone fails at page-data collection
because it defaults the API to `:8000`, before and after this change; CI and Vercel set
`NEXT_PUBLIC_API_BASE_URL`.

**Browser, production build** (`next start` against `make api`), console empty after a
reload on every page:
- OTEX: four trend cards, 84 year rows; the `cogs · FY2026` citation chip opens its card
  (1,377,940,000 USD, `us-gaap:CostOfGoodsAndServicesSold`, the FY2026 10-K, an SEC link).
- KO: four trend cards; "See the full breakdown" opens its 9-row table.
- `/architecture`: all three mermaid diagrams render (two flowcharts, 17 and 31 nodes, and
  the sequence diagram); no syntax-error text.

**Mutations**: not applicable. No product code changed; the evidence is the audit counts
and the rendered pages above.

## Review focus

- Next 16.2 → 16.5 is three minor releases: look for changed caching, `fetch` or
  `revalidate` semantics that `frontend/app/lib/api.ts` relies on (stale-while-revalidate,
  thrown fetches never cached).
- Mermaid 11.16 → 11.17: the diagrams on `/architecture` render from `docs/diagrams/`.
- The lockfile diff is large; check that no package moved a major version.

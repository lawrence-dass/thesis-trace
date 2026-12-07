# Ops 22: No moderate-or-higher production dependency advisories

Status: done (merged #216; Vercel served Next.js 16.5.0 from 07:25:34Z on 2026-12-07, and all 13 company pages returned 200 with their trend cards)
Date: 2026-12-07
Issue: closes #191 (M3: v1.0 released, due 2027-01-15).

## Intent

The original `npm audit` on `frontend/` (2026-12-07) listed 23 vulnerable-package entries.
Seven were in the production tree,
which is what the deployed site runs: `next` 16.2.10 (critical, 25 advisories, fixed in
16.5.0), with `postcss`, `sharp` and `source-map-js` shipping inside it, and `mermaid` 11.16.0
(moderate, fixed in 11.16.1) with `dompurify` and `katex` inside it. The other 16 are dev-only
(vitest, eslint, vite). Clear production advisories above low, retaining Lawrence's approved
KaTeX exception below. Clear dev-only advisories only where the fix is non-breaking.

## Boundaries

- No product behaviour change. Pages must render the same before and after.
- No semver-major upgrade of a direct dependency. Parent-range-compatible transitive updates
  are allowed; the two dev-only major transitions are listed below. `vitest` 3 → 5
  (the fix npm proposes for four underlying dev-only advisories) goes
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

**Audit, production tree** (`npm audit --omit=dev`): **2 low vulnerable-package entries**
(`katex`, and its parent `mermaid`) for **one underlying advisory**; zero moderate/high/critical.
Cleared: `next` (25
advisories, 6 critical), `postcss`, `sharp`, `source-map-js`, `mermaid` (5), `dompurify`.
Left: `katex` 0.16.47 inside `mermaid` 11.17.2 (low, GHSA-238p-pmpm-9mq7, fixed in katex
0.18.2; [advisory and prerequisites](https://github.com/advisories/GHSA-238p-pmpm-9mq7)).
mermaid 11 pins katex `^0.16`; only mermaid 12 takes `^0.18`. Unreachable in
practice: katex runs only for diagram math, the `/architecture` diagrams are repo-authored
with none, and the advisory needs an existing prototype-pollution bug. (npm also counts
`mermaid` itself, for katex.)

**Audit, full tree**: **5 vulnerable-package entries**: the two low production entries,
`@vitest/mocker` (moderate), and `tinypool` / `vitest` (critical). The three dev-only entries
represent four underlying advisories (two in mocker, two in tinypool; vitest also repeats
one mocker advisory). Their fix needs vitest 5. Both direct major upgrades remain backlog
issue **#215**. Plain audit exits 1 for the accepted low entries; production audit with
`--audit-level=moderate` exits 0.

**Versions**: `next` 16.2.10 → 16.5.0 and `eslint-config-next` 16.2.10 → 16.5.0 (both exact
pins, as before); `mermaid` ^11.16.0 → ^11.17.2. The lockfile changes 94 packages. Two
transitive packages cross a major version, both dev-only (absent from `npm ls --omit=dev`)
and within the range their parent declares: `vite` 6.4.3 → 7.3.8 (vitest 3.2.7 accepts
`^5 || ^6 || ^7`) and `minimatch` 10.2.5 → 11.0.10 under typescript-estree 8.74.0
(requires `^11.0.1`). Install-script blocking is not a repository or CI policy: CI uses
plain `npm ci`. The independent review used `npm ci --ignore-scripts` on Node 22.12.0 /
npm 11.1.0; its default `npm config get ignore-scripts` is false. Its existing
eslint-visitor-keys engine warning is present before this change as well.

**Checks after the last edit**: `make web-test` **381 passed** (36 files); `make web-types`
and `make web-lint` clean. `next build` (Next.js 16.5.0, Turbopack) compiles and generates
19 pages using `make web-build NEXT_PUBLIC_API_BASE_URL=http://localhost:8036`
with `make api API_PORT=8036`. `make web-build` without a configured API fails at page-data collection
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

## Codex review (2026-12-07)

**Verdict: approve after two nit fixes; no original blocking or should-fix defect.**
The exact locked install, production audit, production browser rendering and cache
failure paths were rerun independently. No production dependency, score, source or
cache regression was found. All five ACs are met with an explicit API URL for the build.

- **N1, verification wording** (`2e695a9`): `npm audit --omit=dev --json` exits 1 and
  reports two low package records for the same KaTeX advisory. Full audit reports five
  package records (two low, one moderate, two critical); four underlying advisory IDs
  are dev-only across three packages. Clarified these units, the direct-dependency
  major boundary, the accepted exception, the actual build command and install-script
  context. The dependency choices were correct; the surrounding wording was ambiguous.
- **N2, stale architecture label** (`dcd6d66`): the production `/architecture` SVG still
  named Next 16.2.10 after the upgrade. Updated its source label and companion inventory
  to 16.5.0; no topology, financial figure or behaviour changed.

**Independent evidence.** `npm ci --ignore-scripts` succeeds. Comparing both lockfiles
shows 94 version changes, 17 additions, one removal and two metadata-only changes:
114 entries differ in total. Only Vite and nested minimatch cross a numeric major;
both are dev-only and within their parent's range. No production package crosses a
numeric major. The existing Node engine warning is not introduced by this change.
Backlog #215 is open and names both accepted major upgrades.

In `next start --port 3036`, OTEX has four model cards / 84 year rows; its cost-of-sales
card retains 1,377,940,000 USD and the FY2026 filing. KO's full breakdown has nine rows;
its revenue card shows 47,941,000,000 USD, us-gaap:Revenues, accession
0001628280-26-010047 and its CIK-correct SEC viewer URL. All three Mermaid SVGs render,
including after dark/light theme changes (17 / 31 nodes in the two flowcharts).
Read-only CDP Runtime/Log monitoring recorded zero console errors on these pages.
No external filing link was followed.

**Cache/outage probe.** Warmed the production build against `make api API_PORT=8036`,
then stopped only that owned API and production server. A temporary probe aged 61
generated `.next/cache/fetch-cache` entries to two hours, preserving every cached
response body, then `next start` restarted. Next 16.5 uses the JSON `lastModified`
field ahead of filesystem mtime, so both were aged (mtime alone is not an expiry test).
Server logs then confirmed failed background refreshes with ECONNREFUSED, while OTEX
and KO retained their full reports and citation values. A second KO reload retained
the same data. An uncached OPS22MISS request showed the waking-service fallback;
after restoring the API, an immediate reload showed the explicit not-covered response,
confirming the failed fetch was not cached as data. The negative control's two browser
resource errors were expected and separate from the three normal-page console checks.
No application source was mutated for this probe; only ignored generated cache metadata.

**Review triage.** The four review layers completed. The suggested Node minimum change
was rejected as pre-existing (eslint-visitor-keys already required 22.13 before this PR).
The build/major-policy/title/count/install-context wording suggestions were addressed
by N1. Missing KO-citation and outage evidence was resolved by the runs above, not a
product-code patch. Theme rerendering was checked; adding audit snapshots or new test
runner/deploy policy was unnecessary. No new figure code exists to mutation-test.

Final verification is rerun after this record: backend tests/lint, all four frontend
targets (build with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8036`), and production
audit at moderate threshold. Status stays **review**; nothing merged or deployed.
The low KaTeX exception and dev-only majors remain deliberately in #215. Production,
external SEC destinations and non-local deployment platforms are not independently
verified. No dev/production rows or financial-provider requests were made.

## Review focus

- Next 16.2 → 16.5 is three minor releases: look for changed caching, `fetch` or
  `revalidate` semantics that `frontend/app/lib/api.ts` relies on (stale-while-revalidate,
  thrown fetches never cached).
- Mermaid 11.16 → 11.17: the diagrams on `/architecture` render from `docs/diagrams/`.
- The lockfile diff is large; check that no direct or production package moved a major version;
  the two disclosed parent-range-compatible dev transitions are intentional.

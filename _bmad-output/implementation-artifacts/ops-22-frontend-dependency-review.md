# Ops 22: The deployed site has no known-vulnerable dependencies

Status: in-progress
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

1. `npm audit --omit=dev` reports **0** vulnerabilities.
2. `next` and `eslint-config-next` are at the same 16.x release that clears the `next`
   advisories; `mermaid` is a fixed 11.x.
3. `make web-test`, `make web-types`, `make web-lint` and `make web-build` pass after the last edit.
4. In a production build (`next build` + `next start`) against the dev API, OTEX (trend cards,
   citations), KO (full breakdown, citation card) and `/architecture` (mermaid diagrams) render
   with no console errors.
5. Remaining dev-only advisories are listed in this file with the reason each stays, and the
   major upgrade they need is a backlog issue.

## Tasks

- [ ] T1 Upgrade `next` and `eslint-config-next` to 16.5.0; `mermaid` to the newest 11.x.
- [ ] T2 `npm audit fix` (no `--force`) for in-range dev-only fixes.
- [ ] T3 Re-run the audit (full and `--omit=dev`); record what remains and why.
- [ ] T4 Suites, types, lint and build after the last edit.
- [ ] T5 Production-build browser check of OTEX, KO and `/architecture`; console clean.
- [ ] T6 Backlog issue for the vitest major upgrade; PR closing #191.

## Verification

(filled in as tasks complete)

## Review focus

- Next 16.2 → 16.5 is three minor releases: look for changed caching, `fetch` or
  `revalidate` semantics that `frontend/app/lib/api.ts` relies on (stale-while-revalidate,
  thrown fetches never cached).
- Mermaid 11.16 → 11.17: the diagrams on `/architecture` render from `docs/diagrams/`.
- The lockfile diff is large; check that no package moved a major version.

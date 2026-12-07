# Ops 31: mermaid 11 → 12, with the diagrams unchanged

Status: review
Date: 2026-12-07
Issue: #215 part 1 of 2 (M3). Part 2, vitest 3 → 5, is its own story; #215 closes with it.

## Intent

`npm audit` in `frontend/` still reports katex 0.16 (low, GHSA-238p-pmpm-9mq7), counted
again under `mermaid`. Only mermaid 12 moves to katex 0.18. Upgrade it so the three
`/architecture` diagrams look and read exactly as they do today.

## What mermaid 12 changes (release notes, mermaid@12.0.0)

- Flowchart, state and class diagrams re-lay out and recolour by default. The notes'
  own way to keep the old look: `layout: 'dagre'`, `look: 'classic'` (and a theme, which
  `MermaidDiagram` already sets per site theme).
- Browser floor: ES2024, **Safari 17.4+**. Older Safari would show the component's
  existing "This diagram could not be rendered" box instead of a diagram.
- `flowchart.defaultRenderer` is removed (unused here).

## Decision

D-31-1: keep mermaid 11's output. This is a security-only upgrade; the diagrams were
laid out around dagre's behaviour (project-context, 2026-07-29), and a new layout would
need its own design pass. The release notes name `layout: 'dagre'` and `look: 'classic'`;
measuring found that is not enough (T3), so `MermaidDiagram` pins **four** options:
`layout: 'dagre'`, `look: 'classic'`, and mermaid 11's flowchart defaults
`wrappingWidth: 200` (12: 120) and `minNodeWidth: 0` (12 adds a 120 px minimum).

D-31-2 (Lawrence, 2026-12-07): accept mermaid 12's wider stadium outline on the
Investor / Analyst node (234.5 → 247.0 SVG units; position, label, colours and every
other node unchanged). No config option restores it; matching 11 would need a renderer
patch. Recorded as a known, accepted difference.

## Boundaries

- `mermaid` version and the four pinned options only. No diagram source edits.
- vitest stays on 3 (part 2).

## Acceptance criteria

1. `frontend/package.json` and the lockfile resolve `mermaid` 12.x; `npm audit` no
   longer reports katex or mermaid (vitest's advisories remain, for part 2).
2. The three diagrams render on `/architecture` in both themes, with no error box and
   no console error.
3. Per diagram and theme, mermaid 12 draws the same nodes, edges and label text as
   mermaid 11, and the SVG's size is within a few px (measured before and after).
4. A screenshot comparison per diagram shows no visible re-layout or recolour.
5. A test pins the four `initialize` options; removing any one fails it.
6. `make web-test`, `make web-types`, `make web-lint`, `make web-build` pass after the
   last edit.

## Tasks

- [x] T1 Baseline on mermaid 11: per diagram × theme, node/edge counts, label text,
      SVG size, screenshot. `npm audit` before.
- [x] T2 Upgrade; pin the options.
- [x] T3 Re-measure; compare with T1. `npm audit` after.
- [x] T4 Test + mutations; frontend checks after the last edit.

## Verification

Dev, `make web` from the worktree, desktop Chrome, `/architecture`. Measured per diagram
and per theme (dark, light): SVG `viewBox`, node/cluster/edge counts, sequence actors and
messages, every label's text, the set of fill colours, and (dark) every node's and
cluster's position and size, from its `transform` or its rect.

**Baseline (T1, mermaid 11.17.2):** system architecture 17 nodes, 5 clusters, 16 edges,
2959 × 1751; data pipeline 31 nodes, 9 clusters, 33 edges, 2423 × 3992; explanation
lifecycle 14 actors, 25 messages, 3140 × 2434. `npm audit`: 5 (katex 0.16 counted under
katex and mermaid; vitest, tinypool, @vitest/mocker).

**Upgrade (T2):** `mermaid@^12.4.1`, which pulls katex 0.18.10 (the advisory covers
0.11.0–0.18.1). `npm audit` after: 3, all vitest's (part 2).

**Found in T3.** With only `layout` and `look` pinned (the release notes' advice), the
sequence diagram matched but both flowcharts did not: same nodes, edges, labels and
colours, every position changed, and the shape narrower and taller (2959 × 1751 →
2681 × 1895). Labels wrapped into ~120 px columns. Diffing the two versions' shipped
config defaults (`flowchart` section) showed why: `wrappingWidth` 200 → 120 and a new
`minNodeWidth: 120` (plus `look: neo`, `theme: redux-color`, which ours already override).

**After pinning all four (AC 2–4):** the six diagram × theme pairs preserve viewBox,
counts, labels, centres and colour sets. They are not identical in every node size:
Mermaid 12 widens the Investor / Analyst stadium outline (see the Codex review below).
No error box or console error. Whether that upstream shape correction satisfies
D-31-1's unchanged-output intent: accepted by Lawrence (D-31-2).

My comparison measured node positions and the size of `rect` nodes only; a stadium is
drawn as a `path`, so its width was never compared. The "identical" claim was wrong for
that one node; Codex's measurement above is the correct record.

**Each option is necessary** (one removed at a time, re-measured, restored):
- no `layout` → both flowcharts fully re-laid out (pipeline 1011 × 5058); 62 positions moved
- no `look` → all three diagrams change, incl. 7 sequence actors (3140 × 2434 → × 2534)
- no `wrappingWidth` → both flowcharts re-wrap (the 2681 × 1895 shape above)
- no `minNodeWidth` → 7 nodes move in system architecture (+2 px wide), 1 in the pipeline

**Mutations (AC 5)**, each restored, `make py F=.mockups/ops31_mutations.py`
(gitignored): dropping `layout`, `look`, `wrappingWidth` or `minNodeWidth` each fails
`MermaidDiagram.render.test.tsx` ("pins dagre, the classic look, and mermaid 11's wrap and
node width"). The test asserts the literal config mermaid receives.

**After the last edit:** see the PR body.

## Review focus

- Safari below 17.4 loses the diagrams (error box, not a broken page). Not testable here.
- "Identical" is measured in desktop Chrome with the site's fonts; another engine's text
  metrics could still shift a wrap, as they could on mermaid 11.
- The four pins keep 11's look only for the options measured; a later 12.x default
  change would need the same before/after measurement.

## Codex review (2026-12-07)

Review of f5e8b9e in a separate worktree under `docs/CODE_REVIEW.md`. Four independent
review layers completed. The upgrade renders and removes the production advisory,
but the strict unchanged-output decision remains pending; status stays `review`.

### Review findings

- [x] [Review][Patch][Nit] F1: the verification claim that every node size is identical
  was wrong (`ops-31-mermaid-12.md:79`). Corrected the claim above. In both themes,
  Investor / Analyst changes from 234.4599304 × 78 to 247.0388031 × 78 SVG units;
  its transform remains `translate(2466.71875, 47)`. At the fitted 1440 px viewport,
  width changes 98.10217 → 103.36536 px. Node, edge and label counts, all other measured
  node/cluster geometry and all viewBoxes match. This is real geometry, not antialiasing.
- [x] [Review][Decision] Q1, answered 2026-12-07: accepted (D-31-2). Recommendation:
  accept and document the upstream shape correction. No labels, centres, colours or
  overall diagram dimensions change. A config option cannot restore the old outline:
  Mermaid 12's stadium renderer adds cap-width minimums for multiline labels, while 11
  used `bbox.width + height / 4 + paddingX`. Reproduced in installed renderer code
  (`mermaid/dist/chunks/mermaid.core/chunk-GZTWQ64R.mjs:4383` versus 11's
  `mermaid.esm/chunk-BULPQSRM.mjs:3745`). Requiring identical outlines would need a
  renderer patch or source change outside the four-option/no-source-edit boundary.
  Lawrence has been asked; no answer or exception is assumed.

### Independent checks

- **AC 1 met:** locked Mermaid 12.4.1, KaTeX 0.18.10, Vitest 3.2.7. `npm audit --json`
  exits 1 with three entries, all Vitest-related (`vitest`, `tinypool`, `@vitest/mocker`).
  `npm audit --omit=dev --json` exits 0 with zero advisories. No KaTeX/Mermaid finding.
- **AC 2 met:** three real diagrams render in both themes without the error box or
  console/runtime errors. Diagram sources are unchanged.
- **AC 3 met:** direct 11.17.2/12.4.1 comparison: system 17 nodes/5 clusters/16 edges,
  pipeline 31/9/33, sequence 14 actor rectangles/25 message arrows. Every label and
  viewBox matches between versions. Measured viewBoxes are
  `-139.8046875 0 2958.7265625 1751.426513671875`,
  `0 0 2422.984375 3991.92724609375`, and `-50 -10 3140 2367`.
- **AC 4 partial, awaiting Q1:** all six screenshot pairs captured and compared.
  Pipeline and sequence dark screenshots are pixel-identical. Light images have small
  raster differences (sequence maximum channel difference 6); visual inspection found
  no diagram rearrangement or palette change. System's stadium outline is wider in both
  themes, confirmed by native-size screenshots and `getBBox` values. This is explicitly
  reported rather than described as exact parity.
- **AC 5 met:** each of `layout`, `look`, `wrappingWidth` and `minNodeWidth` independently
  removed; each `make web-test` exits 2 with a named assertion failure in
  `MermaidDiagram keeps mermaid 11's layout on mermaid 12 (Ops 31) > pins dagre, the
  classic look, and mermaid 11's wrap and node width`. Four caught, source restored.
  The test waits for rendering, asserts initialization once and uses literal expectations.
- **AC 6:** required final frontend commands and backend checks run after this record's
  last edit; exact counts are in the review completion report.

Temporary probes in the review environment:
`node /private/tmp/ops31-compare.cjs` exits 1 for the real stadium difference and
non-identical screenshots; saved measurements are not treated as a parity pass.
`node /private/tmp/ops31-actor.cjs` exits 0, recording the native dimensions and matching
transform. Screenshots: `/private/tmp/ops31-actor-11.png` and `ops31-actor-12.png`.
`make py F=backend/.venv/ops31_mutations.py` checks the four assertion failures and restores
the source in `finally`. The baseline uses the prior review's production build, verified
as Mermaid 11.17.2 with identical architecture source, styles and renderer component.

### Rejected review suggestions

- **low — a persistent real-render browser harness:** the current mock only pins config,
  so future renderer versions could ignore those options without a unit-test failure.
  That limitation is real; this version receives the independent browser comparison above.
  Adding browser-verification infrastructure is outside the bounded dependency upgrade.
  Both blind and verification-gap reports have this disposition.
- **low — add a precise Node minimum to contributor docs:** upstream requires 22.12+,
  installed Node is 22.12.0, and CI selects current Node 22. No deploy/install failure
  was reproduced. README precision is outside the version/four-options-only boundary.
- **false as a new finding — restore older Safari diagrams:** the Safari 17.4 floor is
  explicitly recorded in this story; adding static fallbacks expands the agreed scope.

Upstream release notes and advisory were checked:
[Mermaid 12 release](https://github.com/mermaid-js/mermaid/releases/tag/mermaid%4012.0.0),
[KaTeX advisory](https://github.com/advisories/GHSA-238p-pmpm-9mq7).
No dev/production rows changed, financial-provider requests, deploy or merge. Production,
physical devices, older Safari and other browser engines were not verified. No Ops 31
entry exists in sprint status, so it is unchanged.

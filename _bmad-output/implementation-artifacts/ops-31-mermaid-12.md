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

**After pinning all four (AC 2–4):** all 6 diagram × theme pairs **identical** to the
baseline: viewBox to the sub-pixel, every node and cluster position and size, all label
text, all fills. No error box; no console error on load.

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

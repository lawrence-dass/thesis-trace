# Ops 15: What changed reads in words

Status: review
Date: 2026-12-01
Closes: `what_changed_shows_raw_signal_keys` (engineering-findings.yaml), widened to the
panel's raw concept names (decided 2026-12-01, Lawrence: one story, same panel, same fix).
Scope: `frontend/app/components/WhatChanged.tsx`, the signal rows (~line 315) and the
"Source figures" rows (~line 345). Renders to a user, so DoD step 5 (browser) applies. No
figure is computed or reformatted here.
Design: `.mockups/what-changed-labels/index.html` (git-ignored), variant B, chosen 2026-12-01.

## Why

Ops 14 replaced raw keys with words on the model card. The What Changed panel still prints
them: signal rows show `sgai` in mono, source-figure rows show `shares_outstanding`, and the
citation chips read `was: shares_outstanding`. OTEX, the only dev filer with changes, shows
all four shapes.

## Acceptance criteria

1. **Signal rows** show `SIGNAL_LABEL[signal_key]` in place of the key, in the body font, not
   mono. A key with a `Term` definition stays `Term`-linked, as on the model card. One
   implementation serves both places: `SignalName` is shared, not copied.
2. **Source-figure rows** show `CONCEPT_LABEL[canonical_concept]` (Ops 14's
   `conceptLabels.json`) in place of the concept.
3. **Chips (variant B):** the prior chip reads "Was · FY2009" and the current one
   "Now · FY2009", each still linked to its filing. A chip names a concept only when its
   provenance concept differs from the row's: "Was · Long-term debt · FY2023".
4. An unknown signal key or concept falls back to its raw name rather than disappearing.
5. Nothing else changes: numbers (`num`, `Transition`), badges, the Classification block,
   the score line, the band-only signal filter, the version caveat.
6. Tests (vitest), literal expected text, each built from OTEX's real rows:
   - a signal value change (Beneish SG&A FY2025, 0.827624 → 0.97054);
   - coverage lost (Altman FY2011, Market Value of Equity);
   - coverage gained (Piotroski FY2009, No Share Dilution);
   - a fact change with both chips (Piotroski FY2010, shares outstanding 52,030 → 52,716,751);
   - a chip whose concept differs from its row's;
   - an unknown key and concept falling back;
   - **no raw signal key or concept visible anywhere in the panel.**
   Each key line is mutated to confirm a test catches it.
7. Rendered in a browser (DoD step 5): OTEX's What Changed panel, which holds every shape
   above, at desktop width and at 375px.

## Tasks

- [x] Export `SignalName` from `SignalBreakdown.tsx` (or move it to `ui/`), and use it in
      the signal rows (AC 1). Exported in place; one implementation, as M9 below proves.
- [x] Source-figure row label and chips via `CitationChip`'s `label` prop (AC 2-4).
      `chipLabel` decides the words; `CitationChip` is unchanged.
- [x] Tests in `WhatChanged.render.test.tsx` (AC 6): 7 tests. Before this story no
      WhatChanged render test drew a signal or source-figure row at all.
- [x] Pre-review checks: 10/10 mutations caught (see the PR body). The behaviour search
      found two more raw-concept chips outside this panel (Fundamentals, MaturityProfile):
      deferred, below.
- [x] Browser render (AC 7): OTEX, 21 signal rows + 3 source-figure rows, no raw name, at
      1280px and 375px. See `what_changed_shows_raw_signal_keys.resolved_by`.
- [x] Findings: resolved `what_changed_shows_raw_signal_keys`; new
      `fundamentals_and_maturity_chips_show_raw_concepts` (deferred, story rule 3).

## Review round 1 (2026-12-01): approve, two nits

Probes: every real signal key (23) and concept (17) in one panel, no raw name visible; all
9 prior × current chip-concept cases correct, links unchanged; 4 further mutations, 3
caught, 1 (the chip's `canonicalConcept` fallback text) unreachable while every chip has a
`label`. Per story rule 5, no round 2.

- [x] **Nit F1:** `Transition`'s doc comment had been separated from it by the new helpers.
      The helpers now sit above it.
- [x] **Nit F2:** data-quality rows print `raised by {raised_by}`, a pipeline stage. Outside
      AC 1-2 and unrendered in dev; added to
      `fundamentals_and_maturity_chips_show_raw_concepts` with the caveat's identifiers.

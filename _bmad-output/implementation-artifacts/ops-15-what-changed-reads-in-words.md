# Ops 15: What changed reads in words

Status: ready-for-dev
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

- [ ] Export `SignalName` from `SignalBreakdown.tsx` (or move it to `ui/`), and use it in
      the signal rows (AC 1).
- [ ] Source-figure row label and chips via `CitationChip`'s `label` prop (AC 2-4).
- [ ] Tests in `WhatChanged.render.test.tsx` (AC 6).
- [ ] Pre-review checks: full suite after the last edit, behaviour search for any other raw
      key or concept rendered as text, literals, mutations, results in the PR body.
- [ ] Browser render (AC 7).
- [ ] Findings: resolve `what_changed_shows_raw_signal_keys` with `resolved_by`.

# Ops 24: The repayment schedule fits a phone screen

Status: done (merged #221 as 6a40cfa; verified on production 2026-12-07, see "Production check")
Date: 2026-12-07
Issue: closes #218 (M3: v1.0 released, due 2027-01-15). Found by Ops 23 (#192), finding F1.

## Intent

At 375 px each Repayment schedule row (`frontend/app/components/MaturityProfile.tsx`) is one
non-wrapping flex line: label `w-24`, bar `flex-1`, figure `w-20`, citation chip. The chip
runs past the card and the whole company page pans sideways on AAPL, CP, CPB, MSFT (130 px)
and KO, QSR, ZTS (101 px). On narrow screens chips move to their own line, right-aligned
under the figure. All rows share columns, so every bar has the same track width; at desktop
width the label, bar, figure and chip remain on one line.

## Boundaries

- Layout only, in `MaturityProfile.tsx`. No figure, label, bar scale or citation changes.
- `CitationChip` itself is not changed (it renders correctly everywhere else at 375 px).
- The methodology headings (#219) and anything else found on the way go to the backlog.

## Acceptance criteria

1. At a 375 px viewport, no company page with a repayment schedule scrolls horizontally:
   `scrollWidth − innerWidth` is 0 and no element ends past the right edge outside a scroll
   container. Checked on all seven F1 filers, light and dark.
2. At 1280 px, each schedule row still shows label, bar, figure and chip on one line.
3. The bar keeps a visible minimum width when the chip shares its line, so a row never
   collapses its bar to zero for lack of room.
4. A render test pins the wrap contract: the row wraps, the chip sits in a right-aligned
   wrapper, and the bar has a minimum width. Each of the three fails when its line is reverted.
5. `make web-test`, `make web-types`, `make web-lint` pass after the last edit.

## Tasks

- [x] T1 Shared grid columns and row subgrids; bar `min-w-12`; right-aligned chips occupy
      a second line below `sm` and a shared intrinsic-width column above it.
- [x] T2 Render test `MaturityProfile.render.test.tsx` for AC 4.
- [x] T3 Mutate each of the three lines; record which test catches each.
- [x] T4 Local browser check (`make api`, `make web`): the seven filers at 375 px light and
      dark, and at 1280 px.
- [x] T5 Suites after the last edit; PR closing #218.

## Verification

**Original browser pass** (`make api` on the dev DB + `make web`, same-origin iframe, the Ops 23 check
extended with per-row measurements). For each row: does the chip's vertical centre match the
bar's (same line), and the bar's rendered width.

| Filers | Width | Themes | Overflow | Elements past edge | Chips on the row's line | Narrowest bar |
|---|---|---|---|---|---|---|
| AAPL, CP, CPB, KO, MSFT, QSR, ZTS | 375 px | light, dark | 0 | 0 | 0 of 5–6 (all wrapped) | 85 px |
| the same seven | 1280 px | one each | 0 | 0 | all (5/5 or 6/6) | 730 px |
| AAPL, KO | 768 px | light / dark | 0 | 0 | all | 218 px |
| AAPL | 480 px | light | 0 | 0 | 0 of 6 (wrapped) | 190 px |

Before the fix, the same check on production gave 101–130 px overflow on all seven (Ops 23).
At 375 px, AAPL's chips sit right-aligned under their figures (9.99B … 45.51B, matching
production). A wrapped chip still opens its card (year 2: 9,300,000,000 USD,
`us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo`); console empty.

**Original mutations** (rerun independently on the original source/tests; restored after each):
- drop `flex-wrap` from the row → "each row wraps instead of overflowing its card"
- drop `ml-auto` from the chip wrapper → "the chip sits in a right-aligned wrapper…"
- drop `min-w-12` from the bar → "the bar keeps a minimum width…"

**Behaviour search.** Is anything else on the page an unwrappable row holding a chip? The
Ops 23 grid already measured every element past the right edge on all 22 pages at 375 px.
The repayment-schedule rows were the only ones, so no other component needs this change.

**Original checks**: `make web-test` **385 passed** (37 files; 381 before + 4 new);
`make web-types` and `make web-lint` clean. The independent review below supersedes
the original layout/test evidence for the revised shared-column implementation.

## Codex review (2026-12-07)

### Finding and fix

**[BLOCKING] R1: independent wrapping gives adjacent bars incompatible scales.**
Where: `MaturityProfile.tsx:94` in the original PR. At a true 570 px viewport, AAPL's
year-one track is 49 px wide (9.99B, fill 10.75 px), while the longer tail citation wraps
and its track becomes 280 px (45.51B, fill 280 px). The picture exaggerates the ratio to
about 26:1 rather than 4.56:1. No figure string or percentage calculation is wrong; the
row-local layout is wrong because the bars no longer use comparable track widths.

Reproduced with `node /private/tmp/ops24-layout.cjs` (exit 0, `MIXED` reports 570, 575,
580 px and later widths). Replaced independent flex rows with a shared grid and row
subgrids, using three columns plus a second-line citation below 640 px, and four columns
above it. The intrinsic citation column is shared, so even differing concept lengths
cannot distort one bar. Existing arithmetic, numbers, labels and citation props remain
unchanged. The updated shared-columns and alignment tests failed against the original
source (`make web-test`, exit 2, 2 failed / 384 passed), then passed after the fix.

### Verification

- Repeated all seven affected filers at true 375 and 1280 px viewports, light and dark:
  28 renders, no document overflow or elements beyond the edge; all phone chips wrapped,
  all desktop chips inline. Phone tracks are 85 px; desktop tracks are uniform within
  each schedule (730.1875 px for six-row schedules, 759 px for five-row schedules).
- Added exact 640 px checks in both themes, and swept AAPL from 375 through 800 px in
  5 px steps (86 widths). No mixed citation wrapping remains and the maximum difference
  between tracks in any schedule is 0 px. At 640 px the minimum track is 90.1875 px.
- Added a literal-content regression for both labels, figures and citation concepts,
  and asserted the bar count before inspecting its classes. The original `getAllByTestId`
  queries already rejected an empty render; the extra count also rejects losing one bar.
- Reran all three original mutations against the original tests, plus four mutations
  against the revised implementation: remove row subgrid, chip right alignment, bar
  minimum, or desktop citation column. Each must fail by assertion; the one-off driver
  restores source and tests in `finally`. Final counts are reported after the last edit.
- The final production build, phone citation interaction and required suites are checked
  after this record. No deploy, database write or financial-provider request is involved.

### Review triage

All four independent review layers completed. The mixed-wrap risk was reproduced and
fixed as R1. Adding a permanent browser-test framework is outside this bounded story:
AC 4 explicitly requests render contract tests and browser evidence supplies geometry.
Removing `flex` or adding `w-full` demonstrates why class tests alone are not layout
proof; the production browser check remains required. The current queries are not
vacuous when no bars render. Text enlargement and physical devices remain unverified;
no product changes or new policy for them were added. Methodology headings remain #219.

## Author check of the review fix (2026-12-07)

**R1 confirmed; the grid fix is sound.** Swept all seven filers from 320 to 1500 px in
10 px steps (119 widths each; one iframe resized in place). At every width: 0 px spread
between bar tracks, every chip wrapped below 640 px and none from 640 px (never mixed),
nothing in the schedule card past its edge outside the "Earlier years" scroller, and the
narrowest track 80 px (at 370 px), 90/119 px at 640 px, 730/759 px at 1280 px.

**Nit, fixed here: four width classes survived the switch to grid and did nothing.**
`flex-1` and `min-w-12` on the bar, `w-24 flex-shrink-0` on the label and
`w-20 flex-shrink-0` on the figure. Grid items take their width from the column template,
so these only looked like they sized the cell. The old floor test asserted `min-w-12`
and `flex-1`, which means its "bar minimum" mutation was caught by a class that never
changed the layout. The real floor is the column's `minmax(3rem,1fr)`. Removed the four
classes. The floor test now asserts that minimum in both templates, and that no row cell
carries a width or flex class. After the edit the seven-filer sweep reproduced the same
track widths (730/759 px at 1280, 90/119 at 640, 80 at 370), so the layout did not move.

Mutations on the revised test: drop the desktop column's `minmax(3rem,…)` → the shared
columns test and the floor test fail; restore a dead `w-24` on the label → the floor test
fails. Restored after each.

**Unrelated, not fixed here:** at 320–340 px only, MSFT's Integrity & Evidence section
overflows by up to 26 px (unbreakable monospace strings, dev DB). Below this story's 375 px
target; backlog **#222** (Lawrence, 2026-12-07).

**Checks after the last edit:** `make web-test` **386 passed** (37 files); `make web-types`
and `make web-lint` clean.

## Production check (2026-12-07, ~13:00Z)

After the deploy, on the live site: all seven filers with a published schedule, swept from
340 to 1500 px. **0 px overflow and 0 px spread between bar tracks at every width.** At
375 and 1280 px, all 39 rows' labels, figures and bar fills match the production API.
Chrome had kept the morning's pages cached, so iframe URLs needed `?cb=<time>`. A grep
for `grid-cols-subgrid` does not prove this deploy (the trend cards use it too); use the
deployment status or `grid-cols-[6rem_minmax`, which only this component carries.
(Recorded from the 2026-12-07 06:11 handover.)

## Review focus

- 375 px was checked in a same-origin iframe in desktop Chrome, not on a real phone.
- The tests pin classes, not layout (jsdom has none); the revised evidence is in the Codex
  review above. Check shared bar widths around the 640 px citation-column breakpoint.
- The development review compared only AAPL's schedule with production. The completed
  post-deploy check above covers all seven filers and 39 rows; real phones remain unchecked.

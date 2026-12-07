# Ops 28: MSFT's report never scrolls sideways at 320 px

Status: review
Date: 2026-12-07
Issue: closes #222 (moved to M3 by Lawrence, 2026-12-07). Found verifying Ops 24.

## Intent

At 320–340 px, MSFT's company page overflows horizontally by up to 26 px. The cause
reported in #222 is unbreakable monospace strings in the Integrity & Evidence section.
Let those strings wrap so the page fits the narrowest common phone width.

## Boundaries

- Wrapping only. No figure, text, order or desktop layout changes.
- Fix the elements the measurement names, not every `font-mono` in the app.

## Acceptance criteria

1. On the dev DB, `/company/MSFT` has no horizontal overflow at any width from 320 to
   1500 px (document `scrollWidth` ≤ viewport width).
2. The same holds for the other 12 live filers at 320, 375 and 1280 px.
3. At 1280 px the changed elements render on one line as before (no new wrapping).
4. A test pins the wrapping class on each changed element; mutating it away fails.
5. `make web-test`, `make web-types` and `make web-lint` pass after the last edit.

## Tasks

- [x] T1 Measure: which elements extend past the viewport at 320 px, and in which component.
- [x] T2 Fix those elements.
- [x] T3 Sweep MSFT 320–1500 px; the other 12 filers at 320/375/1280.
- [x] T4 Test + mutation; frontend checks after the last edit.

## Verification

Dev DB, `make web` + `make api`, desktop Chrome, page in a same-origin iframe resized in
place; overflow = document `scrollWidth` − iframe width.

**Cause (T1).** At 320 px, 7 spans past the edge, all the concept
`dei:EntityListingParValuePerShare` in `DataQualityWarnings` (overflow 26 px, as #222
reported). The `<li>` already had `break-words`; it did nothing, because the span is a
**flex item** (`flex flex-wrap` row) and a flex item's `min-width: auto` keeps it at least
as wide as its longest word. A first attempt adding only `break-words` to the span still
overflowed 26/16/6 px at 320/330/340. `min-w-0` lets the item shrink, and then the wrap
applies. The member span has the same shape and gets the same fix.

**After the fix (T3).**
- MSFT, 320–1500 px in 10 px steps (119 widths): 0 px overflow at every width.
- All 13 filers at 320, 375 and 1280 px: 0 px overflow.
- AC 3: the concept renders 2 lines (36 px) at 320 and 375 px, inside the card; 1 line
  (18 px, line-height 18.2) at 1280 px. Checked visually at 320 px.

**Mutations (T4)**, each restored: `min-w-0` removed from the concept span → the new test
fails; removed from the member span → the new test fails.

**After the last edit:** `make web-test` 387 passed (37 files; 386 + 1); `make web-types`
and `make web-lint` exit 0.

**Found, not fixed here → #225 (M3, Lawrence 2026-12-07).** With a sub-signal breakdown
expanded, every filer's page overflows at 640–760 px (up to 130 px, SU): `SignalBreakdown`
becomes a ~725 px table at `sm`. Not caused by this change, and not in this story's ACs
(which measure the page as it loads, folds closed).

## Review focus

- Checked in desktop Chrome at narrow widths, not on a real phone.
- Dev DB only; production renders the same components from the same API shape.

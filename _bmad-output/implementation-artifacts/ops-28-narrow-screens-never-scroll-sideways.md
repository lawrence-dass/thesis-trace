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

## Codex review (2026-12-07)

Independent review of b4a6293 under `docs/CODE_REVIEW.md`, in a separate worktree.
Original code had no blocking or should-fix defect. Status remains `review` until merge.

### Review findings

- [x] [Review][Nit] Correct the geometry comment — the code is right; the comment was
  wrong to call the name itself 26 px wider than the screen. In Chrome at 320 px,
  removing the concept's `min-w-0` produces a 277.203125 px span whose right edge is
  346.203125 px: document overflow goes 0 → 26 → 0 after restoration. The comment
  now describes the page overflow. Fixed in 50e9869; no CSS or rendered text changed.

### Criteria and independent evidence

- **AC 1 met:** production build against the read-only local API; MSFT at every integer
  width 320–1500, light and dark (2,362 measurements), zero document overflow. The
  populated MSFT warning is asserted before measuring; a missing report cannot pass.
- **AC 2 met:** AAPL, BCE, CCJ, CP, CPB, KO, MSFT, NVDA, OTEX, QSR, SHOP, SU and ZTS at
  320/375/1280 in both themes: 78 populated report renders, zero overflow and no browser
  console/runtime errors. Warning text and order remain identical across widths/themes.
  Reports with no warnings are checked for the report section, not assumed to be loaded.
- **AC 3 met:** all 140 measured concept spans at 1280 (both themes) are one line.
  Current warnings contain no member span; a disposable browser DOM fixture with the
  member's class list and literal `us-gaap:ProductAndServiceOtherMember` fits at
  320/375/1280, and is one line at 1280 (15.59375 px, line-height 15.6).
  The MSFT concept wraps at 320; its screenshot was inspected.
- **AC 4 met:** independently remove `min-w-0` and `break-words` from each of the two
  spans. Each `make web-test` exits 2 with an assertion failure in
  `DataQualityWarnings > lets an unbroken XBRL concept or member wrap inside its flex row`.
  Four mutations caught, source restored after each. The test uses literal inputs,
  requires an actual list item and both spans, and cannot pass on an empty render.
- **AC 5:** required final frontend commands run after the review record's last edit;
  exact results, together with backend checks, are in the review completion report.

Browser probes: `node /private/tmp/ops28-layout.cjs` (exit 0; 2,362 sweep and 78 grid
checks, zero overflow/errors) and `node /private/tmp/ops28-details.cjs` (exit 0; desktop
and member geometry). Four assertion-only mutations use
`make py F=backend/.venv/ops28_mutations.py` in the review worktree. These are disposable
review tools, not production dependencies or a new browser-test framework.

### Rejected review suggestions

- **false — incomplete width verification:** the author's 10 px sample was narrower
  evidence than AC 1; this review closes it with every integer width, without changing AC 1.
- **false — member desktop layout unverified:** no live member warnings exist, so the
  explicit member fixture above covers its class list; the render test covers its markup.
- **low — add a persistent browser harness:** class assertions alone would accept an
  added `whitespace-nowrap` or a removed ancestor constraint. This is a limitation of
  the existing unit-test layer, not a reproduced defect in the patch. AC 4 explicitly
  requires class-removal coverage, with browser geometry covered separately. Building a
  browser-test framework exceeds this wrapping-only story; no such framework added.
  The blind-review suggestion for a permanent geometry test has the same disposition.

No failed review layers. No dev/production rows changed and no financial-provider
requests made. Production, physical phones and other browser engines were not tested.
The already separate expanded-breakdown issue #225 is unchanged.

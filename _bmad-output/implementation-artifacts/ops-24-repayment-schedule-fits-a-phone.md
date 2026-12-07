# Ops 24: The repayment schedule fits a phone screen

Status: review
Date: 2026-12-07
Issue: closes #218 (M3: v1.0 released, due 2027-01-15). Found by Ops 23 (#192), finding F1.

## Intent

At 375 px each Repayment schedule row (`frontend/app/components/MaturityProfile.tsx`) is one
non-wrapping flex line: label `w-24`, bar `flex-1`, figure `w-20`, citation chip. The chip
runs past the card and the whole company page pans sideways on AAPL, CP, CPB, MSFT (130 px)
and KO, QSR, ZTS (101 px). Let the row wrap: when the chip does not fit, it moves to its own
line, right-aligned under the figure. Where it fits (desktop), nothing changes.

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

- [x] T1 Row: `flex-wrap`, row gap; bar `min-w-12`; chip in a `ml-auto` wrapper.
- [x] T2 Render test `MaturityProfile.render.test.tsx` for AC 4.
- [x] T3 Mutate each of the three lines; record which test catches each.
- [x] T4 Local browser check (`make api`, `make web`): the seven filers at 375 px light and
      dark, and at 1280 px.
- [x] T5 Suites after the last edit; PR closing #218.

## Verification

**Browser** (`make api` on the dev DB + `make web`, same-origin iframe, the Ops 23 check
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

**Mutations** (each reverted line fails exactly one new test; restored after each):
- drop `flex-wrap` from the row → "each row wraps instead of overflowing its card"
- drop `ml-auto` from the chip wrapper → "the chip sits in a right-aligned wrapper…"
- drop `min-w-12` from the bar → "the bar keeps a minimum width…"

**Behaviour search.** Is anything else on the page an unwrappable row holding a chip? The
Ops 23 grid already measured every element past the right edge on all 22 pages at 375 px.
The repayment-schedule rows were the only ones, so no other component needs this change.

**Checks after the last edit**: `make web-test` **385 passed** (37 files; 381 before + 4
new); `make web-types` and `make web-lint` clean.

## Review focus

- 375 px was checked in a same-origin iframe in desktop Chrome, not on a real phone.
- The tests pin classes, not layout (jsdom has none); the layout evidence is the browser
  table above. Check that `ml-auto` takes no space when the chip shares the line (flex-grow
  on the bar resolves before auto margins).
- Checked on the dev DB. Only AAPL's schedule was compared to production (identical six
  figures); the other six are verified on production after deploy.

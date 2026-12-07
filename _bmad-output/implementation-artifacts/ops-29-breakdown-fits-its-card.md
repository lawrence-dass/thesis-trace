# Ops 29: an expanded breakdown fits its card at every width

Status: review
Date: 2026-12-07
Issue: closes #225 (M3, broken page; Lawrence 2026-12-07). Found in Ops 28.

## Intent

Expanding a model's sub-signal breakdown (`SignalBreakdown`) makes every filer's company
page scroll sideways at 640–760 px (up to 130 px, SU). Make the breakdown fit its card.

## Measurement (T1, dev DB, SU, all `<details>` open)

The component table's narrowest possible width is ~725 px: Component 201 (one line from
`sm`, Ops 17), Input 66–75, Weight 57, Adds 117 (the footer's "Insufficient data"), Sources
276 (one 260 px chip such as "Total liabilities · FY2020 derived"). The card that holds it:

| Viewport | 640 | 704 | 768 | 784 | 816 |
|---|---|---|---|---|---|
| Card content (px) | 550 | 614 | 678 | 694 | 726 |
| Page overflow (px) | 130 | 66 | 2 | 0 | 0 |

At 784–815 px the page does not scroll, but the table still sticks out past its card
into the page's side padding. So moving the switch from `sm` to `md` (768) is not enough.

## Decision

D-29-1 (Lawrence, 2026-12-07): the stacked-to-table switch follows the CARD's width,
not the viewport's: a container query (`@container` / `@3xl`, 48 rem = 768 px of card,
~40 px above today's widest table). The table also sits in an `overflow-x-auto` wrapper, so
a future, longer source label scrolls inside the card instead of the page.

## Boundaries

- Layout only. No figure, text, order or column changes.
- `SignalBreakdown`, plus the two source chips it renders (`CitationChip`,
  `MarketSourceChip`): T3 found a 260 px chip in a 230 px card at 320 px (below).
  Other tables are not in #225.

## Acceptance criteria

1. Dev DB, all 13 live filers, every `<details>` open: no page overflow (document
   `scrollWidth` ≤ viewport) at 320, 375, 640–1100 in 16 px steps, and 1280 px.
2. At the same widths, no breakdown table extends past its card's content box.
3. The breakdown is a table when its card is at least 768 px wide, and stacked when it is
   narrower (checked at a card just below and just above 768).
4. Tests pin the container class, the `@3xl` table classes and the scroll wrapper;
   mutating each away fails a test.
5. `make web-test`, `make web-types` and `make web-lint` pass after the last edit.
6. Housekeeping: ops-25, ops-27 and ops-28 set to `done` (all merged).

## Tasks

- [x] T1 Measure the table's columns and the card's width (above).
- [x] T2 Switch `sm:` to `@3xl:` in SignalBreakdown; add the container and scroll wrapper.
- [x] T3 Sweep AC 1–3 in the browser, all folds open.
- [x] T4 Tests and mutations; frontend checks after the last edit.
- [x] T5 Housekeeping (AC 6); story to `review`.

## Verification

Dev DB, `make api` + `make web` from the worktree, desktop Chrome, page in a same-origin
iframe resized in place, every `<details>` opened after load. Per width: page overflow =
document `scrollWidth` − width; "inside" = widest breakdown table − its container; "mode" =
the table's header shows exactly when its container is ≥ 768 px.

**Found in T3, fixed here.** The first sweep after T2 was clean at 640–1280 px, but at
320 px the stacked layout was 30 px wider than its 230 px card. The stacked layout is still
a `<table>`, so its widest unbreakable item sets every cell's width: a 260 px source chip
("Total liabilities · FY2020 · DERIVED ▾", "Bank of Canada rate · 2020-12-31"), both chips
being `inline-flex` with no wrap. Before this story the chips stuck out of the card into the
page's padding (no page overflow, so #225's table never showed it). `max-w-full flex-wrap`
on both chips (and `max-w-full` on CitationChip's wrapper) lets a chip break between its
parts only when it does not fit. At 320 px they render on two lines inside the card
(screenshot checked: SU's Altman, Market Value of Equity).

**After the fix (AC 1–3).** All 13 filers (AAPL, BCE, CCJ, CP, CPB, KO, MSFT, NVDA, OTEX,
QSR, SHOP, SU, ZTS; 44–84 breakdown tables each), at 320, 375, 640–1104 in 16 px steps
and 1280 px (33 listed widths): page overflow 0, inside 0, mode mismatches 0 at every width. The
table first appears at an 864 px viewport (card 774 px); at 848 px (card 758) it stacks.
The scroll fallback is never used by today's data.

**Mutations (T4)**, each restored, run by `make py F=backend/.venv/ops29_mutations.py`
(gitignored), all CAUGHT by `SignalBreakdown.render.test.tsx`:
- `@container` removed; `overflow-x-auto` removed → "the table sits in a container with a
  scroll fallback" (both lenses)
- header back to `sm:table-header-group`; a cell back to `sm:table-cell` → "becomes a
  table at the card's @3xl, never the viewport's sm" (both lenses)
- CitationChip without `flex-wrap`; its wrapper without `max-w-full`; MarketSourceChip
  without `max-w-full` → "a source chip wider than a phone card wraps instead of sticking out"

**After the last edit:** see the PR body (suite counts, types, lint).

## Review focus

- Container queries in a `<table>` subtree: the container is a wrapping `<div>`, never the
  table itself (a table can't be an inline-size container without changing how wide it is).
- The chip change reaches every page that shows a citation chip (Fundamentals, What
  changed, score history), not just the breakdown. It can only wrap a chip that would
  otherwise overflow; checked on the company page only.
- Checked in desktop Chrome only, not on a real tablet or phone.

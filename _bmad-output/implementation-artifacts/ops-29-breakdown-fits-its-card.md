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
QSR, SHOP, SU, ZTS; 44–84 breakdown tables each), at 320, 375, 640–1088 in 16 px steps
and 1280 px (32 widths): page overflow 0, inside 0, mode mismatches 0 at every width. The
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

## Codex review (2026-12-07)

Independent review of bb2fa26 under `docs/CODE_REVIEW.md`, in a separate worktree.
The runtime layout is correct. The original test coverage missed part of AC 4; that
verification gap is fixed. Status remains `review` until merge.

### Review findings

- [x] [Review][Patch][Blocking] F1: footer and constant-row container breakpoints could
  regress without a failing test (`SignalBreakdown.render.test.tsx:370`). The existing
  matrix only inspected the first body row/cell. With
  `make py F=backend/.venv/ops29_mutations.py`, removing `@3xl:table-footer-group`, removing
  the footer row's `@3xl:table-row`, or reverting the constant placeholders to
  `sm:table-cell` each let `make web-test` exit 0, 392 passed. This is blocking against
  AC 4's explicit mutation requirement, not a demonstrated defect in the shipped CSS.
  Fixed in 71a9f8b: include Beneish, assert literal row/placeholder counts before loops,
  and check every body/footer cell and the footer group/row. All three now exit 2 with
  assertion failures in `the breakdown fits its card (Ops 29) > '<model>': becomes a
  table at the card's @3xl, never the viewport's sm` (Piotroski for the footer mutations,
  Beneish for the constant). Also corrected the old test comment: code correctly uses
  container width; its comment incorrectly said viewport width 640 px.
- [x] [Review][Patch][Nit] F2: the listed browser widths total 33, not 32
  (`ops-29-breakdown-fits-its-card.md:78`): 640–1104 by 16 is 30 widths, plus 320, 375
  and 1280. Fixed the story's count in d6b3488. The independent check below also adds
  1100 explicitly, giving 34 widths. The historical PR-body claim was not edited.
  **Author's correction (2026-12-07):** the count was right and the range was wrong. The
  sweep loop was `for (w = 640; w <= 1100; w += 16)`, whose last step is 1088, not 1104:
  2 + 29 + 1 = 32 widths. Line 78 now says 640–1088 and 32; the PR body says the same.
  Codex's own sweep above did cover 1104, so AC 1's coverage is unaffected.

### Independent criteria checks

- **AC 1 and 2 met:** a production build against the read-only local API, all 13 named
  filers, every `<details>` open, 34 widths in both themes: 884 report measurements and
  56,236 breakdown-table observations. Zero page overflow, zero tables past their card,
  zero mode/stack-label visibility mismatches. Assert both table kinds and a populated
  report before measuring; no empty-page pass. Table text/order is unchanged across widths
  and themes. The 34 widths are 320, 375, 640–1104 by 16, 1100 and 1280.
- **AC 3 met:** with SU at 1280, set every breakdown container to exactly 767, 768 and
  769 px. Header/body/footer displays and stack labels switch at 768, with zero mismatches.
- **AC 4 met after F1:** 16 independent reversible class mutations, including the seven
  author cases, footer group/row, body group/row, constant/footer placeholders, stack
  labels and both chips' wrapping/width tokens. Each is counted only for a named assertion
  failure, never a crash. Every source file is restored in a `finally` block.
- **AC 5:** final frontend checks run after this record's last edit; exact results and
  backend checks are in the review completion report.
- **AC 6 met:** Ops 25, 27 and 28 story statuses are `done`, with their merges already
  on main. Ops 29 stays `review`; sprint status has no Ops 29 entry to change.

Browser commands: `node /private/tmp/ops29-layout.cjs` exits 0 for the matrix and exact
boundary checks. A forced 1600 px source makes the inner scroller 2057 px wide inside
1190 px, while page overflow stays 0. `node /private/tmp/ops29-interaction.cjs` exits 0:
Tab reaches the far control and scrolls 867 px; a real wrapped citation at 320 px opens
with Enter, portals to the body within x=12–308 px, and Escape restores trigger focus.
SU's 320 px row and citation screenshots were inspected. No financial links were followed.
The first probe's replayed favicon 404 was separated from report-render errors; the final
sweep has no report console/runtime errors.

### Rejected review suggestions

- **false — scroll fallback never exercised:** the forced source and keyboard check above
  exercise it without changing stored rows or the API.
- **false — interaction unverified:** the real citation keyboard/portal/focus check above
  covers the new wrapper's clipping risk. Other chip callers share the unchanged portal;
  all-fold report sweeps include Fundamentals, What Changed and score history.
- **false — threshold inferred from utility names:** the exact 767/768/769 px container
  checks establish the boundary directly.
- **low — add a tracked browser harness:** current class assertions are intentionally
  paired with the story's manual browser checks. Building a persistent browser framework
  exceeds this bounded layout story; the temporary probes and exact commands are recorded
  here, and no new framework was added. This rejects the proposal, not the value of
  rerunning geometry after future layout changes.

All four review layers completed. The blind, acceptance and verification-gap footer
reports share F1's root cause; the stale test comment is corrected with that test.
No changes to figure/text/order, production logic or database schema. No dev/production
rows changed, financial-provider requests, deploy or merge. Production, other browser
engines and physical devices were not checked.

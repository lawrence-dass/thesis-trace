# Ops 30: methodology pages name their model

Status: review
Date: 2026-12-07
Issue: closes #219 (moved to M3 by Lawrence, 2026-12-07). Found by the Ops 23 walk-through.

## Intent

`/methodology/<model>` prints the machine key (`piotroski`, `reverse_dcf`) where a reader
expects a name. Show the model's name instead, from one shared name map.

## Where the key is printed (T1)

`frontend/app/methodology/[model]/page.tsx`:
- line 103, the `<h1>` when the API has no methodology for the key;
- line 117, the page's `<h1>`;
- line 250, the worked example's sentence "— the `piotroski` score shown on …".

The browser tab title is site-wide (`layout.tsx`), not per page, so it prints no key.

The same names already live in four identical `MODEL_LABEL` maps (WhatChanged,
ProvenanceFooter, ComparisonReport, CompanyReport), none with `reverse_dcf`.

## Decisions (Lawrence, 2026-12-07)

- D-30-1: one shared map, `frontend/app/lib/modelLabels.ts`; the methodology page and all
  four existing places import it, and the four copies are deleted.
- D-30-2: `reverse_dcf` is "Reverse DCF", naming the method like the other four pages.

## Boundaries

- Names only. Every existing label keeps its exact text; no other copy or layout changes.
- An unknown key still renders as itself (today's fallback, `?? key`), never blank.

## Acceptance criteria

1. The five methodology pages' headings read "Piotroski F-Score", "Altman Z-Score",
   "Beneish M-Score", "Sloan Accruals" and "Reverse DCF" (dev, rendered in a browser).
2. The worked-example total names the model and reads naturally for all four models that
   have one: "= {value} — {name}, as shown on {ticker}'s report for this year." (not
   "the Piotroski F-Score score").
3. An unknown key (`/methodology/nope`) shows `nope` as its heading, as today.
4. One `MODEL_LABEL`-style map remains in `frontend/app` (behaviour grep: the four label
   strings appear in one non-test source file).
5. Tests pin each heading literally; mutating the map or a page's use of it fails a test.
6. `make web-test`, `make web-types`, `make web-lint` pass after the last edit.

## Tasks

- [x] T1 Find every place the key is printed (above).
- [x] T2 Shared map; methodology page uses it in all three places; four copies import it.
- [x] T3 Tests with literal names; mutations.
- [x] T4 Browser: the five pages + one unknown key; company and compare pages unchanged.
- [x] T5 Frontend checks after the last edit; story to `review`.

## Verification

**Code (T2).** `frontend/app/lib/modelLabels.ts` holds `MODEL_LABEL` and `modelLabel(key)`,
which returns the key for anything it does not name (own-property check, so
`constructor` stays `constructor`). The methodology page uses it in all three places;
WhatChanged, ProvenanceFooter, ComparisonReport and CompanyReport import the map and
keep their `MODEL_LABEL[x] ?? x` calls unchanged. AC 4 behaviour grep: `"Altman Z-Score"`,
`"Sloan Accruals"` and `"Beneish M-Score"` appear in one non-test source file, the map.

**Tests (T3).** `page.headings.test.tsx`, literal names: the four academic pages' heading
and worked-example total, Reverse DCF's heading, an unknown key (`nope`), a known model the
API reports as not available (the unknown-key case alone cannot tell a labelled heading
from a raw one; found writing the mutations), and the own-property guard.

**Mutations**, each restored, run by `make py F=.mockups/ops30_mutations.py` (gitignored),
all CAUGHT:
- map: Piotroski renamed → piotroski heading test, and the company report's trend-wiring
  test (proof the company page reads the shared map)
- map: `reverse_dcf` removed → "reverse_dcf: Reverse DCF"
- own-property guard dropped → "a key that names an Object property is still just a key"
- page `<h1>` back to `{m.model}` → 4 academic + reverse_dcf heading tests
- not-found `<h1>` back to `{model}` → "a known model with no methodology served…"
- total back to "the {key} score shown on" → the 4 academic worked-example tests

**Browser (T4, dev DB, `make api` + `make web` from the worktree).** Rendered headings:
Piotroski F-Score, Altman Z-Score, Beneish M-Score, Sloan Accruals, Reverse DCF; `nope`
for `/methodology/nope`. Totals, e.g. "= 6 — Piotroski F-Score, as shown on QSR's report
for this year." The only remaining key text on each page is its formula version
(`piotroski_v1`), shown deliberately. `/company/QSR` and `/compare?tickers=QSR,CPB,ZTS`:
no raw model key in visible text; the footer reads "Piotroski F-Score: piotroski_v1" etc.

**After the last edit:** see the PR body.

## Review focus

- The four consumers now share one import: a wrong key in the shared map would rename
  a model everywhere at once.
- The shared map gains `reverse_dcf`, so any consumer that ever receives that key now
  prints "Reverse DCF" instead of the key. None does on today's pages (checked above).
- Not checked on production or a phone; headings are plain text with no layout change.

## Codex review (2026-12-07)

Independent review of 360ead3 under `docs/CODE_REVIEW.md` in a separate worktree.
Clean review: all four review layers completed, with no confirmed blocking, should-fix
or nit finding. No production code or tests needed changing. Status stays `review`.

### Criteria and evidence

- **AC 1 met:** actual Chrome renders show the five literal names in AC 1, at 375 and
  1280 px in both themes. Piotroski's 375 px screenshot was inspected.
- **AC 2 met:** each of the four academic pages has exactly one worked-example total
  with the literal expected model name and natural sentence. The number is independently
  checked against QSR's local API overview score for the verdict's fiscal year; no model
  helper or page formatter is used to build that expectation. Figures are unchanged.
- **AC 3 met:** `/methodology/nope` renders `nope`; additionally
  `/methodology/constructor` renders `constructor`. Neither renders a blank or error page.
- **AC 4 met:** behaviour grep finds one object map with the four literal labels, in
  `app/lib/modelLabels.ts`. The four deleted maps had identical labels; their call sites
  retain their fallback semantics. Pre-existing model-name comments in `termDefinitions`
  are prose, not another map. All five consumers import the shared source.
- **AC 5 met:** new test expectations are literals, scoped to the actual heading and
  total; missing elements cannot pass. Ten mutations fail by named assertions: all five
  map entries, own-property guard, successful heading, unavailable heading, total wording,
  and unknown-key fallback. All source restored after each case.
- **AC 6:** final frontend commands run after this review record's last edit, along with
  the backend checks required by the guide. Exact results are in the completion report.

`node /private/tmp/ops30-browser.cjs` exits 0: 28 methodology renders (seven keys, two
widths, two themes), plus `/company/QSR` and `/compare?tickers=QSR,CPB,ZTS`, each showing
all four unchanged academic names; zero console/runtime errors. No financial links were
followed. The prototype-key probe's local API reads also complete without provider calls.

`make py F=backend/.venv/ops30_mutations.py` runs the six author cases plus independent
Altman/Beneish/Sloan label mutations and the unknown-key fallback mutation. Each nested
`make web-test` exits 2 with a named assertion failure, never only a crash. Map changes
fail the relevant literal methodology test; academic map changes additionally fail
existing company trend tests. Headings, unavailable heading, total and unknown-key cases
fail their matching `page.headings.test.tsx` tests. The driver restores files in `finally`.

### Rejected review suggestions

- **low — use the guarded helper in the four existing consumers too:** their direct-map
  fallback already behaved that way before this branch. No served response exercising an
  inherited Object key in those consumers was found; the changed methodology path is
  guarded and its real `constructor` page passes. Adding new guards to unchanged fallback
  behavior is outside this names-only extraction and not justified by a reachable defect.
- **false — successful methodology responses need missing-model coverage to satisfy the
  story:** the current API always supplies `model` for successful academic and reverse-DCF
  responses (`explanation/methodology.py`, `get_methodology` and
  `_reverse_dcf_methodology`). The optional TypeScript field also accommodates unavailable
  states. Removing defensive `?? model` is not one of the story's required behaviors;
  all actual heading/map usages are covered and mutation-checked. No extra hypothetical
  API shape or feature was added.

No failed review layers. Production, physical devices and other browser engines were
not checked. No dev/production database rows changed, no financial-provider requests,
no deploy and no merge. No Ops 30 entry exists in sprint status, so it is unchanged.

# Ops 39b: the report and methodology say the Piotroski score is ThesisTrace's adaptation

Status: done
Date: 2026-12-10
Issue: closes #244 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

ThesisTrace presents the score as "Piotroski F-Score" (`lib/modelLabels.ts`), but
`scoring/piotroski.py` departs from Piotroski's variable definitions in two ways that a
reader cannot see:

- **Closing total assets are the denominator of four ratios** (`piotroski.py:46-109`):
  ROA (`roa_positive`, `roa_increasing`, and the ROA side of `accruals`), cash from
  operations over assets (`accruals`), long-term debt over assets (`leverage_decreasing`)
  and revenue over assets (`asset_turnover_increasing`). The issue names three; the
  accruals signal's CFO/assets ratio is the fourth.

**What the paper says (T1, read 2026-12-10** from the Chicago GSB Selected Paper 84
reprint the issue links; printed page numbers):
- ROA and CFO: "scaled by beginning of the year total assets" (§2.3.1, p.7; Table 1,
  p.13). ACCRUAL: net income before extraordinary items less CFO, "scaled by beginning of
  the year total assets"; F_ACCRUAL = 1 if CFO > ROA (p.7).
- ΔLEVER: long-term debt "to average total assets" (§2.3.2, p.8; Table 1, p.13).
- ΔTURN: the paper disagrees with itself. §2.3.3 (p.8) says sales "scaled by beginning of
  the year total assets"; Table 1 (p.13) says "scaled by average total assets for the
  year". The page states both.
- EQ_OFFER: 1 "if the firm did not issue common equity in the year preceding portfolio
  formation" (p.8).

**Consequence for the tests (AC 4):** `roa_positive`, `cfo_positive` and `accruals`
compare two quantities over the SAME positive denominator (or none), so the denominator
cannot change their outcome. Only `roa_increasing`, `leverage_decreasing` and
`asset_turnover_increasing` can move, so those three plus `shares_not_diluted` are
pinned.
- **Net change in shares outstanding stands in for equity issuance**
  (`shares_not_diluted`, `piotroski.py:89-94`). A buyback can offset an issuance.

This matters: accuracy audit finding (`docs/v1-release-accuracy-audit.md`, line 28) found
that switching only to beginning assets reverses the ROA trend in 20 comparable
company-years. ZTS FY2025: closing-asset ROA falls 17.46% → 17.28%; beginning-asset ROA
rises 17.40% → 18.78%.

**This story discloses the method. It does not change it.** No score, band, run or spec
version changes.

## Boundaries

- No change to `scoring/piotroski.py`'s arithmetic or to `piotroski_v2.yaml`. No new spec
  version, so no rescore and no production data step: deploying the frontend is the whole
  release.
- `MODEL_LABEL` stays "Piotroski F-Score". The compare page, What changed and the
  provenance footer keep the short name. The adaptation is stated once on the report, at
  its first mention, and in full on the methodology page (the issue's own scope).
- **Where the disclosure text lives (decision, recommended):** in the methodology page's
  presentational copy (`methodology/[model]/narratives.tsx`), held true by a backend test
  that pins the BEHAVIOUR it describes (AC 4). The alternative, a new published field in
  the formula spec, would make a stamped spec carry new content or force a `piotroski_v3`
  with identical arithmetic: a second spec version, which is this project's split trigger.
- Changing to beginning or average assets, or to a filed issuance measure, is out of
  scope. Deferred until its effect on historical scores is evaluated (T6 files it).

## Acceptance criteria

1. **Report, first mention.** The first place the company report names the Piotroski
   model (top to bottom, as rendered) reads "ThesisTrace adaptation of the Piotroski
   F-Score", or carries that phrase directly beside the name, with a link to the
   methodology section of AC 2. Later mentions on the report keep the short name. Holds on
   a company with a complete Piotroski year and one with a range year (Ops 37).
2. **Methodology page.** `/methodology/piotroski` has a section, under a heading such as
   "How ThesisTrace adapts the F-Score", that states in plain language:
   (a) the four ratios that divide by closing (fiscal-year-end) total assets, by name;
   (b) what Piotroski's paper uses instead, quoted or paraphrased from the paper with a
   page citation;
   (c) that `shares_not_diluted` compares net shares outstanding year over year, a proxy
   for equity issuance that a buyback can offset;
   (d) that switching to beginning assets is under evaluation and is not applied.
3. **Reproducible example.** The section gives enough to reproduce ZTS FY2025's ROA
   direction from the published method: net income and closing total assets for FY2024
   and FY2025, both ROAs to two decimals (17.46% → 17.28%, values re-derived from the dev
   database in T1, not copied from the audit), and the signal's resulting outcome. The
   figures are literals in the page copy and in its test.
4. **The disclosure is enforced, not decorative** (conformance rule). Backend unit tests
   build fact sets where closing assets and the paper's denominator give OPPOSITE
   outcomes, and assert the closing-asset outcome, for `roa_increasing` (ZTS FY2025's
   real figures), `asset_turnover_increasing` (ZTS FY2025: closing falls, beginning
   rises) and `leverage_decreasing` (constructed: closing falls, average rises). A fourth
   asserts `shares_not_diluted` passes on a net fall in shares. The module docstring
   names the methodology section it holds true. Expected values are literals. (No
   compute_piotroski unit test existed before this story.)
5. **No figure moves.** Every Piotroski aggregate, band and signal outcome served by the
   API is unchanged: the backend suite passes with no golden or expectation edited, and
   `git diff main -- backend/scoring backend/formulas` is empty.
6. **Frontend tests** cover AC 1 (first mention carries the phrase and the link; a later
   mention does not) and AC 2/3 (the section's headings, the four ratio names and the ZTS
   literals render).
7. **Checks after the last edit** (`make test`, `make lint`, `make web-test`), with the key
   lines mutated and the catching test named in the PR body.

## Tasks

- [x] T1 Ground the copy.
  - [x] Read Piotroski's variable definitions (paper p.15, the issue's link) and record
        the denominator he uses for ROA, CFO, ΔLEVER and ΔTURN, and his EQ_OFFER
        definition, with page numbers. **Needs one web domain:
        `oldschoolvalue.s3.amazonaws.com`** (ask in the single permission request).
  - [x] Re-derive ZTS FY2024/FY2025 net income, total assets and both ROAs from the dev
        DB with a scratch script (`make py F=`), both closing- and beginning-asset, and
        confirm the audit's four percentages.
  - [x] Render the ZTS report and note which element is the first mention (AC 1).
- [x] T2 Backend behaviour tests (AC 4), literals only. Mutate: switch one denominator to
      the prior year's assets in `piotroski.py`, confirm the new test fails, restore.
- [x] T3 Methodology section (AC 2, AC 3) in `narratives.tsx` / `page.tsx`, with tests
      (AC 6).
- [x] T4 Report first mention (AC 1), with tests (AC 6).
- [x] T5 Live-data DoD.
  - [x] (1) `engineering-findings.yaml`: check for an existing Piotroski-denominator entry
        before writing a new one.
  - [x] (2) No EDGAR fetch: the story changes no mapping or figure, and the ZTS operands
        come from the dev store's already-ingested facts (T1). State this in the record.
  - [x] (3)-(4) Not applicable: no coverage gap is being fixed and no golden entry is
        written.
  - [x] (5) Browser: ZTS report (range year, Ops 37 path) and QSR report (complete year,
        the methodology worked example's subject), plus `/methodology/piotroski`, in
        light and dark themes. Confirm the link lands on the new section.
  - [x] (6) Record the verification in `engineering-findings.yaml`
        (`piotroski_adaptation_disclosed`), including the paper's definitions from T1.
  - [x] (7) Triage anything found: blocking only if it contradicts these ACs or is a
        wrong figure already on a page.
- [x] T6 File the deferred method change as a backlog issue (`enhancement`, no milestone):
      "Evaluate Piotroski's beginning/average-asset denominators and a filed issuance
      measure", citing the 20 company-years and ZTS. Link it from the methodology
      section's AC 2(d) sentence only if that sentence doesn't then promise a date.
- [x] T7 `sprint-status.yaml`: add `ops-39b-piotroski-wording: review` when the PR opens.
- [x] T8 Checks after the last edit (AC 7), PR closing #244 with suite counts and
      mutations, Codex one-liner. After merge: frontend-only deploy (no data step), then
      check the production report and methodology page. Done 2026-12-10: PR #262 merged
      as 965265b; Vercel production deployment succeeded; production checks in
      `engineering-findings.yaml` (`piotroski_adaptation_disclosed.production`).

## Verification

Recorded in `engineering-findings.yaml` (`piotroski_adaptation_disclosed`). The audit's
"20 company-years" re-derived from the dev store: 20 of 168 across the 13 production
filers (24 of 184 with NKE). First mention: the first version put the note below the
verdict glyph, whose axis label already named Piotroski. Codex's review (blocking) moved
it above the glyph in ed8f64f, and a re-render of ZTS at 2ad5c35 confirmed the note is
now the first text naming Piotroski. The same review counted three differences against
the copy's "two" (248c88c) and replaced the plain anchor with Next's Link, which
`make web-lint` requires (2ad5c35). The browser check found one defect, fixed: the
section anchor's `scroll-mt-6` left its heading under the sticky header. Backlog: #261 (method change). README follow-up noted on #194. Suite counts and
mutations are in the PR body.

## Dev Notes

- The worked example on the methodology page is QSR (`WORKED_EXAMPLE_TICKER`). The ZTS
  example in AC 3 is separate text in the new section. Do not change the worked-example
  ticker.
- `signalLabels.json` must stay equal to `explanation/signal_labels.py`
  (`test_signal_labels.py`). This story should not need to touch either.
- The spec's `bands` comment says "Faithful to Piotroski (2000)". That is about the band
  cutoffs and stays true; do not reword it.

### Out of scope / deferred

- **Split-basis dilution** (Apple FY2014/FY2020): Ops 39a, #243.
- **Beginning/average assets and a filed issuance measure:** backlog issue from T6,
  after v1.0.
- **Audit finding 10, Piotroski citations omitting operands** (e.g. current ratio cites
  current-year values only): not in the M3 list. Not fixed here.
- **README line 12** ("four well-known forensic models"): the README is #194's. Note in
  #194 that it should say Piotroski runs as ThesisTrace's adaptation.
- **Pinning the disclosure in the formula spec** as a published field: only if a later
  spec version is needed for another reason.

## Review focus

- AC 2(b): the paper's definitions are paraphrased by hand. Check them against p.15, not
  against this story.
- AC 4's tests are the only thing keeping the methodology text true. Check that each one
  fails if the denominator moves to prior-year assets.
- The "first mention" element was chosen by rendering. A layout change could move it.
- Production verified 2026-12-10 after merge (T8).

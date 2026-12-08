# Ops 36: the README matches what is live, and v1.0 is tagged

Status: in-progress
Date: 2026-12-08
Issue: closes #194 (M3: v1.0 released, due 2027-01-15). The last open v1.0 item.

## Intent

The README is the first thing a visitor reads, and every line in it is a claim. Several
are already stale (test counts, merged-PR count, "in progress" work, screenshots taken
before the fundamentals and score-history redesigns). Bring every claim in line with the
live product and D13 (`foundational-decisions.md`, the v1.0 scope record from Ops 25),
then tag and publish v1.0.

## Boundaries

- Documentation and screenshots only. No code, data, spec, migration or deploy change.
- No new work is promised. Anything v1.0 leaves out points at an existing backlog issue
  (D13's #213, #215, #219, #222; #233 is backlog too). Nothing joins a milestone.
- Every claim is checked against the code, the live production API or GitHub. None is
  written from memory, including the counts.
- Tagging, publishing the release and closing milestones are outward-facing: each needs
  Lawrence's explicit yes at the moment it happens.

## Acceptance criteria

1. **Claims audit.** Every factual claim in `README.md` is listed in a table here (claim,
   source checked, result), and each one is true at the commit the PR merges. That includes
   the models and features listed, the 13 companies, the principles table (rounding policy,
   the decision count, append-only history, the optional LLM), the architecture diagram's
   providers, the test counts, the project counts, and the "how it was built" status.
2. **v1.0 scope stated.** The README says what v1.0 ships per D13 (Quality/Health and
   Integrity & Evidence in full; Value: reverse DCF only; Growth: none yet), which filers
   are hand-verified (9) and which are not (4, `pending_fixture`), and links the known
   limits to their backlog issues. The wording agrees with D13; it does not restate it.
3. **Screenshots are current.** `docs/images/compare.png` and `company-report.png` are
   re-taken from production at one stated width and theme, and their alt text describes
   what they show.
4. **Links work.** Every link and anchor in the README resolves (live site, methodology,
   in-page anchors, repository files), checked rather than assumed.
5. **Checks pass after the last edit** (`make test`, `make lint`, `make web-test`), and
   the PR carries the session handover (Git rule 6).
6. **After merge, with a yes for each:** an annotated tag `v1.0` on the merge commit on
   `main`; a GitHub release from it whose notes summarise what ships, how it is verified,
   and what is left out (with issue links); then milestones M1, M2 and M3 closed.

## Tasks

- [ ] T1 Claims audit: table of every README claim against code, production API, GitHub.
- [ ] T2 Rewrite the stale lines; add the v1.0 scope and limits (AC 2).
- [ ] T3 Re-take both screenshots from production; update alt text.
- [ ] T4 Check every link; run the checks; commit; PR closing #194 with the handover.
- [ ] T5 After merge: tag, release notes, release, milestones; one yes per step.

## Verification

### T1 Claims audit (2026-12-08, against `main` at `9ffe221`)

Read-only: code and specs in the worktree, the live site (HTTP status of each link), and
GitHub (`gh`). Result key: **true**, **stale** (was true, no longer), **false** (never
quite true), **gap** (true but a shipped feature is missing from the README).

| # | README claim (line) | Checked against | Result |
|---|---|---|---|
| 1 | Four models + reverse DCF (12) | `backend/formulas/specs/`: piotroski, altman, beneish, sloan, reverse_dcf v1/v2 | true |
| 2 | LLM never produces a figure; optional Claude Haiku rewrite only; public site never calls it (14, 26) | `explanation/llm.py:16` `claude-haiku-4-5`; `api/routes.py:97-107` returns `llm_rewrite: False`, "a read never calls the LLM" | true |
| 3 | Every displayed value resolves to accession, concept, period, source (27) | Ops 33 T6 citation checks on production (AAPL, CP, KO) | true (not re-tested here) |
| 4 | Missing input propagates as `insufficient_data` (28) | 18 files across `scoring/` and frontend components | true |
| 5 | Money is `Decimal`, "rounded by **one** enumerated policy (`ROUND_HALF_EVEN`)" (29) | The four model specs and `formulas/engine.py` use HALF_EVEN; `brand_carrying_value_v1`, `brand_ten_percent_disclosure_v1` and the fundamentals breakdown (`fundamentals/engine.py:406`) use HALF_UP | **false**: every mode is named, but there are two |
| 6 | Formulas are versioned YAML, e.g. `piotroski_v1.yaml`; runs record their version (30) | 15 specs in `formulas/specs/` | true |
| 7 | History append-only; an amendment supersedes, nothing overwritten (31) | Ops 33: re-selection superseded rows, deleted none | true |
| 8 | 21 architecture decisions (33, 108) | Spine: AD-1 … AD-21 | true |
| 9 | 9 Piotroski tests, 8 Beneish indices, 5 Altman components (40) | `signals:` lists in the three specs: 9, 8, 5 | true |
| 10 | What changed; multi-year trajectory per model (41) | `CompanyReport.tsx` (WhatChanged, `TrajectoryChip`), score trend cards (Ops 21) | true |
| 11 | Reverse DCF with discount-rate × terminal-growth sensitivity (42) | `reverse_dcf_v2.yaml:198` `sensitivity_axes` | true |
| 12 | Debt maturity and near-term refinancing (43) | `debt_maturity_profile_v2`, `near_term_debt_share_v1` | true |
| 13 | Methodology pages with formula and worked example (44) | `methodology/[model]/page.tsx:233` | true |
| 14 | Compare up to four (45) | `compare/ComparisonReport.tsx:103` `.slice(0, 4)` | true |
| 15 | Report sections | `CompanyReport.tsx`: fundamentals "out of every $1" + breakdown, Acquired Brands, data-quality warnings; methodology "Which report a figure comes from" | **gap**: none of these is listed |
| 16 | 13 companies, named (47) | `pipeline/universe.py`: same 13 | true |
| 17 | US-GAAP 10-K and IFRS 40-F filers (47) | `universe.py:7,38` | true |
| 18 | Diagram providers: EDGAR, Tiingo (53-56) | `ingestion/fx.py`, `raw_store/fx_rates.py`: Bank of Canada FX is ingested too; the tech-stack table already names it | **gap** in the diagram |
| 19 | Pages cached, refreshed hourly; ~45 s cold start hidden (82) | `lib/api.ts:5-6,28` `REVALIDATE_SECONDS = 3600` | true |
| 20 | 9 hand-verified, 4 `pending_fixture` (90) | `phase1_golden.yaml`: 9 `status: active`; D13 | true |
| 21 | "680 backend tests and over 90 frontend tests" (91) | Last full runs: 1,344 backend, 405 frontend (re-measured in T4) | **stale** |
| 22 | Backend CI on Postgres 17 (91) | `ci.yml:14` `postgres:17` | true |
| 23 | Tech stack: Next 16, React 19, Tailwind 4, Vitest, FastAPI, Pydantic 2, SQLAlchemy 2 + asyncpg, Python 3.12, Node 22 (99-104, 114) | `package.json`, `pyproject.toml`, `ci.yml:46,80` | true |
| 24 | "9 completed epics, 69 stories and 155 merged pull requests since July 2026" (108) | `sprint-status.yaml`: 10 epics done (1-6, 10-13), 7-9 blocked; 79 epic stories done + 37 Ops story files; `gh`: 208 merged PRs, first 2026-07-21 | **stale** |
| 25 | "In progress: acquisition performance" (110) | Epic 13 `done`; Acquired Brands is live on the page | **stale** |
| 26 | "Planned: value and growth lenses, and filing-grounded Q&A" (110) | D13 (rest of Value, Growth after v1.0); `epics.md` Epic 8, 9 headline-only | true |
| 27 | `make` targets db-up, migrate, api, web, test, web-test, pipeline (117-126) | `Makefile`: all 7 present | true |
| 28 | `EDGAR_CONTACT` must be set (126) | `.env.example:14` | true |
| 29 | Repository guide directories (131-141) | All 16 listed paths exist; `fundamentals/`, `data_quality/`, `pipeline/`, `segments/` exist and are not listed | true, with a **gap** |
| 30 | Links: live site, methodology, CI and nightly badges (5-8) | HTTP 200 for each; `/compare` and `/company/SHOP` also 200 | true |
| 31 | Screenshots (10, 37) | `docs/images/*.png` last changed 2026-11-24, before the fundamentals (Ops 19-20) and score-trend (Ops 21) redesigns | **stale** |

**Found beyond the README.** D13's "Deliberately left out of v1.0" list names #213, #215,
#219 and #222 as backlog. All four were fixed and closed on 2026-12-07 (PRs #224, #229,
#228, #226), and #233 merged as #239 on 2026-12-08. No backlog issue is open: #194 is
the only open issue in the repository. AC 2 asks the README to agree with D13, so D13's
list must be corrected before the README can quote it.

## Review focus

- Is any README claim false against the code or production today? Counts drift fastest.
- Does the v1.0 scope wording agree with D13, without promising Value/Growth dates?
- The release notes are public and permanent once published: check them before T5.

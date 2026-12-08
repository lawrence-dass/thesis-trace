# Ops 36: the README matches what is live, and v1.0 is tagged

Status: review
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
- No new work is promised, and nothing joins a milestone. What v1.0 does not build is
  named as D13 names it (the rest of Value, Growth, filing Q&A), with no dates.
- D13's "deliberately left out" list (#213, #215, #219, #222) was fixed on 2026-12-07.
  Correcting that list is in scope (Lawrence, 2026-12-08), because AC 2 needs the README
  to agree with D13. The original decision text stays readable.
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
   are hand-verified (9) and which are not (4, `pending_fixture`), and what is not built
   yet. The wording agrees with D13, and D13's left-out list records that its four issues
   were fixed before release, each with its PR.
3. **Screenshots are current.** `docs/images/compare.png` and `company-report.png` are
   re-taken from production at one stated width and theme, and their alt text describes
   what they show.
4. **Links work.** Every link and anchor in the README resolves (live site, methodology,
   in-page anchors, repository files), checked rather than assumed.
5. **Checks pass after the last edit** (`make test`, `make lint`, `make web-test`), and
   the PR carries the session handover (Git rule 6).
6. **After merge, with a yes for each:** an annotated tag `v1.0.0` (Lawrence, 2026-12-08) on the merge commit on
   `main`; a GitHub release from it whose notes summarise what ships, how it is verified,
   and what is left out (with issue links); then milestones M1, M2 and M3 closed.

## Tasks

- [x] T1 Claims audit: table of every README claim against code, production API, GitHub.
- [x] T2 Correct D13's left-out list; rewrite the stale lines; add the v1.0 scope (AC 2).
- [x] T3 Re-take both screenshots from production; update alt text.
- [x] T4 Check every link; run the checks; commit; PR closing #194 with the handover.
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
#219 and #222 as backlog. All four issue records closed on 2026-12-07, but #229 only
shipped the Mermaid part of #215; Vitest remains 3.2.7. The other fixes shipped in
#224, #228 and #226, and #233 merged as #239 on 2026-12-08. At the audit time #194 was
the only open issue in the repository. AC 2 asks the README to agree with D13, so D13's
list must be corrected before the README can quote it.

### T2 Rewrite

- **D13:** the left-out list keeps its four entries as decided, under a dated note that
  the issue records closed before release (#213 by #224, #219 by #228, #222 by #226;
  #229 shipped only #215's Mermaid part, with Vitest still 3.2.7).
  The katex line was checked, not assumed: `package-lock.json` resolves mermaid 12.4.1 and
  katex 0.18.10, outside the advisory's 0.11.0–0.18.1 (Ops 31 T2).
- **README**, each audit finding:
  - #5 rounding: now "a mode named in its spec (`ROUND_HALF_EVEN` for the four models)".
  - #15 gap: added fundamentals, acquired brands (carrying value and write-downs, as
    `AcquiredBrands.tsx` shows them), data-quality warnings, and source selection.
    "Trajectory" became "trend" to match `ModelTrendCard`.
  - #18 gap: Bank of Canada FX added to the diagram and the write-path sentence.
  - #21 tests: 1,344 / 405, to be re-measured in T4 after the last edit.
  - #24, #25: "10 completed epics, over 110 stories, over 200 merged pull requests";
    "In progress" replaced by an "After v1.0" line with no dates. The rounded-down
    counts stay true as this story and any fix PR add to them.
  - #29 gap: `pipeline/`, `data_quality/`, `segments/`, `fundamentals/` added.
- **New "What v1.0 covers" section** (AC 2): D13's lens table, condensed, linked to D13,
  plus which filers are hand-verified. It names what is not built, without dates.

### T3 Screenshots (2026-12-08, production)

Local headless Chrome (`--headless=new --force-dark-mode --hide-scrollbars`), **1440 px
wide, dark theme**, the same width and theme as the 2026-11-24 images. Each frame is taken
at its final size from the top of the page, not cropped.

| Image | Page | Size | What it shows |
|---|---|---|---|
| `compare.png` | `/compare?tickers=QSR,CPB,ZTS` | 1440 × 900 | Four verdicts per company, now with fiscal years; Altman and Beneish rows highlighted; QSR Beneish "FY2020 · later years insufficient" |
| `company-report.png` | `/company/SHOP` | 1440 × 1880 | Header and section tabs, "out of every $1" fundamentals with citation chips, verdict overview, Rewards / "Risks: None currently", the four score cards |

The old report image showed "18 open data-quality issues: ambiguous_selection"; Ops 32/33
closed those, and the new image shows "None currently". Alt text describes each image's
content, and was checked against it (e.g. caveats appear on two of the four cards, so the
alt text says "where one applies").

**Found while checking:** 11 of 13 production pages show "No earlier record to compare
against yet" under What changed (rendered DOM, one fetch per filer; OTEX and CPB show
changes). This is designed, not a fault: `diff/engine.py` pins the comparison to just
before the latest filing was ingested (`latest_filing_pivot`), and for 11 filers that
filing came with the first load. The README line "What changed since the previous filing"
overstated it, and now says changes appear once a company has filed again since it was
added.

### T4 Checks (after the last edit, 2026-12-08)

- `make test` (worktree): **1344 passed**, 1 warning (the existing golden-fixture one).
- `make lint` (worktree): all checks passed.
- `make web-test`: **39 files, 405 passed**. Run in the main checkout at `9ffe221`, the
  branch's base: the worktree has no `node_modules`, and the branch changes no frontend
  file (`git diff --name-only origin/main...HEAD`: README, two docs, two images).
- The README's "1,344 backend tests and 405 frontend tests" matches both.
- Mutations: not applicable, documentation only.
- **Links (AC 4)**, on GitHub's own rendering of the pushed branch (`gh api … contents`
  with `Accept: application/vnd.github.html`): the D13 link's fragment equals the rendered
  heading id `user-content-d13--what-v10-ships-re-times-d5-keeps-its-end-state-2026-12-07`;
  `#architecture` and `#verification` exist; the spine, SPEC, CLAUDE.md and both images
  exist on the branch. External links (live site, methodology, both badges) returned
  HTTP 200 in T1.
- The session handover joins this PR at `/session-end` (Git rule 6).

## Review focus

### Review findings (2026-12-08)

- [x] **Blocking, AC 1 — market-input attribution (`README.md:12,14,27,43`).**
  `reverse_dcf_v2.yaml:25-37,63-65` explicitly uses the fiscal-year-end close and
  identifies "today's price" as an earlier wording defect. `api/schemas.py` separates
  market sources (provider/date) from filing provenance. Corrected both price references
  and the claim that every input comes from a filed XBRL line.
- [x] **Blocking, AC 1 — rounding scope (`README.md:29`).** Fundamentals intentionally
  has no versioned presentation spec (`fundamentals/engine.py:10-12`); its largest-remainder
  cents and half-up percentages (`269-300`, `438-458`) contradict "every rounding step"
  being named in a spec. The parser also uses `float` (`ingestion/company_facts.py:295`),
  so the README must limit its Decimal promise to the calculations actually checked.
- [x] **Blocking, AC 1 — warning outcomes (`README.md:46`).**
  `test_inline_xbrl.py` preserves Company Facts on a source conflict, while
  `test_competing_same_year_amendments_remain_ambiguous` keeps an earlier selection
  when a new conflict appears. Neither case guarantees a blank figure.
- [x] **Blocking, AC 2 — incomplete dependency upgrade (`foundational-decisions.md:413`).**
  #215 is closed, but #229's body and Ops 31 explicitly shipped only Mermaid; Vitest
  remains `^3.2.7`. Record closure separately from implementation, without upgrading
  dependencies or reopening the issue.
- [x] **Blocking, AC 1 — missing-data aggregate claim (`README.md:28`).**
  `scoring/piotroski.py:piotroski_score` counts passing signals even when others are
  unavailable, so a signal's `insufficient_data` does not always propagate to a missing
  aggregate score. A read-only reproduction with an empty `FactLookup` returned
  9 `insufficient_data` signals and aggregate 0. Documented that limitation rather
  than changing the scorer here; release accuracy triage remains on hold separately.
- [x] **Blocking, AC 1 — incomplete claims audit (`T1`, rows 1-31).** Add checked
  evidence for read/write separation, cache misses/failures, free-tier design and
  keep-alive policy, golden verification scope, development-DB refusal and local ports.

### Completed claims audit — review supplement

The earlier T1 table records the author's original checks. Its broad conclusions in
rows 1/3/4/5/11/19/20 are superseded by the source-specific checks and corrected README
wording below. Each remaining operational claim now has a checked source rather than
being inferred from a target name or a declaration of intent.

| # | Final README claim | Checked source / reproduction | Result |
|---|---|---|---|
| 32 | Reverse DCF uses the fiscal-year-end price; financial inputs include market prices and FX | `reverse_dcf_v2.yaml:25-37,63-65`; `api/schemas.py:MarketSource` and `Provenance` | True after correcting both price-date references and separating market from filing provenance |
| 33 | Missing signals are explicit; Piotroski can still have a partial numeric total | `compute_piotroski` with an empty `FactLookup`: 9 unavailable signals, total 0; `piotroski_score` counts passes | True after narrowing the original aggregate guarantee; no scoring code changed |
| 34 | Model Decimal arithmetic and presentation rounding have distinct policies | Four model specs and `formulas/engine.py`; `fundamentals/engine.py:cents_summing_to_a_dollar,_percent_one_decimal`; parser `company_facts.py:295` uses float | True after limiting the promise to calculations and describing presentation policies separately |
| 35 | A warning need not remove a selected figure | `raw_store/repository.py:persist_inline_facts`; `test_inline_xbrl.py`; `test_competing_same_year_amendments_remain_ambiguous` | True after documenting retained selections |
| 36 | Provider access belongs to write-side ingestion; visitor requests do not score or fetch providers | `api/routes.py` only queries stored results; `.github/workflows/pipeline.yml`; explicit fetch tools in `scripts/filing_documents.py` and `ingestion/` | True after including explicit ingestion tools, not only the scheduled job |
| 37 | Free-tier deployment is a design goal, not a checked bill | `render.yaml:plan: free`; `.github/workflows/pipeline.yml` explains why the batch uses Actions instead of Render cron; `.claude/context/project-context.md` records Vercel/Render/Supabase | True as a design statement; current account billing was not independently checked and is no longer asserted |
| 38 | Cached responses refresh after 3600 seconds; cache misses can block or fail | `frontend/app/lib/api.ts:REVALIDATE_SECONDS,apiGet,apiGetAtBuild`; thrown failed fetches are not returned as empty data | True after qualifying the former "never waits" and "data only changes nightly" absolutes |
| 39 | Inactive free Supabase projects may pause; daily activity helps | [Current Supabase pausing policy](https://supabase.com/docs/guides/platform/free-project-pausing), checked 2026-12-08: too little database activity over a week, not specifically absence of writes; `.github/workflows/pipeline.yml:18-23` schedules daily runs | True after removing the guaranteed keep-alive claim |
| 40 | Failed API reads do not become empty cached responses; any failed company makes the pipeline exit nonzero | `api.ts:apiGet,apiGetAtBuild` (empty fallback only under explicit offline-build flag); `pipeline/run.py:478,525,562-563` | True; runtime visitor requests throw, and the pipeline raises on failed issuers |
| 41 | Golden checks cover listed fixture years and metrics, not every live year | `tests/golden/phase1_golden.yaml` has 9 active and 4 pending entries, with dated input/calculation records; `test_golden_dataset.py:test_active_companies_match_golden`; `scripts/verify_sga_golden.py` imports neither scoring nor formulas | True after naming the scope rather than suggesting all displayed figures are hand-verified |
| 42 | Live-data changes require coverage/browser checks, and findings are recorded | `CLAUDE.md` live-data DoD; `engineering-findings.yaml` records tag changes, amendment selection and browser-discovered defects | True as the documented workflow and incident record; no new SEC requests were made in this review |
| 43 | Tests refuse the dev database; local servers use API :8001 and frontend :3001 | `Makefile:test,api,web` and defaults; `tests/conftest.py:_resolve_test_db_url` compares database identity before drop/create | True; verified by the full test suite, including the safety guards |
| 44 | D13 names all shipped lens pieces and the 9/4 verification split; dependency closure is not proof of a Vitest upgrade | D13 lens table, golden company statuses, `package.json` and #229's explicit part-1 scope; #215 is closed | True after correcting the D13 annotation; no dependency work was added |
| 45 | Current screenshots and link labels describe the shipped surfaces | Both PNGs inspected: 1440×900 and 1440×1880, dark, QSR/CPB/ZTS comparison and SHOP overview; alt text matches the pictured content | Images and descriptions match; original capture is the author's production record |

The handover added during review is included in the branch and keeps the separate
accuracy-audit hold explicit. That untracked audit's nine live-figure findings have not
been verified or dismissed by this documentation review. T5 remains unstarted and still
requires Lawrence's explicit approval for each outward-facing action.

Review corrections are separate commits: market inputs `a2cd34a`, precision scope
`9aba1ba`, warning outcomes `75a20a0`, Vitest record `c14d595`, partial Piotroski
totals `84e08d0`, and audit coverage `f3ccaa8`. All six findings are fixed as
documentation corrections; no engine, mapping, data or dependency change was made.

Read-only review checks independently confirmed 9 external README URLs return 200,
all 8 internal targets exist, the D13 fragment matches GitHub's heading ID, 13 companies
are returned by production, 10 epics are done, 79 completed epic stories plus 37 Ops
files support "over 110", and GitHub reports 208 merged PRs. Both PNGs were inspected
at their stated dimensions. No mutation audit is named or applicable to this
documentation-only story. Final suite and lint results after the last edit are
recorded in the review reply. The sprint ledger has no OPS-36 key; it is unchanged.

The handover omission at `5572409` was fixed by the author's `cbb233d` while this
review was running; `0eb81bf` is the reviewed base. It is not an outstanding finding.
The updated handover separately holds the release for an untracked accuracy audit;
this README review does not verify those figure findings or authorize T5.

The blind and edge-case reviewers independently confirmed the rounding and warning
findings; these are duplicates of the entries above, not additional defects.
The verification-gap pass found no test gap in this documentation-only change.
The acceptance pass confirmed the missing audit rows and the now-resolved handover.

### Author's review focus

- Is any README claim false against the code or production today? Counts drift fastest.
- Does the v1.0 scope wording agree with D13, without promising Value/Growth dates?
- The release notes are public and permanent once published: check them before T5.

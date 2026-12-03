---
baseline_commit: dfda009
---

# Story 13.5c: Each filer's segment-kind, recorded as data

Status: review

GitHub issue: #184 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #184`.

## Story

As Lawrence (investor),
I want to know what a filer's "segment" actually means before any two are shown together,
so that a product category is never silently compared against a brand.

## Scope boundary (read first)

**One outcome: a stored row per issuer saying what its segments are, or why that cannot be said.**
One small versioned spec, one migration, one materializer wired beside the 13.5b stage. No mapping
change, no API, no page, no new segment figures.

**Decisions (Lawrence, 2026-12-03, all as recommended):**

- **D-n: where the kind lives.** Its own spec, `backend/segments/specs/segment_kinds_v1.yaml`, and its
  own table, `issuer_segment_kinds`, keyed (issuer_cik, kind_version). Not a field in the us-gaap
  mapping spec: `us-gaap_v20` is frozen, so a field there means `concepts_v22`, re-canonicalization
  of every filer and a production rescore, for a fact that changes no figure. Not a column on
  `segment_payloads`: only CPB has payloads, so ZTS, QSR and every `insufficient_data` filer would
  have nowhere to record theirs.
- **D-o: QSR is `brand`, with its exceptions stored.** The epic's AC says "individual brands at QSR".
  The dev store shows that is true of four of six FY2025 segments: Burger King, Tim Hortons, Popeyes
  and Firehouse Subs. International (998M revenue) and Restaurant Holdings (1,840M) are not brands.
  The row stores kind `brand` plus a `note` naming both exceptions.
- **D-p: filers the AC does not name are `insufficient_data`, reason `not_reviewed`.** That is AAPL,
  MSFT, NVDA and KO (added 2026-11-24, after this AC was written), and any other stored issuer.
  They DO report segments, so the reason must not say otherwise. BCE, SU and CCJ are
  `insufficient_data`, reason `out_of_scope_ifrs`.

## Acceptance Criteria

1. **Own table.** `issuer_segment_kinds`: issuer_cik (FK), kind_version, status, kind, reason_code,
   note, computed_at; unique on (issuer_cik, kind_version). A CHECK enforces: `ok` has a kind and no
   reason_code; `insufficient_data` has a reason_code and no kind.
2. **The three kinds are stored.** CPB `product_category`, ZTS `geography`, QSR `brand` (D-o).
3. **Absence is explicit (AD-16).** SHOP and CP: `insufficient_data` / `no_segment_axis`. OTEX:
   `insufficient_data` / `single_generic_member`, with `otex:ReportableSegmentMember` in the note.
   The rest per D-p. Every issuer the pipeline runs gets exactly one row; none is left without one,
   and no kind is defaulted.
4. **A payload cannot exist without a kind.** The loader rejects a spec in which a filer in
   `SEGMENT_AXES` (what the pipeline executes) has no `ok` kind. It also rejects an unknown kind, an
   unknown reason_code, an unread key, and a filer declared twice.
5. **Written beside the payloads.** The same pipeline stage, in the same transaction, writes the kind
   row; `make segments` writes it too. A second run leaves one row per issuer, and rows under another
   `kind_version` are never touched.
6. **Kind never licenses a cross-filer comparison.** The spec's top-level `note` states that two
   filers with the same kind are still not comparable. Enforcement in the page is 13.7b's AC.
7. **No figure changes.** `MAPPING_VERSION` stays `concepts_v21`; CPB's 48 dev payloads are identical
   before and after.

## Tasks / Subtasks

- [x] **0. Decisions D-n, D-o and D-p confirmed** and recorded above with the date.
- [x] **1. Spec and loader** (AC 2, 3, 4, 6): `backend/segments/specs/segment_kinds_v1.yaml`,
      `backend/segments/kinds.py`.
- [x] **2. Migration and model** (AC 1): parent `c4e8b1d93f27`, one head.
- [x] **3. Materializer and wiring** (AC 3, 5): upsert on the named constraint, refreshing every
      non-key column; `pipeline/run.py`; `segments/__main__.py`.
- [x] **4. Tests** (AC 1-6; AC 7 is proved on the dev store, task 6), counts asserted first. Expected
      kinds are literals in the test, never read from the spec. Each CHECK is exercised on the
      Alembic-created table, not only the ORM one.
- [x] **5. Mutation audit:** its own script, `scripts/verify_segment_kind_guards.py`, reusing the
      payload audit's reporter (it mutates three modules; that one mutates only `store.py`). Each
      mutation must be caught by a named failing assertion, not by a crash.
- [x] **6. Live-data DoD**
  - [x] (1) `engineering-findings.yaml` checked for an existing answer (done while drafting, below).
  - [x] (2) Per-year company-facts check: N/A. Company-facts carries no dimensions, and no concept or
        figure is mapped here. No EDGAR fetch; no ticker or CIK is requested.
  - [x] (3) Mapping spec `note`s read for CPB and QSR before any kind is called wrong.
  - [x] (4) Golden fixture: N/A, no golden entry here (13.6b).
  - [x] (5) Browser: N/A, nothing renders (13.7b).
  - [x] (6) `make migrate` then `make segments` on dev, twice: one row per issuer, the AC 2-3 values,
        48 CPB payloads unchanged. Record `story_13_5c_segment_kinds_recorded` in
        `engineering-findings.yaml` and `CURATED_SECTIONS`.
  - [x] (7) Anything found is triaged blocking or deferred: nothing blocking; deferrals listed below.
- [x] **7. Close.** `make test` and `make lint` after the last edit, all segment audits, status
      `review`, commit, push, PR, Codex prompt.

## Dev Notes

### Evidence already gathered (dev store and findings, 2026-12-03, no fetch)

- Kinds for CPB, ZTS, QSR: `segment_and_brand_intangible_tagging_across_filers` (latest 10-K
  instances, live, 2026-09-08). Members re-read from dev `raw_facts` today.
- ZTS is `geography` on its two reportable segments, United States and International. The axis also
  carries `AllOtherSegmentsMember` and `ManufacturingResearchCorporateMember`, which are not
  geographies; its note names them, the same treatment as QSR.
- SHOP, CP, OTEX: `acquisition_epic_scoped_to_us_gaap_filers` (live, 2026-09-08). **Limit:** that
  survey read ONE 10-K each, the latest. The dev store holds no Inline XBRL facts for these three, so
  it can neither confirm nor contradict it. The notes must say "latest 10-K surveyed 2026-09-08",
  never "has never reported segments".
- AAPL, MSFT, NVDA and KO all carry `us-gaap:StatementBusinessSegmentsAxis` in dev. `no_segment_axis`
  would be false for them.

### Files being changed

- `backend/segments/store.py`: materializes payloads per issuer and returns
  `{written, removed, insufficient}`. Preserve that dict: `pipeline/run.py` prints from it and
  existing tests assert on it. Put the kind writer in its own function.
- `backend/pipeline/run.py`: stage runs after the brand stages, before the commit. The kind write goes
  directly after it, before the same commit.
- `backend/segments/__main__.py`: loops every stored issuer and commits once.
- `backend/app/models.py`: add the model beside `SegmentPayload`, mirroring the CHECK there because
  the test schema is built by `create_all`.

### Lessons that apply

- A validator that compares declarations only to each other passes a consistent mistake. AC 4 checks
  against `SEGMENT_AXES`, which the pipeline executes.
- Assert row counts before asserting anything about the rows (13.4a).
- A migration test must not require its own revision to be the head forever (13.5b, 2026-12-03).
- The mutation harness must rebind names `pipeline/run.py` imports by name (13.5b).

### Out of scope / deferred

- Classifying AAPL, MSFT, NVDA and KO → backlog (v1.0 scope is frozen).
- Mapping segment figures for ZTS, QSR or any other filer → backlog.
- Enforcing within-filer comparison on the page → 13.7b. Golden entries → 13.6b.
- Re-surveying older SHOP, CP and OTEX filings for segment axes → backlog.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 13.5c]
- [Source: _bmad-output/implementation-artifacts/13-5b-segment-figures-materialized-into-their-own-store.md]
- [Source: engineering-findings.yaml#segment_and_brand_intangible_tagging_across_filers]
- [Source: engineering-findings.yaml#acquisition_epic_scoped_to_us_gaap_filers]
- [Source: .claude/context/project-context.md, Learnings 2026-10-07]

## Dev Agent Record

### Agent Model Used

claude-opus-5-5

### Completion Notes List

- Dev store: 14 issuers, 14 rows, every value as AC 2-3 and D-p state; a second run left 14.
- AC 7: CPB's 48 payloads under `concepts_v21` hash identically to the 48 under `concepts_v20`
  (key, value, unit, status, accession, member as filed, period end).
- The pipeline's summary gains `segment_kind`; `segments` keeps its three-count shape.
- 17 in-memory mutations killed, plus two made by hand to the migration (CHECK weakened, key column
  dropped), each caught by a named assertion and restored. Suite counts are in the PR body.

### Change Log

- 2026-12-03: story file created. D-n, D-o and D-p proposed, then confirmed the same day.

- 2026-12-03: implemented, verified on the dev store, status → review.

### File List

- `backend/segments/kinds.py`, `backend/segments/specs/segment_kinds_v1.yaml` (new)
- `db/migrations/versions/d7a2f5b8c316_add_issuer_segment_kinds.py` (new)
- `backend/app/models.py`, `backend/pipeline/run.py`, `backend/segments/__main__.py`
- `backend/tests/test_segment_kinds.py` (new), `backend/tests/test_sprint_status.py`
- `scripts/verify_segment_kind_guards.py` (new)
- `CLAUDE.md` (v1.0 release plan)
- `_bmad-output/implementation-artifacts/`: this file, `13-5b-…md` (status), `sprint-status.yaml`,
  `engineering-findings.yaml`

## Codex review (2026-12-03)

- **F1, should-fix — payload-bearing pipeline coverage (fixed).** Making the kind
  write conditional on zero payloads still passed
  `make test-one T='tests/test_segment_kinds.py tests/test_segment_payloads.py'`
  (exit 0, 35 passed). The original writer is correct; the integration assertion
  covered only SHOP, which has no payloads. Added a real CPB fixture run checking
  18 committed payloads and one literal `ok` / `product_category` kind row. The
  new mandatory mutation `pipeline_skips_payload_bearing_issuers` must fail
  `test_run_issuer_commits_a_kind_beside_its_filed_payloads` by assertion. No
  production behavior or version changed. Status stays `review`.
- **F2, should-fix — transaction failure coverage (fixed).** Adding a commit between
  the payload and kind writes still passed the original combined kind/payload
  tests (exit 0, 35 passed). Success-only checks did not prove AC 5's atomicity.
  Added an injected kind-write failure after observing 18 pending CPB payloads,
  then a rollback and independent-session checks that no payload, kind or issuer
  was committed. The new mandatory mutation
  `pipeline_commits_payloads_before_the_kind` must fail
  `test_a_kind_write_failure_rolls_back_its_filed_payloads` by assertion. The
  existing single-transaction production code is correct and remains unchanged.
- **F3, should-fix — absence-branch status coverage (fixed).** Removing
  `status = 'insufficient_data' AND` from the migration CHECK still passed
  `make test-one T=tests/test_segment_kinds.py` (exit 0, 20 passed). The existing
  unknown-status case carried a kind, so it only guarded the other branch. Added
  the literal `unknown` / NULL kind / `not_reviewed` tuple for both model and
  Alembic schemas. Re-running the same mutation fails
  `test_the_table_refuses_a_kind_with_a_reason_or_neither[alembic]` with
  `DID NOT RAISE` (make exit 2); restored. The original CHECK is correct; only
  the test coverage changed.
- **Additional loader controls:** duplicate keys at the root and nested levels,
  single/double quoting, escaped keys, aliases, and ambiguous merge mappings.
  The loader rejects decoded duplicates. Merge tags are unsupported and fail
  closed; no shape tested silently overwrote an answer. A bad spec fails at
  module import before the nightly command fetches or writes anything, which is
  the correct outcome for a broken shared configuration.
- **Other criteria verified:** the runtime `SEGMENT_AXES` comes from executed
  segment-member declarations, so every payload-producing filer is checked.
  The upsert refreshes each non-key field and retains historical kind versions.
  The migration/model pair has the same key, status constraint and column types;
  one head, parent `c4e8b1d93f27`. Render and nightly migration gates precede new
  code. No figure/scoring/mapping implementation changed.
- **Evidence limits preserved:** SHOP, CP and OTEX notes match the one-latest-10-K
  survey recorded in `acquisition_epic_scoped_to_us_gaap_filers`; no older-filing
  claim was added. D-n, D-o and D-p remain unchanged. The dev materialization and
  second-run write experiment were not repeated: this review permits no
  dev/production writes. Read-only SELECTs independently confirmed 14 issuers,
  14 current kind rows for 14 distinct issuers, and 48 CPB payloads under each of
  `concepts_v20` and `concepts_v21`. Both payload sets hash to
  `4825fe4cdfb7071dc241befb63189f67` over issuer/axis/member/concept/year, value,
  unit, status, reason, accession, member as filed and period end (excluding
  version, row/source IDs and computation time). The stored figures and their
  filing provenance agree; a new before/after materializer run remains unverified.
  No live provider requests were made.
- **Final checks:** after the last edit, run `make test`, `make lint`, and all
  three required segment audits. The kind audit now has 19 mandatory mutations;
  payload and mapping audits retain their 15 and 12. All three findings are
  should-fix coverage gaps; no blocking production defect was confirmed. The
  story remains `review` here and in sprint status.

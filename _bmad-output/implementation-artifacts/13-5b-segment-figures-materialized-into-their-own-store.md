---
baseline_commit: 742b769
---

# Story 13.5b: Segment figures materialized into their own store

Status: review

## Story

As Lawrence (developer),
I want segment payloads computed and stored with their own key,
so that per-segment figures cannot collide in a table whose key carries no segment.

## Scope boundary (read first)

**One outcome: a `segment_payloads` table, derived on the write path from the segment rows 13.5a
lands in `canonical_member_facts`, with its own key and member-level provenance, idempotent under
the daily cron.** One migration, one materializer stage wired into the pipeline after the brand
stages, one CLI. No mapping or formula spec change, no API or UI.

**Decisions (Lawrence, 2026-10-10, all as recommended):**
- D-k: **no formula spec** — a payload is a filed value carried through, nothing is computed, so the
  key is exactly the AC's: issuer, axis, member, canonical concept, fiscal year, mapping version.
  The inputs are derived from what the pipeline executes (every concept a segment rule produces,
  every member in `SEGMENT_MEMBERS`), never declared a second time.
- D-l: **a qualified row vetoes its segment-year** — a stored context carrying any axis besides the
  segment axis (e.g. a geography breakdown within a segment) is a different measurement; the
  segment-year is stored `insufficient_data` with the qualifier named, never a pick. Same rule as
  13.4c's F1 (an unknown qualifier vetoes the whole brand-year).
- D-m: **a year nobody filed writes no row** — absence is not defaulted (AD-16); a filer-level
  `insufficient_data` (no segment axis, one generic member) is 13.5c's AC, not this one.

**Evidence already gathered (dev store, 2026-10-10 — no fetch):** under `concepts_v20` CPB has 48
non-superseded segment rows — 3 concepts × 2 segments × FY2018-2025, 48 distinct
(concept, member, year), every context single-axis, every unit USD. Expected materialization: 48
`ok` rows, 0 insufficient.

**Out of scope / deferred:** segment-kind as data, and filer-level insufficiency → 13.5c; QSR's
segment-axis members are BRANDS (`segment_brand_members`), never segment payloads; golden entries →
13.6a/b; display → 13.7b.

## Acceptance Criteria

1. **Own table, own key.** `segment_payloads` has a unique key on (issuer_cik, axis, member_key,
   canonical_concept, fiscal_year, mapping_version), a status CHECK (ok ⇒ value; insufficient_data
   ⇒ no value and a reason), and member-level provenance: `source_member_fact_id` (FK to
   `canonical_member_facts`), `member_as_filed`, accession, period end, unit.
2. **Derived from executed declarations only.** The materializer reads non-superseded rows of the
   running `MAPPING_VERSION`, for concepts produced by a segment rule and members in
   `SEGMENT_MEMBERS`, on that filer's segment axis. Brand rows (including QSR's segment-axis brands)
   never become payloads.
3. **One value per segment-year, never a pick.** A segment-year with one unqualified row stores it
   `ok`, value carried exactly; any qualified row vetoes the segment-year (D-l).
4. **Idempotent.** A second run writes the same rows and changes nothing; a segment-year that stops
   resolving under the same mapping version is removed; rows under another mapping version are never
   touched.
5. **Wired.** The pipeline runs the stage per issuer before commit (summary key `segments`); a CLI
   (`make segments`) materializes every issuer.
6. **Dev store.** `make migrate` then `make segments` writes exactly 48 `ok` rows for CPB matching
   their source rows value-for-value; a second run reports 0 removed and identical rows.

## Tasks / Subtasks

- [x] **1. Migration + model.** `segment_payloads` per AC 1; migration test replays the chain and
      compares constraints to the model.
- [x] **2. Materializer** `backend/segments/store.py` (`materialize_segment_payloads`) per AC 2-4:
      upsert on the key refreshing every non-key column and `computed_at`; stale delete scoped to
      issuer + mapping version.
- [x] **3. Wiring.** `pipeline/run.py` stage; `backend/segments/__main__.py`; `make segments`.
- [x] **4. Tests** (counts first): AC 1-5, incl. a QSR segment-axis brand row ignored, a qualified
      row vetoing, other-version rows untouched, a second pass unchanged, the pipeline test.
- [x] **5. Mutation audit** `scripts/verify_segment_payload_guards.py` (commit tests first).
- [x] **6. Dev store + DoD.** AC 6 exact, by a query comparing payloads to source rows. Findings
      checked first; live fetch N/A (13.5a spot-checked these exact rows, values carried unchanged);
      golden N/A (→ 13.6a/b); browser N/A (nothing renders); record
      `story_13_5b_segment_payloads_materialized` (+ `CURATED_SECTIONS`).
- [x] **7. Close.** `make test`, `make lint`, all audits; status `review`; commit, push, PR, Codex
      prompt.

## Dev Notes

### Review Findings

- [x] [Review][Patch] Cover stale cleanup with no remaining sources and isolate other
  issuers in both delete branches. Skipping empty writes or removing the issuer filter
  still passed all 11 original payload tests.
- [x] [Review][Patch] Exercise constraints on the migration-created table. Removing
  `member_key` from the migration's named unique constraint still passed its round-trip
  test; checking a constraint's name did not verify its deployed behavior.

Rejected: refreshing `computed_at` is deliberate materialization metadata, explicitly
required by task 2, rather than a change to the filed figure or provenance.

- Pattern: `brands/store.py` `materialize_brand_carrying_values` — upsert on a named constraint,
  `computed_at=func.now()`, stale delete scoped to the version pair; `brands/__main__.py` for the
  CLI (tests monkeypatch `get_sessionmaker`).
- Segment axis per filer: `SEGMENT_AXES` / `SEGMENT_MEMBERS` (13.5a review F1). A row is a segment
  row iff `(issuer, axis_as_filed) in SEGMENT_AXES` and its `member_key` is a declared segment.
- Migration parent: `e7b2c4a91f05` (Ops 13) since 2026-12-03; `a9d3e7f25c18` when written.
- Lessons: assert counts first; commit tests before mutating; the harness must rebind names that
  `pipeline/run.py` imports by name; a test whose seeded rows sit on the key the run writes passes
  for the wrong reason (13.4c).

## Dev Agent Record

### Agent Model Used

claude-opus-5-5

### Completion Notes List

- AC 1-5: `segment_payloads` (migration `c4e8b1d93f27`, model `SegmentPayload`);
  `segments/store.py` `materialize_segment_payloads` with inputs from `segment_inputs()`
  (SEGMENT_AXES / SEGMENT_MEMBERS / rules on the axis); pipeline stage (summary key `segments`);
  `make segments`. 12 tests (11 payload + 1 migration round-trip), counts asserted first.
- The pipeline test runs the real CPB FY2025 instance fixture: 18 payloads (3 concepts × 2
  segments × FY2023-25), each matched to a fact in the instance, independent of canonicalization.
- Mutation audit `scripts/verify_segment_payload_guards.py`: 11/11 killed (installs the mutant
  in sys.modules so `pipeline/run.py`'s by-name import binds it).
- AC 6 (dev store): 48 `ok` payloads, 48/48 match their source rows on every provenance field,
  0 source rows unmaterialized; second run wrote 48, removed 0.
- DoD: findings checked (13.5a's entry); live fetch N/A (values carried unchanged from rows 13.5a
  spot-checked live); golden N/A (→ 13.6a/b); browser N/A (nothing renders); recorded
  `story_13_5b_segment_payloads_materialized`. Also recorded 13.5a's Codex-round learning
  (`a_rule_axis_is_not_an_identity_axis`). Triage: nothing blocking, nothing deferred.

### Change Log

- 2026-10-10 — Story file created; D-k..D-m decided as recommended; implemented, verified on the
  dev store, status → review.
- 2026-12-03 — `main` (d758ea0, 24 commits) merged in; conflicts were additive, except
  sprint-status, where 13.5b stays `review`. Migration re-parented onto `e7b2c4a91f05`:
  single head, and dev's existing stamp is now correct. The spec had moved to
  `concepts_v21`, so AC 6 was re-checked under it on the dev store in a rolled-back
  transaction: two runs, 48 written, 0 removed, 48/48 match their source rows, 0 rows
  persisted. Mutation audit 11/11. No application code changed beyond the merge.

### File List

- `db/migrations/versions/c4e8b1d93f27_add_segment_payloads.py` (new)
- `backend/app/models.py`
- `backend/segments/__init__.py`, `store.py`, `__main__.py` (new)
- `backend/pipeline/run.py`
- `Makefile`
- `backend/tests/test_segment_payloads.py`, `test_segment_payload_migration.py` (new)
- `backend/tests/test_sprint_status.py`
- `scripts/verify_segment_payload_guards.py` (new)
- `backend/tests/test_segment_payload_deploy.py` (Codex review)
- `_bmad-output/implementation-artifacts/engineering-findings.yaml`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/implementation-artifacts/13-5a-cpb-s-segment-concepts-mapped.md` (status → done)
- `_bmad-output/implementation-artifacts/13-5b-segment-figures-materialized-into-their-own-store.md`

## Codex review (2026-12-03)

**Verdict: approve after fixing two verification gaps; no production-code defect
confirmed.** No materializer, migration, API, page, or pipeline behavior changed in
this review. Status remains `review` here and in `sprint-status.yaml`.

### Findings and reproduction

1. **Should-fix — stale-delete coverage.** Before the fix, either an early return when
   `written` was empty or removal of the issuer delete filter still returned exit 0,
   `11 passed`, from `make test-one T=tests/test_segment_payloads.py`. Added a two-case
   regression covering empty/nonempty writes with other-issuer and other-version
   sentinels, and made both mutations mandatory in the payload audit.
2. **Should-fix — deployed constraint coverage.** Before the fix, removing `member_key`
   from the migration's unique constraint still returned exit 0, `1 passed`, from
   `make test-one T=tests/test_segment_payload_migration.py`. The production migration
   was correct; the test's "equals the model" claim exceeded its assertions. It now
   checks the literal key columns, FK endpoints and index, and constraint behavior is
   tested on both ORM-created and Alembic-created tables. Afterward the same mutation
   fails `test_alembic_roundtrip_matches_the_model_and_keeps_filed_facts` (make exit 2).
   Weakening the migration's CHECK to allow an absence without a reason fails
   `test_the_table_refuses_a_value_without_status_or_an_absence_without_reason[alembic]`
   with `DID NOT RAISE` (make exit 2). Both mutations were restored.

### Deployment, migration and data checks

- Both scheduled pipeline and Render start migrate before using the new code. Added
  a workflow-order control; it also rejects ignoring a failed migration. A missing-table
  probe using local SHOP fixtures confirms that even a filer without segments fails
  the stale DELETE before commit. Rolling back discards that issuer's new work while
  preserving previously committed issuers. The normal workflow never ingests if its
  migration step fails. No early commit or swallowed database exception was added.
- The migration graph has exactly one head, `c4e8b1d93f27`, immediately after
  `e7b2c4a91f05`. Replayed the entire graph in an empty schema on the guarded test
  database. A before/after schema comparison at the production parent proves existing
  tables' columns, indexes, PKs, unique/check constraints and FKs do not change; only
  the segment table and its declared indexes are added.
- Canonicalization retires or supersedes member facts without deleting them. A new
  regression exercises its real supersession helper while a payload references the
  old source, then verifies the payload keeps its ID and refreshes the source ID,
  value, accession, member-as-filed, date, unit and timestamp. Two more audit mutations
  protect value and timestamp refreshes. `computed_at` remains refreshed metadata as
  explicitly required by task 2; idempotency preserves figures and provenance.
- `origin/main` was fetched at `d758ea0` and is an ancestor of the reviewed head.
  Direct comparison found only the intended additions to models, pipeline and make
  targets; conflict resolutions preserve main's findings and curated keys. No API,
  page, scoring or existing model field was removed or reverted.
- Read filters require issuer, declared segment axis/concept/member, running mapping
  version and a non-superseded row. QSR segment-axis brands remain excluded. Extra
  axes still veto the whole segment-year; an entirely absent year writes no row.
  Stale deletion remains scoped even when nothing is written. Literal expectations
  and positive row counts guard against empty-result passes. The real CPB instance
  pipeline test still pins 18 payloads and matches each to its filed value.

### Verification limits and deliberate non-changes

- All database writes, including the missing-table and migration probes, used the
  guarded test database. No dev/production writes or live EDGAR, Tiingo, or Bank of
  Canada requests were made. AC 6's 48-row dev-store write/idempotency probe was **not
  re-run**: even a rolled-back write would violate this review's hard limit. The
  earlier dev-store evidence is retained as prior evidence, not a new verification.
- D-k, D-l and D-m, QSR classification, schema parenting, and production logic remain
  unchanged. No out-of-scope defect was confirmed, so no deferred finding was added.
- Final required checks after the last edit: `make test`, `make lint`,
  `make py F=scripts/verify_segment_payload_guards.py`, and
  `make py F=scripts/verify_segment_mapping_guards.py`. The payload audit now includes
  15 mandatory mutations; the mapping audit includes 12. The three existing brand
  audits were also re-run against the merged code.

### After the review (2026-12-03)

- The new full-chain test required `c4e8b1d93f27` to be the head, so the next story's
  migration would have broken it. It now requires a single head, whichever it is, and
  replays up to this story's migration. Probed with a temporary migration file, since
  deleted: a child of `c4e8b1d93f27` passes; a second child of `e7b2c4a91f05` fails on the
  head count.

---
baseline_commit: dfda009
---

# Story 13.5c: Each filer's segment-kind, recorded as data

Status: ready-for-dev

GitHub issue: #184 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #184`.

## Story

As Lawrence (investor),
I want to know what a filer's "segment" actually means before any two are shown together,
so that a product category is never silently compared against a brand.

## Scope boundary (read first)

**One outcome: a stored row per issuer saying what its segments are, or why that cannot be said.**
One small versioned spec, one migration, one materializer wired beside the 13.5b stage. No mapping
change, no API, no page, no new segment figures.

**PROPOSED decisions. Not yet confirmed by Lawrence; do not start task 1 until they are.**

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

- [ ] **0. Decisions D-n, D-o and D-p confirmed** and recorded above with the date.
- [ ] **1. Spec and loader** (AC 2, 3, 4, 6): `backend/segments/specs/segment_kinds_v1.yaml`,
      `backend/segments/kinds.py`.
- [ ] **2. Migration and model** (AC 1): parent `c4e8b1d93f27`, one head.
- [ ] **3. Materializer and wiring** (AC 3, 5): upsert on the named constraint, refreshing every
      non-key column; `pipeline/run.py`; `segments/__main__.py`.
- [ ] **4. Tests** (AC 1-7), counts asserted first. Expected kinds are literals in the test, never
      read from the spec. Each CHECK is exercised on the Alembic-created table, not only the ORM one.
- [ ] **5. Mutation audit:** extend `scripts/verify_segment_payload_guards.py`. Each mutation must be
      caught by a named failing assertion, not by a crash.
- [ ] **6. Live-data DoD**
  - [ ] (1) `engineering-findings.yaml` checked for an existing answer (done while drafting, below).
  - [ ] (2) Per-year company-facts check: N/A. Company-facts carries no dimensions, and no concept or
        figure is mapped here. No EDGAR fetch; no ticker or CIK is requested.
  - [ ] (3) Mapping spec `note`s read for CPB and QSR before any kind is called wrong.
  - [ ] (4) Golden fixture: N/A, no golden entry here (13.6b).
  - [ ] (5) Browser: N/A, nothing renders (13.7b).
  - [ ] (6) `make migrate` then `make segments` on dev, twice: one row per issuer, the AC 2-3 values,
        48 CPB payloads unchanged. Record `story_13_5c_segment_kinds_recorded` in
        `engineering-findings.yaml` and `CURATED_SECTIONS`.
  - [ ] (7) Anything found is triaged blocking or deferred.
- [ ] **7. Close.** `make test` and `make lint` after the last edit, all segment audits, status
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

### Debug Log References

### Completion Notes List

### Change Log

- 2026-12-03: story file created. D-n, D-o and D-p proposed, not yet confirmed.

### File List

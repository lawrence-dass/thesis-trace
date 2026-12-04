---
baseline_commit: e994bfc
---

# Story 13.7a: Provenance carries the member

Status: review

GitHub issue: #187 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #187`.

## Story

As Lawrence (developer),
I want the API's `Provenance` schema to represent a member,
so that a per-brand figure can resolve to the fact it came from.

## Scope boundary (read first)

**One outcome: every stored per-brand and per-segment value can be cited down to its filed
fact, and a value that cannot be cited cannot be emitted as one.** That means a schema
extension, two citation builders, one output model that enforces the rule, and tests.
**No endpoint and no page**: 13.7b wires these into the acquisition-performance section. No
migration, mapping or spec change.

**Decisions (D-z1 and D-z2: both A, confirmed by Lawrence 2026-12-03):**

- **D-z1, shape:** `Provenance` gains one optional nested key, `member: MemberCitation | None = None`,
  with `xbrl_concept`, `axis`, `member` and `dimensions`. Every existing response gains exactly
  one `"member": null` key and nothing else. The four fields always travel together.
- **D-z2, scope:** segment figures (`segment_payloads`) are included beside `brand_figures`, so
  13.7b needs no provenance work of its own.

**What "the member" means (the trap 13.6b recorded).** It is the member on the figure's OWN
axis, read from the fact's verbatim `dimensions`, which is not always `member_as_filed`. QSR's
Tim Hortons row has `source_axis` = `us-gaap:StatementBusinessSegmentsAxis`, while its source
fact's `member_as_filed` is `us-gaap:TradeNamesMember` (the class axis). The brand is
`dimensions[source_axis]` = `qsr:TimHortonsMember`. Citing `member_as_filed` would name "trade
names" for every QSR brand.

## Acceptance Criteria

1. **Additive schema.** `MemberCitation {xbrl_concept: str, axis: str, member: str,
   dimensions: dict[str, str]}`, and `Provenance.member: MemberCitation | None = None`. Every
   existing producer of `Provenance` is unchanged. An existing endpoint's response differs
   only by `"member": null` on each provenance, proved on one real company response.
2. **A brand figure resolves to `(accession_number, xbrl_concept, member, period)`** (AD-19,
   NFR-4). The chain is `brand_figures.source_member_fact_id` → `canonical_member_facts` →
   `selected_from_raw_fact_id` → `raw_facts`. `xbrl_concept` is `taxonomy:concept` from the raw
   fact. `axis` is the row's `source_axis`. `member` is `dimensions[axis]`. `dimensions` is
   the member fact's verbatim `dimensions`. The period is the member fact's `period_end`.
3. **A segment figure resolves the same way**, through `segment_payloads.source_member_fact_id`,
   with `axis` = the row's `axis`. The row's own copies (`accession_number`, `member_as_filed`)
   must agree with the chain.
4. **No citation, no figure.** A builder returns `None` when any link is missing or disagrees:
   - no source id, missing member fact, or missing raw fact;
   - accession, issuer, period or value disagreeing between the row and its fact;
   - the axis absent from `dimensions`;
   - for a segment row, its own accession or member disagreeing with the chain.

   One output model, `MemberFigureOut {value, unit, reason, provenance}`, has a validator that
   rejects a value without a provenance whose `member` is set, the same pattern as
   `_ScoreDisplay`. A constructor turns a row into a cited value, or into `value=None` with
   reason `provenance_unresolvable`. An `insufficient_data` row keeps its own reason and
   carries no provenance.
5. **Golden-verified on real filings.** For every dimensioned golden figure with a value
   (CPB, QSR, ZTS, both stores), the built citation equals the entry's hand-read literals:
   accession, `filed_concept`, period end, `axis`, and the member that the entry's context
   gives on that axis. For QSR that member is `qsr:TimHortonsMember`, never `TradeNamesMember`.
6. **Corruption fails.** Each of the following makes a test fail: citing `member_as_filed`
   instead of `dimensions[axis]`; dropping the taxonomy prefix; skipping each `None` check in
   AC 4; and the validator accepting a value with no member citation. Each is recorded in an
   audit script.

## Tasks / Subtasks

- [x] **1. Schema** (AC 1, 4): `MemberCitation`, `Provenance.member`, `MemberFigureOut` and its
      validator, in `backend/api/schemas.py`.
- [x] **2. Builders** (AC 2, 3, 4): `brand_figure_citation(session, row)` and
      `segment_payload_citation(session, row)`, plus `member_figure_out(session, row)`, in a new
      `backend/api/member_provenance.py`. Each builder is one query per row (fine at this
      size; batching is 13.7b's concern if it ever matters).
- [x] **3. Unit tests** (AC 2, 3, 4): seeded rows with literal expectations, including QSR's
      two-axis shape, one test per `None` path (row count asserted first), and validator tests.
- [x] **4. Golden check** (AC 5): in `test_golden_dimensioned.py`, after `assert_stored`, the
      built citation equals the entry's literals for every figure with a value. A missing
      figure (`reason`) must build to no citation.
- [x] **5. Additive proof** (AC 1): one existing endpoint test (company overview) asserts that
      each provenance dict's keys are the old keys plus `member`, with `member` null.
- [x] **6. Mutation audit** (AC 6): new `scripts/verify_member_provenance_guards.py`, with the
      same contract as the existing guard scripts.
- [x] **7. Live-data DoD** (the figure is not yet rendered, so the rules apply partly):
  - [x] 7.1 `engineering-findings.yaml`: re-read `golden_harness_cannot_reach_dimensioned_member_facts`
        (QSR's member lives in `dimensions`) before coding. No new EDGAR fetch: values and
        filings are already verified by 13.6b's golden entries.
  - [x] 7.2 Dev sweep, with a script that fails if it reads 0 rows: every `ok` row at
        `concepts_v21` under the current formula versions resolves (expected 86 carrying, 5
        impairment, 4 disclosure, 48 segment = 143; re-derive, don't assume). Every resolved
        `member` is on its row's axis. Count how many QSR rows have a member different from
        `member_as_filed` (expected: all of them).
  - [x] 7.3 Render: **not applicable**, since no page reads these until 13.7b. Record that.
  - [x] 7.4 Record the sweep in `engineering-findings.yaml`, and triage anything found.
- [x] **8. Records:** sprint-status 13.6c `done # merged #199, 2026-12-03`, 13.7a `review` and the
      glance counts; CLAUDE.md story rule 6 records that the guide was kept after three reviews
      (Lawrence, 2026-12-03); "Review focus".
- [x] **9. Pre-review checks** after the last edit: `make test`, `make lint`, the frontend suite
      (the API shape gains a key), and the new audit. Results go in the PR body.

## Dev Notes

- **Dev data, read 2026-12-03 (`concepts_v21`):** every `ok` brand row chains through to a raw
  fact (86/86, 5/5, 4/4), and the 83 `insufficient_data` impairment rows have no source. There
  are 48 segment rows, all `ok`. Raw facts store `taxonomy` (`us-gaap`) and `concept`
  (`IndefiniteLivedIntangibleAssetsExcludingGoodwill`) separately.
- **Current formula versions:** `brands.store.FORMULA_VERSION` (carrying),
  `DISCLOSURE_FORMULA_VERSION`, and `brands.impairment.FORMULA_VERSION` (now v2; v1 rows
  coexist, D-y). Queries that pick rows must filter on the version, as Codex's 13.6c F2 showed.
- **Files:** UPDATE `backend/api/schemas.py`, `backend/tests/test_golden_dimensioned.py`, one
  existing API test, `sprint-status.yaml`, `engineering-findings.yaml`, `CLAUDE.md`. NEW
  `backend/api/member_provenance.py`, `backend/tests/test_member_provenance.py` and
  `scripts/verify_member_provenance_guards.py`.
- **Preserve:** `Provenance`'s existing fields and their producers (`repository.py:139,147,248`,
  `diff/engine.py:189`) are untouched. `ChangeProvenance` is out of scope.
- **Why a validator, not a convention:** "a value with no resolvable provenance is not shown as
  fact" otherwise lives only in 13.7b's code (the conformance rule). With the validator, the
  model cannot be constructed in that state.

### Out of scope / deferred

- The endpoint and page section: 13.7b. Frontend types for `member`: 13.7b, the first reader.
- `ChangeProvenance` and scalar (non-member) figures getting `xbrl_concept`: not needed by this
  epic. Not proposed (frozen list).
- A raw-fact backlink inside the golden fixtures (13.6a F5): still deferred.

## Implementation notes (2026-12-03)

- Dev, before coding: on all 143 `ok` rows every link agreed (issuer, period, value; raw
  accession, period, value and dimensions; a segment row's own copies). So the builder checks
  all of them, and withholds nothing today.
- Dev sweep (task 7.2): 143 rows, so carrying 86, impairment 5, disclosure 4 and segment 48, all
  resolve. The cited member differs from `member_as_filed` for exactly QSR's 30 carrying values.
- `MemberCitation` has its own validator (member must be `dimensions[axis]`), so the QSR trap is
  blocked by the model as well as by the builder.
- Audit: three equivalent mutants are recorded in the script header, not tested. Each one
  never yields a wrong citation (it returns `None` or raises `KeyError`).

## Review focus

- `api/member_provenance.py::_chain`: is any agreement check too strict for a correct future
  row? A false `None` withholds a real figure. Today 143 of 143 pass on dev.
- `MemberFigureOut.value` is a float, following `_f` and the other API figures (AD-15 stops at
  the presentation boundary). 13.7b formats it.
- The `None` guards on missing source and raw ids are equivalent mutants today, because of
  SQLAlchemy's `get(None)` behaviour (script header). Check that keeping them is the right call.
- Not verified: anything rendered. No endpoint uses this until 13.7b.

## Codex review (2026-12-03)

Reviewed fb25da5 against e994bfc, following `docs/CODE_REVIEW.md`. Three blocking
agreement gaps and three should-fix verification gaps were reproduced and fixed in
separate commits. No database rows were changed by this review. Story and sprint
status remain `review`; this review does not merge or deploy.

### Review findings

- [x] **F1, blocking — currency and fiscal-year disagreements were emitted.**
  Persisted a CAD row backed by USD facts, separately changed the canonical/raw
  unit, and changed only the row's year. `member_figure_out` still emitted the
  value and citation in each case. The guarded temporary probe suite exited 2
  with `6224000000.0 != None`. Fixed in **c86a43f**: compare units across all three
  records and the row/fact fiscal year; golden citations also check the unit.
  No comparison to the filing's fiscal year or calendar-year arithmetic is added.
  Its new citation-unit assertion also made the old `stored_comparison_off`
  mutation redundant: rerunning that audit case exited 2 because only a message
  mismatch failed, while its intended negative controls passed. The case now
  bypasses both independent store/citation comparisons, so it proves actual
  acceptance is rejected; no production check is weakened.
- [x] **F2, blocking — another identity or measurement could be cited.** A Burger
  King row could cite Tim Hortons; segment keys/measures could cite unrelated
  facts. The segment test even accepted `segment_revenue` backed by a brand
  carrying-value fact. Those persisted probes also emitted 6224000000 instead of
  withholding it (same command, exit 2). Fixed in **2116210**: check segment key,
  concept and mapped axis; connect brands through the existing identity resolver
  and the stamped formula's figure/input declarations. Verify the normalized
  context against the verbatim source first. The fixture's "shaped as stored"
  claim was wrong: QSR's canonical key is `trade_names`, not `tim_hortons`, and its
  normalized context is not empty. Corrected that fixture and gave segments a
  genuine CPB revenue shape. Qualifiers, renames, historical mappings and
  superseded facts are preserved rather than rejected merely for being old.
- [x] **F3, blocking — an accession owned by another issuer was accepted.** Set
  both the canonical and raw accession to a CPB filing while retaining a QSR row
  and fact issuer. Every foreign key remained valid, and the original builder
  emitted the value. Fixed in **aa75ff5**: include the owning filing in the
  agreement check. One outer-join query loads the entire chain; segment copy
  checks run while those objects are available. The old identity-map comment
  did not guarantee no extra query; the code was wrong, not that performance
  intent. The new sweep verifies one builder SELECT per current value.
- [x] **F4, should-fix — missing-object guards had no failure witness.** Removing
  the old `fact is None` guard, then the old `raw is None` guard, independently
  left all **33** then-current member tests passing (`make test-one
  T=tests/test_member_provenance.py`, exit 0). Null IDs had been tested, not
  non-null lookups returning nothing. Fixed in **d81928e**: fake coherent query
  results exercise missing canonical/raw/filing objects for both stores without
  disabling foreign keys. The assertions require an absence without an exception,
  so a broken guard produces a named test verdict rather than credit for a crash.
  A literal filed zero is also tested and audited as a value, never as missing.
- [x] **F5, should-fix — the additive check accepted a partial omission.** A
  temporary serializer omitted `member` only for total-assets citations. The
  original `make test-one T=tests/test_read_api.py::test_existing_provenance_only_gains_a_null_member`
  still exited 0 (`1 passed`); a second HTTP probe proved both omitted and present
  keys reached the response. Its classification depended on the field under test,
  and this overview contains no `ChangeProvenance`. Fixed in **a46f46d**: every
  provenance-shaped overview object must have the added null field; separately
  pin the unchanged change-provenance schema. The same partial omission is audited.
- [x] **F6, should-fix — the public fallback reason was expected from itself.**
  Changed the production `UNRESOLVABLE` constant to `review_wrong_reason`;
  `make test-one T=tests/test_member_provenance.py` still exited 0 with **43 passed**.
  The tests imported the same constant they were meant to verify. The final
  literal-reason commit compares the output with `"provenance_unresolvable"`
  directly and adds this exact mutation. The production constant was restored;
  no public reason code changes.

The scratch probes were removed after durable regressions replaced them. All
tracked mutation edits were restored before the fixes. No confirmed finding
remains unfixed.

### Evidence, boundaries and final checks

- Independently reran the dev sweep through a connection forced to
  `default_transaction_read_only=on`, confirmed with `SHOW transaction_read_only`.
  All **143** current values resolve: 86 carrying, 5 impairment, 4 disclosure and
  48 segment. Exactly QSR's **30** citations name the brand rather than the class.
  Measured **143 builder SELECTs**. Comparing all **386** stored values with the
  original builder found no newly withheld previously citable figure.
- Positive regressions preserve comparative periods, qualifiers, retained older
  mappings, superseded source facts and filed zeros. The float presentation
  boundary is unchanged (the story's explicit scope). No source amount is computed
  or defaulted on read; formula declarations are only read to verify measurement.
- Historical identity resolution still uses the existing resolver, as the
  architecture requires; the deferred version-aware identity subsystem was not
  built here. No mapping/spec change or blanket current-version restriction was
  added. Future changes to historical identity declarations remain that existing
  deferred concern, not a claim this review verified.
- The early null-ID and axis-presence checks remain explicit. Removing both after
  the join/identity fix left all **42** then-current member tests passing: the
  empty join and identity checks already give the same absence. Missing objects
  themselves are not equivalent to exceptions. The updated audit distinguishes
  those cases and no longer relies on `session.get(None)` or its warning.
- Final commands after the last edit: `make test`, `make lint`, frontend tests,
  types and lint, plus the member-provenance, dimensioned-golden and impairment
  mutation audits. Exact counts are in the review report. The new audit contains
  **30** cases, including partial scalar-field omission and a misspelled fallback reason.
- No SEC, Tiingo or Bank of Canada requests; no dev/production writes, endpoint,
  page, migration, mapping or formula-spec change. Production rows and rendered
  behavior remain unverified. Existing financial-provider fixture authentication
  and the deferred raw-backlink scope were not reopened.

---
baseline_commit: 8d6c366
---

# Story 13.6c: QSR's impairment reason matches what it files

Status: review

GitHub issue: #197 (milestone M1: Data ready, due 2026-12-18). The PR body says `Closes #197`.
Must merge before Story 13.7b, the first thing to show the reason.

## Story

As Lawrence (developer),
I want QSR's stored impairment level and reason to match its filings,
so that the page never states something the filing contradicts.

## Scope boundary (read first)

**One outcome: QSR's impairment rows say what QSR files.** That means one new spec version
(`brand_impairment_v2`), the code pointing at it, the tests that name QSR's level, and QSR's
golden entry. No mapping change, no migration, no API or page change. Nothing reads
`brand_figures` yet.

**What is wrong today.** `brand_impairment_v1` declares QSR (CIK 0001618756) `level: none`,
reason `filer_tags_no_impairment`, because QSR "tags no impairment concept in any of four
filings". QSR actually files `us-gaap:GoodwillAndIntangibleAssetImpairment` company-wide, with no
member and a value of 0, every year from 2013 to 2025. Sources: dev `raw_facts`, plus
`qsr_instance.xml` contexts c-1, c-8 and c-21 (facts f-544, f-546 and f-545) for FY2025, 2024 and 2023.
No stored *value* is wrong, because every QSR impairment row is `insufficient_data`. Only the
level and reason are wrong. Found in 13.6b and logged as decision D-w.

**Decisions (D-x and D-y: both A, confirmed by Lawrence 2026-12-03):**

- **D-x: QSR's level and reason.**
  - **A (recommended):** level `filer_only`, the same as ZTS. In v2, the reason
    `impairment_reported_only_at_filer_level` gets text that names no tag: "The filer reports
    impairment only for the company as a whole, never per brand." Each filer's `note` names its
    own tag (ZTS `ImpairmentOfIntangibleAssetsExcludingGoodwill`, QSR
    `GoodwillAndIntangibleAssetImpairment`), and the `rationale` says QSR's figure includes
    goodwill. ZTS's stored level and reason code stay byte-identical. This needs no code
    mechanism: `filer_only` already means exactly this.
  - B: a new level such as `filer_only_incl_goodwill`, with its own reason. It is more precise,
    but it breaks the one-reason-per-level table in `impairment.py`, adds a branch the API and
    13.7b must handle, and makes no difference to what a reader of the page needs: "no per-brand
    figure, only a company-wide one".
- **D-y: the v1 rows already stored.** The stale-row delete is scoped to the formula version,
  so after the bump `brand_impairment_v1` rows stay in dev and production beside the v2 rows.
  - **A (recommended):** leave them. That is the versioned, append-only pattern every
    `mapping_version` bump already follows. Nothing reads `brand_figures`, and 13.7b will read
    by the current `FORMULA_VERSION`. Recorded in the finding.
  - B: delete v1 impairment rows in a one-off cleanup. This adds a production write to a data
    story, for no reader.

## Acceptance Criteria

1. **A new spec version, v1 untouched.** `brand_impairment_v2.yaml` exists, and
   `brand_impairment_v1.yaml` is byte-identical to `main` (frozen: both dev and the nightly
   production run have stamped it). `impairment.py`'s `FORMULA_VERSION` is `brand_impairment_v2`.
   v1 still loads.
2. **QSR's rows carry a level and reason its filings support** (per D-x), and the reason text
   names no tag QSR does not use. No QSR brand gets a value. Every row stays `insufficient_data`,
   never a zero (decision D-e).
3. **No other filer changes.** Under v2, CPB's and ZTS's level, status, value and reason code
   for every brand-year are identical to v1's. Proved on the dev store by comparing the v1 and
   v2 row sets field by field, apart from `formula_version` and `computed_at`.
4. **QSR's impairment golden entry exists**, for Tim Hortons FY2025 and FY2024, and its
   fixture is proved first. The saved instance holds the company-wide
   `GoodwillAndIntangibleAssetImpairment` for those period ends, with no member, and no
   impairment fact on the segment or class axis. The harness reads QSR's brand from its
   `context` map (segment member plus class member), as its carrying-value entries already do.
5. **Corruption fails.** Writing `level: none` or `reason: filer_tags_no_impairment` into QSR's
   golden entry fails the suite. So does reverting QSR's level in the v2 spec, and so does
   dropping `context` from QSR's impairment entry. Each is added to
   `scripts/verify_dimensioned_golden_guards.py` or `verify_brand_impairment_guards.py`.
6. **Every existing golden value is unchanged** (13.6a, 13.6b and scalar).

## Tasks / Subtasks

- [x] **0. D-x and D-y confirmed** by Lawrence and recorded above with the date.
- [x] **1. Spec v2** (AC 1, 2): copy v1 to `brand_impairment_v2.yaml`, set `formula_version`,
      give QSR `level: filer_only` with a live-verified `note` (tag, years, value 0, no member)
      and a plain `rationale`, and make `impairment_reported_only_at_filer_level`'s text
      tag-neutral. Keep `filer_tags_no_impairment` declared: the loader requires the reasons to
      match `NO_CHARGE_REASON` exactly, and `none` stays a legal level for a future filer.
      Bump `FORMULA_VERSION`. Update the module docstring's "QSR reports none".
- [x] **2. Unit tests** (AC 2, 5): `test_brand_impairments.py`. Rename and repoint
      `test_qsr_rows_say_the_filer_tags_no_impairment` to assert `filer_only` and
      `impairment_reported_only_at_filer_level`. Spec-parsing tests load v2. Add one test that
      v1 still loads and still says QSR `none` (frozen, not edited). Update the test names in
      `scripts/verify_brand_impairment_guards.py`.
- [x] **3. Harness** (AC 4): let a no-value figure carry an optional `context`, as figures with
      a value already can. `assert_no_charge_filed` then finds the brand by the whole context,
      not by `(axis, member_as_filed)`. For QSR that pair (segment axis, `TradeNamesMember`)
      is in no filed context. Without `context`, entries behave exactly as today.
- [x] **4. Golden entry** (AC 4): QSR `impairment`, Tim Hortons FY2025 (c-1 period end
      2025-12-31) and FY2024, `level: filer_only`, `reason: impairment_reported_only_at_filer_level`,
      `filed_concept: us-gaap:GoodwillAndIntangibleAssetImpairment`. Replace the "No impairment
      entry … (D-w)" comment with the hand-read source.
- [x] **5. Corruption checks** (AC 5): the four mutations above, each shown to fail before
      restoring. Fix the existing mutation at `verify_dimensioned_golden_guards.py:102`/`:120`
      if it still names v1-only behaviour.
- [x] **6. Live-data DoD:**
  - [x] 6.1 Check `engineering-findings.yaml` first. `story_13_3_brand_member_live_verification`
        holds the original (wrong) "no impairment concept" claim; 13.6b's D-w holds the
        correction. Re-read both before fetching.
  - [x] 6.2 Verify per-year coverage live: `data.sec.gov` company-facts for **QSR, CIK
        0001618756** only, re-bucketed on `end`, not `fy`. Confirm
        `GoodwillAndIntangibleAssetImpairment` is present and 0 for every FY2013-2025, and look
        for any other impairment concept carrying a nonzero value. Stop at QSR. No other
        ticker is fetched.
  - [x] 6.3 Grep the spec `note`s before treating anything as a defect (the CPB and ZTS notes
        are live-verified decisions).
  - [x] 6.4 The fixture proof in AC 4 is the "fixture can exercise it" check.
  - [x] 6.5 Render: **not applicable.** No API or page reads `brand_figures` (13.7a/13.7b).
        Record that in the finding instead of rendering.
  - [x] 6.6 Run `make brands` on dev, then compare v1 and v2 rows (AC 3) with a script in the
        scratchpad run by `make py F=`. Expected: CPB 50 and ZTS 8 rows identical, QSR 30 rows
        `filer_only`. Re-derive the counts; don't assume them.
  - [x] 6.7 Record in `engineering-findings.yaml`: a new entry (QSR's verified impairment
        level), and mark the 13.3 entry's QSR line as superseded with a pointer to it. Do not
        edit the old text.
  - [x] 6.8 Triage anything found: blocking only if it contradicts these ACs.
- [x] **7. Records:** sprint-status 13.6b `done # merged #198, 2026-12-03` and 13.6c `review`;
      "Review focus" below; the handover files that ride on this PR.
- [x] **8. Pre-review checks** after the last edit: `make test`, `make lint`, both guard
      scripts, and each mutation with the test that caught it in the PR body.

## Dev Notes

- **Files:** NEW `backend/formulas/specs/brand_impairment_v2.yaml`. UPDATE
  `backend/brands/impairment.py` (constant and docstring only), `backend/tests/test_brand_impairments.py`,
  `backend/tests/test_golden_dimensioned.py` (validator lines 84-89 and `assert_no_charge_filed`
  lines 229-257), `backend/tests/golden/phase1_golden.yaml` (QSR entry around line 968),
  `scripts/verify_brand_impairment_guards.py`, `scripts/verify_dimensioned_golden_guards.py`,
  `engineering-findings.yaml`, and `sprint-status.yaml`.
- **The loader's existing checks stay correct under D-x A.** A `filer_only` filer must have no
  dimensioned impairment rule (`DIMENSIONED_RULES`), and QSR has none. `reasons` must equal
  `NO_CHARGE_REASON` plus `UNDECLARED`, so the unused `filer_tags_no_impairment` stays declared.
- **Why the harness needs `context` (task 3).** QSR's brand rows have `source_axis` =
  segment axis and `member_as_filed` = `us-gaap:TradeNamesMember`, the class member (recorded
  in 13.6b). `assert_no_charge_filed` builds `brand = (axis, member_as_filed)` and requires a
  filed fact carrying it. For QSR no fact does, so an entry written today would fail "the
  filing never names" for a harness reason, not a data reason.
- **QSR instance impairment-named facts** (grep, 2026-12-03): `GoodwillAndIntangibleAssetImpairment`
  and `GainLossOnSalesOfAssetsAndAssetImpairmentCharges` on c-1, c-21 and c-8, plus
  `qsr:DeferredTaxLiabilitiesStatutoryImpairment` on c-6 and c-7. Confirm that all are
  undimensioned. `assert_no_charge_filed`'s "no per-brand impairment" check scans every
  concept containing "impair", so a dimensioned one would fail it.
- **Pipeline:** `pipeline/run.py:195` calls `materialize_brand_impairments` nightly with the
  default version, so the bump takes effect on the next run in dev and production. That is
  why D-y exists. No deploy ordering issue arises, because there is no migration.

### Out of scope / deferred

- Showing the reason on a page: 13.7b. Reading QSR's brand from `dimensions` in provenance: 13.7a.
- Trim-script hardening (13.6b F4/F5): `instance_fixture_trim_loses_qname_bindings_and_nil_facts`.
- Whether ZTS's or CPB's notes could be reworded: not touched. Their stored outputs must not move (AC 3).
- Cleaning v1 rows out of dev or production (D-y = A: they stay).

## Implementation notes (2026-12-03)

- Live (task 6.2): QSR company-facts, CIK 0001618756 only. `GoodwillAndIntangibleAssetImpairment`
  is 0 for FY2013-2025. The other impairment-named tags are not brand charges (see the v2 note).
- Saved instance: f-544 is c-1 (FY2025), f-546 is c-8 (FY2024) and f-545 is c-21 (FY2023). All
  three contexts are undimensioned.
- Dev, `concepts_v21`, after `make brands`: v1 and v2 have 88 impairment rows each. CPB's 50
  and ZTS's 8 are identical in every semantic field (excluding the surrogate UUID `id`,
  `formula_version` and `computed_at`). All 30 of QSR's changed only `level` and `reason`.
- The harness identifies a missing figure's brand as `(axis, context[axis])`. With the default
  context that is the old `(axis, member_as_filed)` pair. "Charges brands" now checks every
  axis in the context, so a charge on QSR's class axis also fails `filer_only`.
- The process didn't follow the project's tool rules once: the finding was appended with a
  shell heredoc. The content was checked with a YAML load.

## Review focus

- `assert_no_charge_filed` (the harness): check that CPB's and ZTS's entries are checked exactly
  as before. Their default context makes `brand` and `per_brand` reduce to 13.6b's expressions.
- The v2 reason text for `impairment_reported_only_at_filer_level` now covers two filers with
  different tags. Is "each filer's own tag is named in its level's note" enough for 13.7b,
  which shows the reason?
- Not verified: why 13.3's live pass reported QSR as having no impairment concept. The finding
  gives a probable cause and labels it unverified.
- Production keeps its v1 rows (D-y). `pipeline.yml` checks out `main` (10:23 UTC), so the first
  nightly run after merge writes v2 beside them. No Render deploy is needed, and there is no
  migration.

## Codex review (2026-12-03)

Reviewed c12c812 against base 8d6c366, following `docs/CODE_REVIEW.md`. The spec change
and production materializer are correct. The review found one blocking identity gap
in the golden harness and three should-fix test/coverage gaps. Fixes are separate
commits; the story and sprint tracker remain `review`, and this review does not merge.

### Review findings

- [x] **F1, blocking — missing-row proof could name a different brand (AC 4).**
  Changed Tim Hortons' missing-impairment context to the real Burger King context
  while retaining `member_key: tim_hortons`. Both filing and store checks passed.
  `make test-one T=tests/test_review_136c_probes.py` exited 2 with
  `test_missing_tim_hortons_cannot_cite_burger_king: DID NOT RAISE`.
  Fixed in **6fb7d63**: connect the missing row to the same brand-year's filed
  carrying-value identity and compare its full context. The durable regression
  covers both years and deliberately proves Burger King really exists in the
  filing. Two audit cases substitute the other brand and disable the identity guard.
- [x] **F2, should-fix — retained versions were not exercised.** The same probe
  file also failed on a valid v1/v2 store: `expected one row, found 2`. Independently,
  removing the impairment stale-delete's formula-version predicate left all
  **26** original unit tests passing (`make test-one T=tests/test_brand_impairments.py`,
  exit 0), despite allowing deletion of retained v1 rows after a brand-year vanishes.
  Fixed in **bd03446**: golden brand queries select the writer's current formula;
  regressions cover coexistence and wrong-version stamps, while a real v1/current
  materialization test checks repeat runs and empty-current-set cleanup preserve
  every old field, including its ID and timestamp. Each guard has its own mutation.
- [x] **F3, should-fix — class-axis audit could be credited for another guard.**
  Replaced the `per_brand` predicate with one that checks the figure's axis for
  every concept but other axes only for the named `filed_concept`. The original
  `make test-one T=tests/test_golden_dimensioned.py::test_qsrs_missing_impairment_reads_the_brand_from_its_context`
  still exited 0 (`1 passed`). The simpler existing mutation instead died by a
  message mismatch: the named concept's later company-wide check also rejected
  the moved fact. Fixed in **04af913**: move a differently named impairment fact
  onto the class axis while keeping the named company-wide fact intact, so removal
  of the class scan actually accepts bad evidence and yields `DID NOT RAISE`.
  Added the surviving predicate to the audit and the exact QSR `level: none` YAML
  corruption named by AC 5, alongside the existing `brand` case.
- [x] **F4, should-fix — the declaration test pinned the latest default.** A later
  default with otherwise identical answers made the test fail only because its
  version was not v2. The temporary pure probe
  `make test-one T=tests/test_review_136c_probes.py::test_the_v2_spec_test_survives_a_later_default`
  exited 2 before the correction and 0 afterward. Fixed in **c4c4853**: load the
  historical v2 declaration explicitly. Current-default behavior remains covered
  by materialization and pipeline tests; future versions need not break this one.

The temporary probes were removed after durable controls replaced them. No
confirmed finding remains unfixed. Rejected/outside scope: the shared reason is
tag-neutral and satisfies D-x; its first sentence is clear, while its reference
to a level's `note` is maintainer prose. No current page consumes it. Presentation
belongs to 13.7b, which can use the filer's published `rationale`; v2 was not rewritten
after its rows were stamped. Trim-tool hardening remains the existing deferred
13.6b finding, not new work here.

### Independent evidence and final checks

- The local dev comparison used a connection forced to
  `default_transaction_read_only=on`, confirmed with `SHOW transaction_read_only`.
  CPB: 50 v1 + 50 v2 rows identical; ZTS: 8 + 8 identical; QSR: 30 + 30 differing
  only on level/reason, all missing with no brand value. Compared every semantic
  column, excluding surrogate ID, version and computation timestamp; those
  bookkeeping fields are necessarily different for separately stored versions.
  The earlier "every field" wording above was imprecise; the code was correct.
  Stored annual company-wide QSR facts also cover all 13 years FY2013-2025 at 0 USD.
- Direct comparison with the base proves v1 byte-identical and all 16 previous
  dimensioned figures, three absent blocks and two scalar sections unchanged.
- Final commands after the last edit: `make test`, `make lint`,
  `make py F=scripts/verify_brand_impairment_guards.py`, and
  `make py F=scripts/verify_dimensioned_golden_guards.py`. Exact results are in
  the review report. The audits now contain 13 and 69 mutations respectively.
- No SEC, Tiingo or Bank of Canada requests; no dev or production writes. All
  test mutations ran against the guarded test database or in memory. No frontend
  change, migration, mapping change, Render deploy or production cleanup was made.
- Not reverified live: SEC origin/authenticity and completeness of the saved
  instances, the historical 13.3 verification's probable cause, or production's
  current rows. The read-only dev verification corroborates the recorded data;
  it does not authenticate the original filing documents.

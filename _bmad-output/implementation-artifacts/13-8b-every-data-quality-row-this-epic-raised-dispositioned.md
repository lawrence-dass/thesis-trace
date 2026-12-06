---
baseline_commit: 3321101
---

# Story 13.8b: Every data-quality row this epic raised, dispositioned

Status: review

GitHub: #190 (milestone M2: Page ready, due 2027-01-08). Estimate 0.5-1 day.

## Story

As Lawrence (developer),
I want each `data_quality_issues` row on Epic 13's pages reviewed and closed out,
so that the epic does not end with a page full of unexamined warnings.

## Scope boundary (read first)

**One outcome: every open data-quality row on the eight filers Epic 13 rendered carries a verified
disposition, and the retraction question is decided.** This story adds one disposition script, its
declarative input, two `make` targets and a findings record. It changes no canonicalization,
scoring, API or frontend code.

**Measured before writing (dev store, 2026-12-05):**

- **Epic 13's own mechanisms raised no open row.** The 34 open rows on the 8 subjects
  are all `ambiguous_selection`, and none is a brand or segment concept. 29 date from 2026-07-29 to
  2026-08 (before the epic), and 5 date from 2026-11-24: Ops 4's KO ×3, and Ops 5's SHOP FY2022
  `general_and_administrative` and `selling_and_marketing`. The epic text's "rows this epic raised" is
  therefore read as **the rows on the pages this epic built** (D-ag).
- **The 34 rows, by filer:** OTEX 1, SHOP 19, CP 9, BCE 2, KO 3, and none for CPB, QSR or ZTS. Three
  more rows are already `dismissed` (MSFT `sga`, OTEX FY2008 `capex`, SHOP FY2022 `sga`). They are not
  re-touched, and they use two different ad-hoc `detail` formats.
- **The open rows still on the page fall into four shapes (to be verified per row in task 2, not
  trusted from this list):**

  | Shape | Rows | Example |
  |---|---|---|
  | Stale: the cause was already fixed | OTEX FY2008 `shares_outstanding` | 50,780 v 50,780,000. `excludes_accessions` fix 2026-09-02, and it resolves to 50,780,000 at `concepts_v21` |
  | Same figure, two precisions | CP FY2008-09 ×9 (to 100k v to 1M), most of SHOP FY2022 (to 1k v to 1M), BCE FY2016 `ppe_net`? | SHOP revenue 5,599,864k v 5,600M |
  | Genuine disagreement | KO FY2010 PBT, FY2017 revenue and cogs; BCE FY2016 equity (1.06B); SHOP FY2022 `depreciation` (90.5M v 93M) | KO revenue 35,410M v 36,212M |
  | Resolves only under an OLD mapping version | SHOP FY2022 `revenue` resolves at v3/v7/v8, not at v21. KO FY2017 `revenue` and BCE FY2016 equity have no canonical row at all | see AC 4 |

**Decisions (Lawrence, 2026-12-05, all three recommended options):**

- **D-ag, row scope: the 34 on the 8 filers.** These are CPB, QSR, ZTS, OTEX, SHOP, CP, BCE and KO,
  the 13.8a subjects. The 48 open rows on AAPL, MSFT, NKE and NVDA are out of scope. Ops 4
  inventoried AAPL, NVDA and KO in `ops_4_famous_filer_trial`, and MSFT and NKE are not shipped.
- **D-ah, disposition by evidence, keep the real ones.**
  - `resolved`: the cause is fixed.
  - `dismissed`: the row is not a real disagreement.
  - A genuine disagreement **stays `needs_review` and visible**, with its cause written into it.
    Hiding a true ambiguity would break AD-17's "warnings are never hidden".
- **D-ai, no retraction mechanism in v1, recorded.** Dispositions are a one-time, idempotent
  script, run on production only with Lawrence's explicit yes. Automatic retraction goes to the backlog.

**Guardrail on D-ah (author's reading, flagged to Lawrence when the story was written).** A
precision pair is only harmless if its concept-year actually resolves. When canonicalization flags
`ambiguous_selection` it `continue`s and writes **no** canonical row (`canonicalize.py:366-380`). So
a precision pair whose concept-year does not resolve at the current mapping version is the only
on-page explanation of a missing figure, and per AD-17 it **stays visible** with its cause, rather
than being dismissed. See AC 3.

## Acceptance Criteria

1. **Every one of the 34 rows has exactly one disposition, keyed by content, not by id.** A
   declarative file (`backend/data_quality/dispositions_v1.yaml`) lists each row by
   `(ticker, issue_type, canonical_concept, fiscal_year, values)`. The values are the sorted
   `detail.values`, written as literal strings. Each entry also carries `verdict`
   (`resolved` | `dismissed` | `accepted`), a `cause` and the `evidence` that verified it. The key is
   content-based because production row ids differ from dev ids.
2. **`resolved` only when the fix is proven.** A row is `resolved` only when its cause is a named,
   merged fix and its concept-year resolves at the **current** mapping version to the value that fix
   intends (for example, OTEX FY2008 `shares_outstanding` = 50,780,000 at `concepts_v21`).
3. **`dismissed` only for a non-disagreement whose year still resolves.** A row is `dismissed` only
   if both of these hold:
   - Its two values are one figure at two precisions: they agree once the finer value is rounded to
     the coarser one's precision. This is computed and asserted, not eyeballed. NVDA's 12th row
     showed that "looks like precision" can be a 1.4M recast.
   - Its concept-year resolves at the current mapping version.

   Otherwise it is `accepted`.
4. **`accepted` rows stay visible, with their cause.** An `accepted` row keeps `status = needs_review`
   and gains `detail.resolution`, a plain-language cause that the page already renders through
   `dataQuality.ts` (Ops 8). Where the cause has not been established, the text says "cause not
   established", following Ops 4's inventory rule. Never invent a cause.
5. **The disposition is written in one standard shape.** Every touched row gets
   `detail.disposition = {verdict, story: "13.8b", decided: <date>, by: "dispositions_v1"}` plus
   `detail.resolution` (text), and `updated_at` is bumped. Nothing is deleted, and no other
   `detail` key is changed.
6. **The script is idempotent and refuses surprises.** `scripts/disposition_data_quality.py`:
   - Defaults to a dry run that prints, per filer, every row it would change. Writes need `--apply`.
   - A second `--apply` changes nothing.
   - It exits non-zero, writing nothing, when any of these hold:
     - an open row on the 8 filers has no entry;
     - an entry matches no row;
     - an entry matches more than one row;
     - a row's current status is neither `needs_review` nor what the entry already set.
   - It never touches a row on any other issuer.
7. **Epic 13's contamination question is answered with evidence.** For each of the 5 rows raised
   during the epic's window (KO ×3, SHOP G&A and S&M), the candidate `raw_facts` behind both values
   are shown to be dimensionless (`dimensions IS NULL` or empty). That shows Story 13.1's guard held,
   and the check reads the stored source rather than a field that is always null (2026-12-05
   learning).
8. **The retraction decision is recorded.** `story_13_3_data_quality_issues_are_write_only` gets
   `status: decided`, the D-ai decision and its reason, and a backlog pointer. The decision record
   says what the gap still costs, for example that a future mapping fix will leave a stale row again.
9. **Applied to dev, then production with an explicit yes.** The script runs on dev. Then
   `make prod-dq-dispositions` (read-only dry run) lists production's open rows on the 8 filers. If
   production's set differs from dev's, stop and ask Lawrence. Production is written only by
   `make prod-dq-dispositions YES=1`, after Lawrence says yes in the conversation for that step.
10. **Rendered.** After the dev apply, the Integrity panel is rendered for SHOP (the most rows, mixed
    verdicts), KO (accepted rows) and OTEX (a resolved row). The checks are:
    - resolved and dismissed rows are gone;
    - accepted rows show their `resolution` text;
    - CPB still shows no warnings.

## Tasks / Subtasks

- [x] **1. Inventory script, read-only** (AC 1, 6): `scripts/disposition_data_quality.py` with a
      `--dry-run` default. It loads the open rows for the 8 tickers using the API's join
      (`repository.py:706-717`: filing OR canonical fact → issuer). For each row it prints the
      ticker, concept, FY, values, `created_at` date, and whether the concept-year has a canonical
      row at the current mapping version (and with what value).
- [x] **2. Classify each of the 34 rows** (AC 2, 3, 4), stored in `backend/data_quality/dispositions_v1.yaml`:
  - [x] 2.1 Precision test, computed by the script. Do not set `dismissed` by hand.
  - [x] 2.2 Current-version resolution, from task 1's output.
  - [x] 2.3 Cause per genuine disagreement. KO and BCE: name the two filings (accession and filed
        date) from stored `raw_facts`/`filings`, and only read the filing text if the stored facts
        cannot explain it (see task 8.2). SHOP FY2022 `depreciation`: the same. If the cause is not
        established, write exactly "cause not established".
  - [x] 2.4 Stop at 34 entries. Do NOT investigate why SHOP FY2022 stopped resolving after v8. That
        is task 7's bounded check.
- [x] **3. Apply path** (AC 5, 6): `--apply` writes `status`, `detail.disposition`, `detail.resolution`
      and `updated_at` in one transaction. Add the refusal checks from AC 6.
- [x] **4. Tests** (`backend/tests/test_disposition_data_quality.py`, on the test DB via `make test`).
      Expected values are literals.
  - [x] 4.1 A row with no entry → exits 1, writes nothing.
  - [x] 4.2 An entry with no row → exits 1.
  - [x] 4.3 An entry matching 2 rows → exits 1.
  - [x] 4.4 A dry run writes nothing (compare the row contents, not just a count, per the 2026-12-03
        learning).
  - [x] 4.5 Apply twice → the second run makes no change.
  - [x] 4.6 A row on a 9th issuer is never touched.
  - [x] 4.7 The precision test: 5,599,864,000 v 5,600,000,000 is a pair; 90,520,000 v 93,000,000 is
        not; 4,456.4M v 4,455.0M is not.
  - [x] 4.8 Accepted rows keep `needs_review`.
  - [x] 4.9 A dismissed row is not resurrected by a canonicalization re-run (the dedup ignores
        status, `canonicalize.py:230`). Assert it on a real re-run, not by reading the code.
- [x] **5. `make` targets** (AC 6, 9): `dq-dispositions` (dev, dry run; `APPLY=1` to write) and
      `prod-dq-dispositions` (production via `scripts/prod_db.py`: dry run by default, `YES=1` to
      write, guarded by `REQUIRE_YES`), each with a `##` comment.
- [x] **6. Contamination evidence** (AC 7): a SELECT in the task 1 script's report (or a flag)
      showing the `raw_facts.dimensions` behind both values of the 5 epic-window rows. Record the
      result in findings.
- [x] **7. One bounded adjacent check, recorded and not fixed:** for SHOP FY2022 and KO FY2017,
      which `mapping_version` do the current `score_inputs` reference? The score runs are `computed`
      while `concepts_v21` has no revenue row. Record the answer. If it shows a **wrong figure on the
      page**, stop and ask (a blocking-rule-3 decision). Otherwise defer it to the backlog.
- [x] **8. Live-data DoD** (a rendered warning is a user-visible figure):
  - [x] 8.1 `engineering-findings.yaml`: re-read `ops_4_famous_filer_trial` (KO causes),
        `ad3_decimals_tiebreak_has_never_had_data` (why the precision pairs exist),
        `otex_shares_outstanding_scale_error_fy2007_fy2009` and
        `story_13_3_data_quality_issues_are_write_only` before classifying.
  - [x] 8.2 Live `data.sec.gov` / `www.sec.gov`: **only if** task 2.3 cannot explain a KO, BCE or
        SHOP pair from stored data. Before any fetch, name every ticker and CIK in ONE message to
        Lawrence. No other fetch.
  - [x] 8.3 Before calling a gap a defect, grep the mapping spec's `note` (BCE's FY2016 rows: check
        `ifrs-full_v4.yaml`).
  - [x] 8.4 Golden fixture: **not applicable**. No new concept, and no golden entry changes.
  - [x] 8.5 Render: task 10 subjects (SHOP, KO, OTEX, plus CPB as the no-warnings control), chosen
        because each exercises a different verdict.
  - [x] 8.6 Record `story_13_8b_dispositions` in `engineering-findings.yaml`: the 34 verdicts by
        filer, the contamination result, task 7's answer, and the production result.
  - [x] 8.7 Triage: blocking only if a finding contradicts these ACs or shows a wrong figure.
- [x] **9. Apply** (AC 9). Dev applied (34 written, re-apply 0); production dry run matched dev
      exactly; production written 2026-12-05 on Lawrence's yes (34 written, re-check 0 to change). Dev `make dq-dispositions APPLY=1`, then
      `make prod-dq-dispositions` (dry
      run). Compare with dev, ask Lawrence, and only then `YES=1`. Production must already run code
      whose current mapping version equals dev's, or AC 3's resolution test means something different
      there. Check with `make prod-check` first, and if it differs, stop and ask.
- [x] **10. Render** (AC 10) on `make api` (:8001) / `make web` (:3001), never :8000.
- [x] **11. Records:** the retraction decision (AC 8); a backlog entry "auto-retract data-quality
      rows when their cause is fixed" in sprint-status `action_items` or the backlog, wherever
      13.8a's deferrals went; sprint-status `13-8b: review` when the PR opens; this story's Dev
      Agent Record.
- [x] **12. Pre-review checks** after the last edit: `make test`, `make lint`, then mutate the
      refusal check for "row with no entry", the precision test's rounding, and the
      "accepted keeps needs_review" line. For each, confirm a test fails, then restore. Put the
      results in the PR body (`Closes #190`).

## Dev Notes

- **Where rows come from.** All 34 are `ambiguous_selection` rows written at `canonicalize.py:366-380`:
  `detail = {canonical_concept, fiscal_year, values[]}`, and `accession_number` = the best candidate's.
  After flagging, the concept-year is skipped (`continue`), so **no canonical row is written**.
  Dedup (`:230-246`) keys on existing `ambiguous_selection` rows and ignores status, so a dismissed
  row is not re-raised.
- **What the page shows.** `get_company_overview` returns only `status == needs_review`
  (`repository.py:706-717`). `frontend/app/components/ui/dataQuality.ts` renders `fiscal_year`,
  `canonical_concept`, `values` and `resolution` from `detail`, and an unknown key is ignored. So
  `detail.resolution` reaches the reader with **no frontend change**. Do not add one.
- **`IssueStatus`** (`backend/app/models.py:73`): `needs_review | resolved | dismissed`. There is no
  `accepted` status, and none is added: "accepted" is `needs_review` plus a disposition (D-ah).
  Adding an enum value would be a migration and a new mechanism, which is out of scope.
- **Mapping version.** Current is `concepts_v21` (Ops 5). Read it from the code
  (`MAPPING_VERSION`), never hard-code it in the script.
- **Production access** only through `scripts/prod_db.py` subcommands and `make prod-*` (Ops 16).
  The URL is never typed or printed. Follow the production runbook memory: one verified step at a
  time, with an explicit yes before each write. A merge is not a deploy, because Render auto-deploy
  is off.
- **Loud scripts** (2026-12-01): an empty read is a failure, and a crash is not a catch.
- **Guard-script anchors** (2026-12-04): if you add lines to a file that a `scripts/verify_*_guards.py`
  mutates, grep its anchors first.
- **Files:**
  - NEW: `scripts/disposition_data_quality.py`, `backend/data_quality/dispositions_v1.yaml`,
    `backend/tests/test_disposition_data_quality.py`.
  - UPDATE: `scripts/prod_db.py` (a subcommand), `Makefile` (2 targets), `engineering-findings.yaml`,
    `sprint-status.yaml`, this file.
  - No product code.

### Out of scope / deferred

- **Automatic retraction** of rows whose cause is fixed: backlog (D-ai).
- **The 48 open rows on AAPL, MSFT, NKE, NVDA**: not on Epic 13's pages (D-ag). Ops 4 holds the
  inventory.
- **Making AD-3's decimals tiebreak work** (`ad3_decimals_tiebreak_has_never_had_data`): it would
  resolve the precision pairs at the source, but it is a new ingestion field and mechanism, so
  backlog.
- **Why SHOP FY2022 stops resolving after `concepts_v8`**, and whether scoring reads an older
  version: task 7 records the answer only. Any fix is its own story, unless it is a wrong figure.
- **An `accepted` status value** or a frontend badge for dispositions: not needed (Dev Notes).
- **Normalising the 3 already-dismissed rows' ad-hoc `detail` formats**: cosmetic, not touched.

### References

- [Source: `_bmad-output/planning-artifacts/epics.md#Story 13.8b`]
- [Source: `engineering-findings.yaml#story_13_3_data_quality_issues_are_write_only`]
- [Source: `engineering-findings.yaml#story_13_8a_render` (`for_13_8b` counts)]
- [Source: `engineering-findings.yaml#ops_4_famous_filer_trial` (KO causes, inventory rule)]
- [Source: `engineering-findings.yaml#ad3_decimals_tiebreak_has_never_had_data`]
- [Source: `engineering-findings.yaml#data_quality_warnings_hide_year_and_concept` (Ops 8 rendering)]
- [Source: `.claude/context/project-context.md`: 2026-09-02 (a stale flag is a one-time cleanup,
  not auto-resolution), 2026-12-03 (counts vs contents), 2026-12-05 (a check on a constant field)]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (Claude Code), 2026-12-05.

### Debug Log References

- `make web` cannot run from the worktree: it has no `node_modules`, and Turbopack refuses a
  symlinked one ("points out of the filesystem root"). The web was served from the main checkout,
  whose `frontend/` is identical to `333dbc0`; the API ran from the worktree.
- The first full suite after the findings edit failed `test_every_finding_is_curated`: the new
  section was missing from `CURATED_SECTIONS` (the Ops 10 shape). Added, suite re-run.

### Completion Notes List

- Story context created 2026-12-05 from a measured dev-store inventory. Decisions D-ag, D-ah and D-ai
  were taken from Lawrence before writing.
- **Verdicts (34):** 1 `resolved` (OTEX FY2008 shares), 0 `dismissed`, 33 `accepted` and visible:
  27 precision pairs whose year is unresolved at `concepts_v21`, and 6 genuine disagreements
  (KO ×3, BCE ×2, SHOP depreciation), each naming both filings. The guardrail on D-ah decided the
  outcome: no precision pair's year resolves, so none could be dismissed.
- **No live fetch.** Every cause is from stored `raw_facts`/`filings`. Where they show when a figure
  changed but not why, the text says "cause not established" (task 8.2 was not needed, so no
  ticker/CIK request was made).
- **AC 7:** 5 epic-window rows, every value carried by dimensionless raw facts only (0 failures).
- **Task 7:** scores read only `concepts_v21`; no stale-version input. SHOP FY2022 / CP FY2009
  Piotroski aggregates from 2 and 4 signals are recorded as backlog (pre-existing, historical).
- **Deviation from the file list:** the script took a `--report` mode (task 1) instead of a separate
  inventory script; `scripts/prod_db.py` gained `dq-dispositions` (dry run unless `--yes`).
- **Pre-review checks (after the last edit):** `make test` 1068 passed; `make lint` clean. Mutations,
  each restored (`git diff` empty on the script afterwards):

  | Mutation | Caught by |
  |---|---|
  | drop the "open row with no entry" refusal | `test_an_open_row_with_no_entry_is_refused` |
  | precision tolerance half a unit → a full unit | `test_a_precision_pair_…[values8-False]` (117.0M v 117.6M) |
  | `accepted` → `dismissed` | `test_a_dry_run_…`, `test_apply_writes_each_verdict_…` |
  | dismiss without the year resolving | `test_dismissing_a_pair_whose_year_does_not_resolve_is_refused` |
  | evidence ignores dimensions | `test_the_evidence_fails_on_a_dimensioned_source_…` |
  | every plan "changes" (idempotency) | `test_apply_writes_each_verdict_and_a_second_apply_changes_nothing` |

### File List

- NEW `scripts/disposition_data_quality.py`
- NEW `backend/data_quality/dispositions_v1.yaml`
- NEW `backend/tests/test_disposition_data_quality.py`
- NEW review regressions: `backend/tests/test_disposition_{evidence,preservation,command,spec,current_version}.py`
- NEW `scripts/verify_disposition_guards.py` (17 assertion-only mutations)
- UPDATE `scripts/prod_db.py`, `backend/tests/test_prod_db.py`, `Makefile`
- UPDATE `backend/tests/test_sprint_status.py` (`CURATED_SECTIONS`)
- UPDATE `_bmad-output/implementation-artifacts/engineering-findings.yaml`
  (`story_13_8b_dispositions` new; `story_13_3_data_quality_issues_are_write_only` → decided)
- UPDATE `_bmad-output/implementation-artifacts/sprint-status.yaml`, this file

## Codex review (2026-12-05)

Reviewed `cd4aefc` against `333dbc0` following `docs/CODE_REVIEW.md`, with independent blind,
edge-case, verification-gap and acceptance reviewers. The original command had blocking evidence
and write-safety defects. Fixed the confirmed issues without changing any verdict, cause shown to
a reader, scoring formula, API, frontend or provider data. Status remains `review` until merge.

| ID | Severity | Original location | Reproduction | Fix |
|---|---|---|---|---|
| F1 | Blocking | `scripts/disposition_data_quality.py:285` | KO revenue evidence passed using only `Assets` facts, quarterly facts, or zero candidate values. | `7c59b7d`: require a mapped source, annual/fiscal-year-end eligibility and a nonempty pair; retain the dimension check as a falsifiable check. |
| F2 | Blocking | `scripts/disposition_data_quality.py:351` | `run(["--apply", "--evidence"])` returned 1 after persisting four test rows when evidence failed. | `adbf415`: evidence before updates; apply refusals roll back the transaction and print a named FAIL. |
| F3 | Blocking | `scripts/disposition_data_quality.py:246,272` | A later manual resolution was overwritten; a stale plan overwrote a changed status. A follow-up probe moved a row to an out-of-scope issuer after planning and it was still updated. | `f7b9612`, `0560467`: refuse changed applied records; update only matching status/detail/issue-type/ownership snapshots. Batch rollback is tested. |
| F4 | Should-fix | `scripts/disposition_data_quality.py:97` | A whitespace-only cause and evidence loaded successfully for a resolved entry. | `ea10052`: nonempty explanations, finite decimal evidence and malformed-spec refusals. |
| F5 | Should-fix | `backend/tests/test_disposition_data_quality.py:172` | Forcing `do_apply = True` still passed all 32 original tests (exit 0); the new command-path test fails (exit 2). Old-version and superseded evidence were also absent from fixtures. | `fbf3ebc`, `69671b7`: actual dry-run/apply command tests and independent stale-version negative controls; reusable mutation audit. |
| F6 | Blocking | `engineering-findings.yaml:5364` | AC 8 required `decided`, but the record said `parked`; no schema requires the latter. The record was wrong; D-ai was already decided. | `09e15a9`: record `decided`, retaining the reason, remaining cost and deferred implementation. |
| F7 | Nit | `backend/data_quality/dispositions_v1.yaml:110,124` | KO revenue and later SHOP depreciation accessions lacked the filed dates required by task 2.3. | `4d4a277`: add the dates verified from stored filing metadata. No reader-facing cause changed. |

The first negative regression run (`make test-one T=tests/test_disposition_data_quality.py`) was
**7 failed, 32 passed**, exit 2: unrelated/quarterly/empty evidence, overwritten manual resolution,
stale plan, post-commit evidence failure, and blank explanations. The issuer-move regression also
failed by `DID NOT RAISE`, exit 2, before the ownership guard. All are restored as passing tests.
The audit requires a named assertion failure (including pytest's `DID NOT RAISE` assertion), never
credits a crash, and restores the source in `finally`. Run it sequentially with other DB tests.

Independent live evidence, all read-only:

- Dev connection forced `default_transaction_read_only=on` and verified `SHOW transaction_read_only`.
  All 34 rows match the declaration and need zero changes. The tightened AC 7 check reads the five
  epic-window rows and all twelve eligible candidate-source observations are dimensionless.
  Six disputed pairs' tags, values, accessions and filing dates agree with the retained records.
- Production's running CPB overview reports `footer.mapping_version = concepts_v21`, equal to the
  local code. `make prod-check` alone proves schema parity, not deployed mapping parity; the API
  footer supplies the missing evidence. `make prod-dq-dispositions` (NO `YES`, NO apply) returns
  `34 rows matched, 0 would change`, exit 0. No dev or production write was performed in review;
  the author's earlier approved applies were not repeated.
- Re-rendered SHOP, KO, OTEX and CPB at 1280px on the existing dev servers. SHOP has 19 warnings
  and 19 explanations, KO has 3 and 3, OTEX and CPB have zero. Values/causes are unchanged.
- Deliberately left: automatic retraction and AD-3 precision ingestion (D-ai), out-of-scope filers
  (D-ag), and establishing the six restatement causes from external filing text. No SEC, Tiingo or
  Bank-of-Canada request. The bounded score-input check remains recorded as existing model debt;
  no mapping/scoring change or production deployment was made here.

After this record's last edit, run `make test`, `make lint` and
`make py F=scripts/verify_disposition_guards.py`, plus the read-only dev evidence and production
dry-run checks. Exact final counts are reported in the review response. All ten ACs are met after
the fixes; historical application/approval remains the author's recorded evidence, corroborated
by the current read-only state. The story and sprint remain `review`.

## Review focus

- The precision test (AC 3): does it compare at the coarser value's precision, and does a
  near-miss recast (NVDA-style 1.4M) fail it?
- Is the AC 6 refusal set complete? A partially matched production store must write nothing.
- Not verifiable in review: production's row set until task 9's dry run.

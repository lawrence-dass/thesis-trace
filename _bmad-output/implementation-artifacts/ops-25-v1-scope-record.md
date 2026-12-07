# Ops 25: The v1.0 scope is a recorded decision

Status: review
Date: 2026-12-07
Issue: closes #193 (M3: v1.0 released, due 2027-01-15).

## Intent

D5 says the first portfolio-complete release includes all four lenses, and D9 repeats that
all four still ship. v1.0 ships two of them in full and one piece of a third. Record that
as a decision (D13) so the planning documents agree with the product, and state plainly
which live filers are not hand-verified.

Lawrence's call (2026-12-07): **re-time D5, keep its end state.** v1.0 counts as
portfolio-complete; Value and Growth stay the long-term end state, built under D9.

## Boundaries

- Documentation only. No code, data, spec or deploy change.
- No new work is promised. Left-out items point at existing backlog issues; none is added
  to a milestone.
- Every claim about what ships is checked against the code or the golden dataset, not
  remembered.

## Acceptance criteria

1. `foundational-decisions.md` has a **D13** that states what v1.0 ships per lens (Value:
   reverse DCF only; Growth: none; Quality/Health and Integrity & Evidence: in full), that
   this re-times D5 and keeps its four-lens end state, and why.
2. D13 names the 13 live filers, the 9 hand-verified against EDGAR in
   `phase1_golden.yaml`, and the 4 that are not (AAPL, MSFT, NVDA, KO, `pending_fixture`).
3. D13 lists what v1.0 deliberately leaves out, each with its backlog issue: #213, #215
   (including the accepted low katex advisory, Ops 22 AC 1), #219, #222.
4. D5 and D9 each carry a pointer to D13 where their text says all four lenses ship, so
   no reader stops at the superseded sentence.
5. A grep for the superseded claim across `_bmad-output/` (excluding `archive/`) finds no
   other document asserting all four lenses ship in the first release.
6. Ops 24 is closed out: Status `done`, with its production check recorded.

## Tasks

- [x] T1 Verify the per-lens claims against `CompanyReport.tsx` and the per-filer claims
      against `phase1_golden.yaml` and `pipeline/universe.py`.
- [x] T2 Write D13; add pointers in D5 and D9.
- [x] T3 Grep for the superseded claim (AC 5); fix or justify each hit.
- [x] T4 Ops 24 close-out.
- [x] T5 Commit; PR closing #193, carrying the session's handover and the 2026-12-07
      `project-context.md` learning.

## Verification

**Per lens (T1).** `CompanyReport.tsx` sections: Valuation holds only `ReverseDcfCard`;
Financial Health holds Piotroski/Altman, `NearTermDebtShareCard`, `MaturityProfileCard`;
Integrity & Evidence holds Beneish/Sloan and `DataQualityWarnings`. No growth-trajectory
component exists. `PENDING_LENSES = ["value", "growth"]` (`api/repository.py:234`) already
tells visitors both lenses are pending, so D13 needs no product change.

**Per filer (T1).** `universe.py` lists 13 entries. `phase1_golden.yaml`: 9 `active`
entries, each with the four models, `near_term_debt_share`, `debt_maturity_profile` and
`reverse_dcf` (checked per ticker); AAPL, NVDA, KO, MSFT are `pending_fixture`.

**Superseded-claim grep (T3)**, `all four lenses|four lenses|portfolio-complete release|
Growth lens|Value lens` over `_bmad-output/` minus `archive/`:
- `foundational-decisions.md` D5, D9: pointers to D13 added.
- `epics.md` "Epic 2: Complete the Four Lenses": means the four *models*; not this claim.
- `ledgerlens-fundalens-consolidation-review.md:191`: the pre-decision source review D5 was
  distilled from. Historical input, not a governing document; left as is.
- `prd.md:337`, `SPEC.md` CAP-11/12, `EXPERIENCE.md:41`, `phase2-feature-catalog.md`: say
  Value/Growth are Phase 2 or not yet in scope. Still true; no edit.

**Mutations**: not applicable, documentation only.

## Codex review (2026-12-07)

**Verdict: approve after three documentation nits; no blocking or should-fix defect.**
All four review layers completed. Lawrence's scope decision and the existing backlog
decisions stand; no product code, data, formula spec or deployment was changed.

### Review findings

- [x] **R1, nit — stale Ops 24 production limitation.** Its final Review focus still said
  only AAPL had been compared with production and the other six awaited deployment,
  immediately below the new seven-filer production check. Comparing those two paragraphs
  reproduces the contradiction. Corrected the limitation to distinguish the earlier
  development pass from the completed recorded production pass (`abe2a06`).
- [x] **R2, nit — golden verification needed explicit limits and input sources.** D13's
  hand-verified description did not name fixture years and described recomputation only
  as from EDGAR. `test_golden_dataset.py` selects each company's `fiscal_year` and supplies
  separate `fye_close`/`fx_rate` inputs. The read-only local probe confirmed nine specific
  fixture snapshots, nine recorded prices and four FX inputs. D13 now names the primary
  years, points to additional `render_checks`, and states that market/FX inputs accompany
  EDGAR facts; it does not certify every displayed year (`438a799`). No fixture changed.
- [x] **R3, nit — CURRENT handover instructed the next session to start completed work.**
  Its Resume Point/Next Action still requested creating Ops 25 and closing out Ops 24,
  both already present in this diff. Updated the current handover for this review and
  preserved the original 06:11 archive. No agent policy or historical archive was changed.

### Acceptance evidence

- **AC 1:** D13's table and rationale agree with the company report's Valuation,
  Financial Health and Integrity & Evidence sections, and `LENS_CATEGORY`/`PENDING_LENSES`.
  Reverse DCF's historical comparisons and sensitivity surface remain part of that
  capability; they do not establish a separate Growth lens.
- **AC 2:** `make py F=_scratchpad/ops25_scope_probe.py` exited 0:
  `PASS: 13 universe entries = 9 active fixture snapshots + 4 pending; 63 expected blocks present`.
  The probe compared literal expected filer sets with the universe AST and golden YAML,
  checked all seven result blocks and fixture files for every active entry, and confirmed
  that pending entries contain neither fixtures nor expected values. No scorer was run.
- **AC 3:** Read-only GitHub checks confirmed #213, #215, #219 and #222 are open and have
  no milestone. Their bodies match D13, including the accepted KaTeX exception and #213's
  promotion condition. No issue or milestone was modified.
- **AC 4–5:** D5/D9 pointers sit next to the affected claims. An expanded case-insensitive
  search for four-lens, first-release and portfolio-complete claims outside `archive/`
  found no additional current governing promise. The consolidation review is explicitly
  a pre-PRD proposal; the story already explains why it remains historical. Epic 2's
  title refers to four models. End-state vision and Phase 2 descriptions remain valid.
- **AC 6:** GitHub confirms #221 merged as `6a40cfa` and #218 closed. Ops 24 is `done`
  and records its production check with its archived handover source. This review did
  not repeat that historical production sweep or independently recover its sampling step.

### Review triage and limits

The blind review's fixture-year and input-source suggestions are one disclosure issue
(R2). Its request to enumerate reverse DCF subfeatures is not a contradictory scope
claim: those remain within the explicitly included reverse DCF. Additional production
measurement artifacts would improve the historical record, but their absence does not
disprove the cited check; no new production result was invented. The other three review
layers found no additional confirmed defect. Raw SEC correctness and the original
independent hand calculations were not re-executed. Backend tests/lint are run after
the last edit; frontend checks and mutation audits do not apply to this doc-only diff.

## Review focus

- Is any per-lens or per-filer claim in D13 wrong against the code? It is the one place a
  reader learns what v1.0 is.
- "Hand-verified" here means what `phase1_golden.yaml` pins for one fixture year per filer
  (models, reverse DCF, debt share and profile); not every figure or year on the page.

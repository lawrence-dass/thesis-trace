# AGENTS.md: ThesisTrace for Codex and other agents

ThesisTrace computes financial scores deterministically from SEC filings. **A wrong figure that
looks right is the worst outcome.** A missing input is an explicit `insufficient_data` with a
reason, never a default. Every number is computed in code; an LLM only explains and cites.

This file is the short version of what applies to you. `CLAUDE.md` is mostly about Claude Code's
own tooling (hooks, auto mode, session handovers): don't read it whole. Two of its sections do
apply to you, and they are the single copy of those rules: **"Story workflow"** and
**"Definition of Done — live-data stories"**.

## What you are here to do

- **Review a story:** follow `docs/CODE_REVIEW.md`. The prompt is one line naming the story and
  branch.
- **Build a story:** the story file comes first, in `_bmad-output/implementation-artifacts/`:
  numbered criteria, then a task checklist that is the exit condition. BMad skills live in
  `.agents/skills/`.
- **Run a production step:** only the exact `make prod-*` step the prompt names, with Lawrence's
  yes before each write.

## Commands: `make`, never the underlying tool

`make` alone lists every target. A target is one approved command; a chain of raw commands is a
permission prompt for Lawrence.

| Need | Run |
|---|---|
| Every pre-review check, one summary | `make check` |
| Backend tests | `make test` (refuses the dev database: the teardown drops every table) |
| One test | `make test-one T=tests/test_x.py::test_y` |
| A one-off script | `make py F=<path>` (a file, never inline code) |
| Read the dev database | `make psql Q="select ..."` (read only during a review) |
| Servers | `make api` (:8001), `make web` (:3001), then `make wait-up` |
| A new checkout | `make worktree NAME=<task>` (goes in `.worktrees/`) |

**Never run `pytest` directly**, never use port 8000 (another project), and never run
`make pipeline` or anything with `--fetch`: those are live SEC EDGAR, Tiingo and Bank of Canada
requests, which Lawrence approves ticker by ticker.

## Where things are

- Story files, `sprint-status.yaml`, `engineering-findings.yaml`: `_bmad-output/implementation-artifacts/`
- Mapping and formula specs: `backend/canonicalization/mappings/specs/`, `backend/*/specs/`
- Architecture decisions (AD-n): `_bmad-output/planning-artifacts/architecture/*/ARCHITECTURE-SPINE.md`
- Spec contract: `_bmad-output/specs/spec-thesistrace/SPEC.md`

Grep these for the section you need. Most are long.

## Hard limits

- **Never merge, never push to `main`.** Work on a branch; Lawrence merges.
- A mapping or spec version stamped in any database is frozen: change it by adding a new version.
- Scope is frozen for v1.0 (GitHub milestones M1-M3). A problem outside the story is reported,
  not built, unless it is a wrong figure, a security problem or a broken page.
- Decisions attributed to Lawrence in a story file are settled: report a concern, don't code
  around one.
- Commits carry no `Co-Authored-By` or session trailers.
- A `.worktrees/` checkout or branch you did not create belongs to another session: don't touch it.

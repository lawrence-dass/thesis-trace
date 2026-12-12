# CLAUDE.md — Working guidance for ThesisTrace

Run `/session-start` first thing every session — it reads `.claude/handoff/CURRENT.md`
(the single source of truth for resume state) and `.claude/context/project-context.md`
(durable rules/learnings, loaded every session). Run `/session-end` before closing a
window. See `claude-workflow-kit` conventions below.

## Context Management (CRITICAL)

The agent manages its own context budget. These rules constrain **autonomous**
file reading — the user can always ask for any file explicitly.

### Core rule: just-in-time loading
Load a file ONLY when the current task actually needs it. Don't pre-read "to be safe."
Existence and size can be checked without spending tokens (see below).

### Required at session start
- `.claude/handoff/CURRENT.md` — session continuity (run `/session-start`).
- `.claude/context/project-context.md` — durable rules/learnings.

### Never auto-read (unless actively working on it, or the user asks)
- ❌ Large planning docs / specs under `_bmad-output/` — grep for the specific section instead of reading the whole file.
- ❌ `_bmad-output/archive/HANDOFF-*.md` — historical narrative, superseded by `project-context.md` + git/PR history.
- ❌ Slash-command / skill definition files (`.claude/commands/*`, `.claude/skills/*`) — read only when actively invoking or editing one.
- ❌ Config files (`package.json`, `pyproject.toml`, …) unless modifying them.
- ❌ Code files not being actively changed.

### Context budget targets
- **Session start:** < 25,000 tokens (~10% of budget).
- **Red flag:** > 50,000 tokens loaded before real work begins.

### Verify without reading
```bash
test -f file && echo EXISTS || echo MISSING   # existence, 0 tokens
wc -l file                                     # size, 0 content tokens
grep -n "pattern" bigdoc.md                    # locate a section before reading it
```

## Lawrence's standing preferences (honor every session)

1. **Mark the recommended option.** Whenever presenting choices, clearly highlight which one is recommended (and why), for quality development.
2. **Commit frequently** — and always commit at the end of every major task, with a clear message.
3. **Explain in plain language.** After each major task, give an easy-to-read recap of what was done and how to review it, so Lawrence can step away and come back without digging.
4. **Ask for all permissions in one go.** Before starting research or any multi-fetch task, list every web domain, live API fetch, or approval the whole task will need and ask **once**. Never drip-feed one approval at a time — it turns a single task into a chain of interruptions for no added safety, since the activity itself is already approved. Applies equally to the standing "ask before live EDGAR fetch" rule: name all the tickers/CIKs in a single request.

   **The mechanical half of this is now pre-granted** in `.claude/settings.json`: `make`
   targets, the narrow `uv run pytest/ruff/alembic` forms, `docker exec thesistrace-pg psql`,
   npm/next, lsof, curl to localhost, and the `data.sec.gov` / `www.sec.gov` domains. A
   2026-09-20 review cut the patterns that only LOOKED narrow — `TEST_DATABASE_URL=* *`,
   `env -u * *` and `uv run *` each authorize any command that follows, and `make` now covers
   what they were added for. That file
   replaced 201 accumulated one-off entries — 38 separate `curl -s` strings, 7 variants of
   the same pytest command — which is why prompts kept firing despite a long allowlist.
   **The editorial obligation is unchanged:** name every ticker and CIK you are about to
   fetch, in one message, BEFORE fetching. The permission is pre-granted; the disclosure is
   not optional, because its purpose is data integrity, not access control.

## Project shape

- BMad planning-driven project. Planning artifacts live under `_bmad-output/`.
- Canonical contract: `_bmad-output/specs/spec-thesistrace/SPEC.md` (+ its adopted companions: the architecture spine, the PRD, and `foundational-decisions.md`).
- Deterministic/LLM boundary is inviolable: all scores/numbers are computed deterministically; the LLM only explains and cites, never originates a figure.

## v1.0 release plan (read before proposing any work)

Adopted 2026-12-03, after Lawrence asked why finishing kept being prolonged. Nothing defined
"finished", so every finding and idea became another story. Dates and progress live in
**GitHub Milestones** (issues #184-#194): **M1 Data ready, Dec 18 · M2 Page ready, Jan 8 ·
M3 v1.0 released, Jan 15.**

1. **One story in progress at a time.**
2. **The list is frozen.** Only a wrong figure, a security problem or a broken page can join
   it. Everything else goes to the backlog, and is not proposed as the next task.
3. **If a date is at risk, cut scope first** (13.7b can ship as a plain table). Never cut a
   correctness check.
4. **If a date is missed, stop and ask Lawrence what to drop** before doing more work.
5. **Ten-minute check every Friday:** what merged, what's next, does the date still hold.
6. **One job per place.** GitHub holds dates and progress, story files hold the criteria,
   `sprint-status.yaml` stays the BMad record. Each story's PR body says `Closes #N`.

## Running things — use `make`, not a command chain

`make` with no target lists everything. **Use the target, not the underlying command**,
even when the chain is short.

This is not cosmetic. A permission rule is a PREFIX match, and 47% of this project's
3,254 recorded shell calls were unmatchable by any rule: 39% chained three or more
segments, 13% were `python3 - <<'PY'` heredocs, and 8% opened with `set -a && source
../.env`. The single most frequent blocked segment in the project's whole history is
`set +a`. Every one of those was a prompt for Lawrence. `Bash(make *)` covers all of it.

- **Tests are `make test`**, which REFUSES to run when `TEST_DATABASE_URL` is unset or
  equal to `DATABASE_URL`. The teardown drops every table, and that near-miss was
  previously prevented only by a rule in a document (see Anti-Patterns in
  `project-context.md`). It is now prevented by the tool.
- **One-off analysis goes in a FILE**, run with `make py F=<path>` — the scratchpad for
  throwaway work, `scripts/` for anything worth keeping. Never a heredoc: it cannot be
  allowlisted (it contains arbitrary code), it cannot be re-run, and it leaves no artifact
  to review.
- **Servers are `make api` (:8001) and `make web` (:3001).** Port 8000 belongs to
  Lawrence's riskpulse dev server — do not take it, and do not kill what is on it.
- Adding a workflow? Add a target with a `##` comment. A command typed twice is a
  missing target.

### Command shapes that defeat auto mode (measured 2026-10-08)

Auto mode's classifier approves most shell calls silently, but some SHAPES escalate to a
manual prompt every time. One session's transcript recorded **63 manual approvals**, and
they tracked shape, not risk (`make permissions-audit` re-measures this):

| Shape | Share of manual prompts | Share of auto-approved | Do instead |
|---|---|---|---|
| `VAR=…;` prefix (`W=/path; grep … $W/…`) | 60%* | — | the full absolute path, typed out every time |
| shell loops (`for`, `until`, `while`) | 10%* | — | one call per item in parallel; `make wait-up` for servers |
| `$(cat <<EOF …)` for a gh/commit body | — | — | Write the text to a file; `--body-file`, `git commit -F` |
| `cd <dir> && …` prefix | 55% | 1% | absolute paths, `git -C <dir>`, `make` targets |
| a path outside the project root | 36% | 7% | stay in the repo; worktrees go in `.worktrees/` (Git rule 5) |
| editing files from the shell (`sed -i`, `>>`, heredoc, `cp`) | 28% | 3% | the Edit / Write tools |
| inline code (`python3 -c`, `\| python3 -c`, heredoc) | 22% | 0% | a file run with `make py F=`; `gh --jq` for JSON |
| 3+ chained segments | 92% | 49% | one purpose per call; parallel calls instead of `;` chains |

A chain is not escalated by itself — half the auto-approved calls were chains too — but
nearly every prompt was one, so a chain is where the other four shapes hide. (A first,
hand-rolled pass truncated commands to 150 characters and concluded chain length did not
matter; the full-text measurement above reverses that.) The `cd` case is a known CLI
regression since 2.1.258: read-only compounds starting with `cd DIR` lost static
auto-approval. A `cd` prefix also defeats every prefix rule above it — `Bash(make *)` does
not match `cd backend && make test`.

\* **Re-measured 2026-12-10 over seven sessions (366 manual approvals): the `cd` ban was
obeyed by substitution.** Agents replaced `cd DIR &&` with `W=DIR; … $W/…`, which defeats a
prefix rule in exactly the same way: 207 of 343 prompts in the six earlier sessions began with
a variable assignment, 36 were loops. A rule that names a symptom invites a workaround, so
the shapes are now **refused mechanically**: `.claude/hooks/command_shape_guard.py`, a
PreToolUse hook, rejects the first four rows of the table before they reach Lawrence, and
the agent rewrites the command in its next call. `scripts/permission_audit.py` reads its
shapes from that hook, so the guard and the measurement cannot disagree. A new shape that
escalates goes into the hook's `SHAPES`, with a test, not into this prose.

## Story workflow (read before starting a story)

> **Operative copy lives in the BMad skills now** (2026-10-08): `_bmad/custom/bmad-create-story.toml`
> and `_bmad/custom/bmad-dev-story.toml` inject these rules and the live-data DoD into the
> workflows themselves — `bmad-dev-story`'s base text says "execute continuously" and its HALT
> list omitted split triggers and blocking decisions, which outranked this prose mid-story.
> This section keeps the rationale. **Change a rule in both places**, or the two will drift.

Measured 2026-09-18 against `reslint`, the sibling BMad project: reslint averages **1.15
commits per story** and clears 4-8 stories a day; ThesisTrace's Story 13.3 took **19
commits over 8 days**, shipped three mapping versions, and was declared "complete" seven
days before it merged. The quality bar is not the difference — reslint's own Epic 29, where
it began verifying an LLM instead of trusting it, slowed to the same pace. The difference is
that reslint stories are BOUNDED and ThesisTrace's were not.

1. **No implementation without a story file.** Run `bmad-create-story` first and write
   `_bmad-output/implementation-artifacts/<epic>-<story>-<slug>.md`: numbered acceptance
   criteria, then a task checklist. **The checklist is the exit condition** — when the boxes
   are ticked the story is over, even if the system is still interesting. reslint has 37 of
   these files; ThesisTrace had 2 (stories 1.1 and 5.7), and everything after Epic 5 was
   implemented straight from `epics.md` prose. That is the whole gap. `epics.md` ACs
   describe a destination; the story checklist describes a stopping point, and detail in the
   wrong artifact reads like coverage.

2. **One outcome per story.** Compare the two title shapes: reslint's "credit a keyword
   everywhere it appears" against 13.3's "brand-intangible concept mapping across the
   US-GAAP filers" (three filers, fourteen members, a new engine mechanism, a migration and
   an audit projection). **Split immediately when either trigger fires:**
   - the story needs a SECOND spec/mapping version, or
   - it opens a finding its own ACs do not require.

   Both fired twice in 13.3. When splitting genuinely risks two artifacts disagreeing — the
   argument 13.3's own AC made for staying whole — ship the artifacts in one story and move
   the PER-FILER data into the next one; the risk lives in the mechanism, not in the data.

3. **Ship the fix, defer the finding.** A discovery is BLOCKING only if it contradicts this
   story's own ACs, or a wrong figure is already user-visible. Everything else becomes a new
   story and the current one merges. Default is defer. The ZTS brand-concept question was
   found on 2026-09-15 and blocked Story 13.4, not 13.3 — deferring it would have merged
   13.3 four days earlier with nothing lost. This rule does NOT relax the Definition of Done
   below; it decides which story the DoD is applied in.

4. **Ask a blocking decision the moment it surfaces, with a recommendation.** Lawrence
   confirmed 2026-09-18 that mid-story decisions and review handoffs do NOT break his flow —
   mechanical approvals do (see standing preference 4). Parking a decision in a handover
   turned a two-minute call into three days of latency. Ask immediately, batched with any
   other open questions, and say which option you recommend.

5. **Run the pre-review checks before handing over a Codex prompt.** Adopted 2026-11-30.
   Ops 10 and Ops 11 each needed two or three Codex rounds, and every finding that forced a
   second round was something the author could have caught alone:
   - **Re-run the full suite after the LAST edit**, not before it. Ops 10's new finding was
     missing from `CURATED_SECTIONS` because the suite ran before the edit that added it.
     "Full" means all five: `make test`, `make lint`, `make web-test`, `make web-lint`,
     `make web-types`. Ops 39b ran four, and CI caught what the fifth would have. **`make
     check` runs all five** and prints one summary line each, ready for the PR body.
   - **Search by behaviour, not by name.** After removing a duplicate, grep for what it DID
     (`toFixed`, `.round(`, `Decimal(`), not what it was called. Ops 11 deleted
     `formatScore` and missed `WhatChanged` re-formatting scores under another name.
   - **Expected values are literals.** A test that rebuilds its expectation with the code
     under test (or the API's own float) can only agree with it.
   - **Mutate the key lines before claiming coverage.** Break each line the story exists to
     change, confirm a test fails, restore it. Ops 11's round 2 found two mutations no
     test caught.
   - **Put the results in the PR body**: suite counts after the last edit, and each mutation
     with the test that caught it.

   **A second review round happens only when round 1 finds something blocking.** Should-fix
   and nit findings are fixed on the branch, re-verified by these checks, and merged
   without another round.

6. **Every Codex review follows `docs/CODE_REVIEW.md`.** Adopted 2026-12-03; the long
   per-story prompt is retired.
   - The story file ends with a **"Review focus"** section, about five lines: the riskiest
     parts and what could not be verified. Do not repeat the guide or the criteria there.
   - The prompt is one line, handed over in the same turn the PR opens:
     `Review Story <N> on branch <branch>, following docs/CODE_REVIEW.md.`
   - **Check Codex's commits before Lawrence merges**, one by one, and say "safe to merge"
     or what is wrong. Codex's fixes are otherwise the least-reviewed code in the PR: #101
     changed correct wording to match a wrong comment, and #159's new test would have
     broken on the next migration.
   - After three reviews, ask whether the guide is helping and cut what is not. **Asked
     2026-12-03 after 13.6a, 13.6b and 13.6c: kept as is** (Lawrence). Each round found
     real, reproduced gaps with small, checkable fixes.

## Definition of Done — live-data stories (read before calling one finished)

**Applies to any story that touches SEC EDGAR / Tiingo / Bank-of-Canada ingestion,
concept mapping, a formula spec, or a figure rendered to a user.** Ordinary code
stories use the normal bar: tests pass, lint and types clean, PR green.

The extra bar exists because on this project a green suite has repeatedly meant
nothing. Story 5.4: four real bugs behind 27 passing tests. PR #74: a figure
rendering "0.97B" on two live pages, behind 34 passing tests, a clean `tsc`, and a
written analysis of that exact helper. Rendering the page is what found both.

1. **Verify per-year coverage against live `data.sec.gov` company-facts — never tag
   existence.** A tag can exist and not cover the years you need; filers switch tags
   mid-history (CP's PP&E, FY2021). This is the class the original `shares_outstanding`
   bug belonged to, and it recurs per taxonomy.
2. **Check it is not already answered first.** `engineering-findings.yaml` holds the
   spikes and live verifications; re-fetching wastes a permission ask and risks
   recording a worse answer than the one already there.
3. **A coverage gap may be a DECISION, not a defect** — grep the mapping spec and read
   the `note` before "fixing" it. BCE's debt stopping at FY2023 looks exactly like a
   tag-switch bug and is a live-verified comparability choice.
4. **A gap in every concept at once is a method smell, not a finding.** Real tagging
   gaps are concept-specific. Re-bucket on `end`, not EDGAR's `fy`.
5. **Render it in a browser**, and choose subjects by which code paths they exercise,
   not by convenience. A spot-check only covers the filers you picked — Story 6.6 was
   clean on four and broken on the two not chosen.
6. **Before writing golden entries, confirm the fixture can exercise the new concept.**
   The golden fixtures are trimmed subsets; an entry a fixture cannot reproduce pins an
   outcome while asserting nothing.
7. **Record the verification** in `engineering-findings.yaml`, and **ask for every
   domain, ticker and CIK in one request** (standing preference 4).
8. **Triage what the verification finds** — blocking vs deferred, per rule 3 of the story
   workflow above. Every one of the six defects that reopened Story 13.3 was real; only two
   of them blocked 13.3's own acceptance criteria.

Full incident record: `.claude/context/project-context.md`.

## Git workflow (read before making any commit)

Lawrence runs multiple sessions on this repo (desktop and cloud, sometimes overlapping) — a prior collision between two concurrent sessions caused a real divergence (see `_bmad-output/archive/HANDOFF-2026-07-29.md`'s "Real bug found and fixed post-implementation" section for the full story), and a second collision occurred on 2026-08-15 by a different route (rule 5). Rules 1-4 govern what each session commits; rule 5 governs where it works, and the two failures came from those two different places:

1. **Every session works on its own new feature branch — never push directly to `main`.** At the start of a session, `git pull origin main` first, then create a fresh branch (e.g. `claude/<short-task-description>-<date>`). Never reuse an old branch name from a prior session.
2. **Merge back via PR, not a direct push to `main`.** This surfaces any conflict with other concurrent work as a normal PR diff to review, instead of a rejected push discovered after a lot of independent work has piled up.
3. **Pull `main` before starting substantive planning/architecture work specifically** — BMad workflow state (memlogs, spines, specs) can diverge just as easily as source code, and is harder to merge automatically.
4. Push and open the PR at natural checkpoints (end of a story/epic, end of a planning phase) rather than batching a very long uninterrupted run — smaller, more frequent syncs make any real conflict small and easy to see.
5. **Two local sessions must never share one checkout — give each its own `git worktree`.** Rule 1 is not sufficient on its own. A branch is per-repository but the *working directory* is shared, so a second session running `git checkout` switches the files underneath the first one, mid-task, with no warning to either.

   ```bash
   make worktree NAME=<task>      # branch claude/<task>-<date> from origin/main, .env link, npm ci, uv sync
   git worktree list              # who currently holds what
   make worktree-rm NAME=<task>   # once its PR has merged; refuses uncommitted work, keeps the branch
   ```

   **Inside the repo, not beside it** (changed 2026-10-08). A sibling `../ThesisTrace-<task>`
   is outside the project root, so every command touching it prompts in auto mode and the
   Read tool refuses it outright (`blockReadsOutsideWorkingDirectories`) — the BMad upgrade's
   sibling worktree cost ~20 manual approvals in one session. `.worktrees/` is gitignored;
   a worktree there still needs its own `.env` and `node_modules` (both gitignored), which
   `make worktree` provides. If dependency setup fails, rerun the same target and name to
   resume setup. Created by hand, a worktree lacks both: on 2026-12-10 `make web`
   failed with `next: command not found` in one made before the target existed.

   **This has happened, on 2026-08-15.** Session A committed session B's handover, switched the shared checkout to a new branch and opened PR #76. Session B — still believing it was on its own branch — found five files whose contents were *older* than `HEAD`: committing them would have silently reverted two already-merged PRs (#74's `compactAmount` fix, and #76's own `Badge.test.ts`, which showed as a deletion) inside a commit labelled "session handover". This is the same class of divergence as the 2026-07-29 incident above, reached by a different route.

   **Detecting it after the fact:** `git status` is useless here — the five files showed as five ordinary `M` flags. Read the *direction* of `git diff` instead: if the `-` lines carry NEWER content than the `+` lines, the working tree is behind `HEAD` rather than ahead of it, and committing would revert rather than advance. `git reflog` then shows the checkouts and commits the other session made. **Never resolve this with `git add -A`.** Restore the affected paths from `HEAD` individually, then verify the recovery by running the tests rather than by trusting a clean `git status` — a reverted file and a correct file both produce no output.

6. **A handover never gets its own PR** (adopted 2026-12-01, after #175 was a PR holding
   nothing but the handover). `/session-end` commits the handover to the session's
   still-open PR, normally the story awaiting Codex review. If everything is merged, it
   leaves the handover uncommitted in the main checkout, and the next session's first PR
   carries it. Pushing it straight to `main` is still forbidden: the 2026-08-15 collision
   above began with a handover commit. The steps are in `.claude/commands/session-end.md`,
   Step 6b.

# Code review guide

For an independent reviewer (normally Codex) given one story and one branch. Review, fix what you
confirm, commit, push, report. **Never merge.**

ThesisTrace computes financial scores deterministically from SEC filings. A wrong figure that looks
right is the worst outcome. A missing input is an explicit `insufficient_data` with a reason, never a
default.

## 1. Read in this order

1. `AGENTS.md` (commands, limits, where things are), then the story file in
   `_bmad-output/implementation-artifacts/`: acceptance criteria, decisions, out of scope.
2. The diff: `git diff origin/main...<branch>`. Form your own view of what could be wrong.
3. Only then the story's "Review focus" and completion notes, and the PR description. These are the
   author's **claims to check**, not facts.

Decisions attributed to Lawrence are settled. Report a concern; do not reopen or code around one.

## 2. Check

- **Criteria:** each one is met by code that runs, not by a comment, a docstring or a ticked box.
- **Figures:** traceable to a filed fact. Nothing is rounded, defaulted or picked between conflicts.
- **Tests:** they fail for the right reason. Look for loops over empty results, and for expected values
  rebuilt with the code under test. Try mutations the author's audit does not cover.
- **Writes:** safe to run every night. A second run adds nothing, and other issuers and versions are
  untouched.
- **Migrations:** one head, schema matches the model, safe to apply before the new code starts.
- **Pages:** render them when anything visible changed.
- **Then put this list away.** Look for what neither it nor the author thought of.

## 3. Classify

Every finding needs `file:line` and how you reproduced it. If you could not reproduce it, say so.

- **Blocking:** contradicts a criterion, shows or stores a wrong figure, is a security problem, or
  breaks a page, the pipeline or a deploy.
- **Should-fix:** real, but none of the above.
- **Nit:** style or wording.

## 4. Fix

- Fix confirmed findings at the root cause, **one commit per finding**, so each can be checked alone.
- If a comment and the code disagree, decide which is wrong before changing either.
- A test you add must survive the next story: do not pin today's latest version or migration head.
- A problem outside the story's criteria is reported, not built, unless it is a wrong figure, a
  security problem or a broken page. Scope is frozen for v1.0.
- Leave the story's status at `review` in the story file and `sprint-status.yaml`. `done` means merged.
- No `Co-Authored-By` or session trailers in commits.

## 5. Limits

- No writes to the dev or production database. Tests run through `make test`, which refuses dev.
- No SEC EDGAR, Tiingo or Bank of Canada requests.
- Never push to `main`. Port 8000 belongs to another project.

## 6. Run after your last edit

`make check` (all five suites, whatever changed: in Ops 38 a backend spec change broke two frontend
tests), then every mutation audit the story names. Earlier results do not count. Paste `make
check`'s summary into the report.

## 7. Report, in this order

1. **Verdict on the branch as it stands after your fixes:** approve, or do not merge, and why in one
   sentence. Then say whether the original code had anything blocking.
2. **Findings:** severity, `file:line`, reproduction, and fixed (commit) or left (reason).
3. **Criteria:** each one met, not met or not checked.
4. **Results:** exact test, lint and audit counts after the last edit.
5. **Not verified:** anything you could not check.

A second round happens only if this one finds something blocking.

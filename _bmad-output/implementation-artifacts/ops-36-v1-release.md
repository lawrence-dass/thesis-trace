# Ops 36: the README matches what is live, and v1.0 is tagged

Status: in-progress
Date: 2026-12-08
Issue: closes #194 (M3: v1.0 released, due 2027-01-15). The last open v1.0 item.

## Intent

The README is the first thing a visitor reads, and every line in it is a claim. Several
are already stale (test counts, merged-PR count, "in progress" work, screenshots taken
before the fundamentals and score-history redesigns). Bring every claim in line with the
live product and D13 (`foundational-decisions.md`, the v1.0 scope record from Ops 25),
then tag and publish v1.0.

## Boundaries

- Documentation and screenshots only. No code, data, spec, migration or deploy change.
- No new work is promised. Anything v1.0 leaves out points at an existing backlog issue
  (D13's #213, #215, #219, #222; #233 is backlog too). Nothing joins a milestone.
- Every claim is checked against the code, the live production API or GitHub. None is
  written from memory, including the counts.
- Tagging, publishing the release and closing milestones are outward-facing: each needs
  Lawrence's explicit yes at the moment it happens.

## Acceptance criteria

1. **Claims audit.** Every factual claim in `README.md` is listed in a table here (claim,
   source checked, result), and each one is true at the commit the PR merges. That includes
   the models and features listed, the 13 companies, the principles table (rounding policy,
   the decision count, append-only history, the optional LLM), the architecture diagram's
   providers, the test counts, the project counts, and the "how it was built" status.
2. **v1.0 scope stated.** The README says what v1.0 ships per D13 (Quality/Health and
   Integrity & Evidence in full; Value: reverse DCF only; Growth: none yet), which filers
   are hand-verified (9) and which are not (4, `pending_fixture`), and links the known
   limits to their backlog issues. The wording agrees with D13; it does not restate it.
3. **Screenshots are current.** `docs/images/compare.png` and `company-report.png` are
   re-taken from production at one stated width and theme, and their alt text describes
   what they show.
4. **Links work.** Every link and anchor in the README resolves (live site, methodology,
   in-page anchors, repository files), checked rather than assumed.
5. **Checks pass after the last edit** (`make test`, `make lint`, `make web-test`), and
   the PR carries the session handover (Git rule 6).
6. **After merge, with a yes for each:** an annotated tag `v1.0` on the merge commit on
   `main`; a GitHub release from it whose notes summarise what ships, how it is verified,
   and what is left out (with issue links); then milestones M1, M2 and M3 closed.

## Tasks

- [ ] T1 Claims audit: table of every README claim against code, production API, GitHub.
- [ ] T2 Rewrite the stale lines; add the v1.0 scope and limits (AC 2).
- [ ] T3 Re-take both screenshots from production; update alt text.
- [ ] T4 Check every link; run the checks; commit; PR closing #194 with the handover.
- [ ] T5 After merge: tag, release notes, release, milestones; one yes per step.

## Verification

(filled in by T1-T5)

## Review focus

- Is any README claim false against the code or production today? Counts drift fastest.
- Does the v1.0 scope wording agree with D13, without promising Value/Growth dates?
- The release notes are public and permanent once published: check them before T5.

---
name: repo-settings
description: Check a GitHub repository's settings against the standard set the pull request workflow depends on (merge options, default-branch ruleset, required CI checks, Copilot review) and apply what is missing. Use when setting up a new repository, or when asked whether a repository's settings are right.
argument-hint: "[owner/name]"
---

# Repository settings

If `${CLAUDE_SKILL_DIR}` arrives unexpanded (as in Antigravity), replace it
with the folder containing this `SKILL.md`.

The standard set is in `${CLAUDE_SKILL_DIR}/scripts/standard.json`: merge
methods and squash message, and one ruleset on the default branch (no deletion,
no force push, linear history, pull requests with 0 approvals, resolved
threads and stale approvals dismissed, Copilot review on every push, nobody
may bypass). The repository defaults to the current one.

1. Run `python3 ${CLAUDE_SKILL_DIR}/scripts/check.py [owner/name]`. It only
   reads. It lists each setting that differs, with the current and standard
   value, then notes what can't be set and anyone but the owner who can merge.
2. Show the user the differences and ask before going on. `apply` never
   removes anyone's access: tell the user about the people listed.
3. Run `python3 ${CLAUDE_SKILL_DIR}/scripts/apply.py [owner/name]`. It
   changes only what differs, so a second run changes nothing.

## Rules the scripts follow

- An existing ruleset on the default branch is updated, not duplicated. Rules
  and parameters the standard doesn't name are kept, because updating a
  ruleset replaces its whole rule list.
- Required checks are the GitHub Actions check names the latest merged PR
  reported, matrix combinations included, so jobs that run only on the
  default branch (releases, nightlies) are never required. A check the
  ruleset requires but CI no longer reports is listed and removed, since it
  would block every PR. A repository without workflows requires none. Required
  checks from other services are kept and noted.
- If an open PR stops reporting one of those names (a job rename), or there is
  no merged PR yet, the right names can't be told: the required checks are
  left alone and a note says why. Run it again once that is settled.
- A failed lookup stops the command; only "no workflows directory" means no CI.
- A private repository on a plan without rulesets still gets the merge
  settings; the note names what couldn't be set.
- Approvals stay at 0 because GitHub doesn't let authors approve their own PRs.
- The standard guards against forgetting a setting; it is not a security control.

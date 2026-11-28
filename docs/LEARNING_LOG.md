# Learning log

Two or three lines after each phase: what was learned, what was hard, what to do differently.

---

## P0 — Skeleton and privacy firewall (2026-11-27)
_(Draft by Claude; rewrite in your own words.)_
- **Packaging.** The package can live inside the skill folder. With hatchling's `packages = ["skills/role-player-analyst/scripts/glueguy"]` the editable install works, and pytest's `pythonpath` makes the tests import that same copy, so there is no build step that could drift.
- **Hooks.**
  - `git grep --cached` searches the index, so the hook checks exactly what is about to be committed rather than the working tree.
  - Commit messages are not visible to pre-commit, which is why there is a separate `commit-msg` hook.
  - Before the first commit, `git restore --staged` fails because HEAD does not exist yet; use `git rm --cached` instead.
- **CI details.**
  - In a multi-line step, GitHub's default Windows shell (pwsh) only checks the exit code of the last command, so a failing `ruff check` would pass silently. The test job therefore sets `shell: bash`.
  - The logs of a public repository are public, so the CI privacy scan reports only counts and never paths, because a path could itself contain a term.

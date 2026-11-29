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

## P1 — Schema, IO, presets, validation (2026-11-28)
_(Draft by Claude; rewrite in your own words.)_
- **The best source for box-score identities is a statisticians' manual, not a rulebook.** The NCAA Basketball Statisticians' Manual defines steals, blocks, assists and the TEAM line in terms that become inequalities directly. It even ends with a "Statistics Accuracy Check" for rebounds. The rulebooks supply only the game length, the point values and the foul limits.
- **Rounding needs intervals, not a magic tolerance.** A box score with whole minutes rarely adds up to exactly 200. Reading 31 as 30:30–31:30 and summing the intervals accepts every correctly rounded box score and still catches real errors. A test of mine expected a one-minute excess to fail, and the validator was right to accept it.
- **A typo cannot be isolated to its row in a full box score.** The row residuals add up to the team-total residual, so one wrong cell always fails both its row identity and its column sum. Together the two point at the cell, which is the 2D-parity idea planned for v0.2, already visible in P1's findings.
- **Surprise:** in NCAA, a field goal scored in the wrong basket is credited to TEAM, not to a player, so the team's points can exceed 2·FGM + 3PM + FTM.
- **Test-design lesson:** an injection that breaks exactly one check has to compensate the other cells. Writing those compensations exposed two mistakes in my own test edits: the plus-minus sum caught a margin change I had missed.
- **Tooling:** argparse exits 2 on usage errors, which collided with "invalid input". The rulebook PDFs were too large for the fetch tool, so they were downloaded and read page by page.

## P2 — Metrics, pooling, rest-of-team (2026-11-28)
_(Draft by Claude; rewrite in your own words.)_
- **Structural anchors make strong tests.** Weighted by minutes, a team's USG% and every on-court share average exactly 20 %, and ORB% averages the team's rate divided by 5. One property test checks a whole family of formulas this way: any wrong scaling would break the anchor.
- **The bounds test found a real flaw in a standard formula.** B-Ref's AST% estimates teammates' on-court field goals from minutes, and with few minutes and many own field goals that estimate goes negative. The metric now reports "undefined" instead of a negative percentage.
- **Pooling has more rules than "sum, then divide".** A column missing from one game must not be pooled over the other games, possessions must be estimated from the pooled totals, and a game without team totals has to drop out of the team-based metrics only. Linear ratings (Game Score, EFF) are the exception where averaging is exact, and one test shows both sides.
- **Sources:** NBA.com's glossary gives official formulas for the shooting metrics. B-Ref's could not be read in the session, because of the no-scraping rule, so they wait for the maintainer's check. EFF and PIR have no official glossary entry.
- **Process slip:** a stray `python3 -` line in a shell command hung the session until it was stopped. On Windows, call `.venv/Scripts/python` explicitly, as CLAUDE.md says.

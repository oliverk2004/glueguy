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

## P3 — Uncertainty and wording (2026-11-29)
_(Draft by Claude; rewrite in your own words.)_
- **The property test found a real effect I had not thought of.** I expected that more attempts at the same rate always raise the confidence. With the Jeffreys prior that is false on small samples: the posterior mean starts pulled toward 50 %, and as that pull fades the probability can dip by a point or two before it rises. The fix was a better definition ("reached and stays reached") and a hybrid search: exact values for the first 400 attempts, bisection after that.
- **Test the test's metric too.** My first coverage test demanded a small *average absolute* deviation from 80 %. Discrete data make every interval's coverage oscillate, so the right check is the *average coverage*: about 80 % for Jeffreys against 59–75 % for the normal approximation on 5–20 attempts. That is Brown, Cai & DasGupta's point.
- **Absolute tolerances fail at the edges.** The inverse incomplete beta needed a relative stopping rule for quantiles below 1e-15. Shapes in the hundreds leave about 12 good digits, because log B(a, b) subtracts large lgamma values.
- **Honest limits are tests too.** 5/6 from three comes out "almost certain" above 35.7 % under a flat prior. A test now says so in plain words, so that nobody mistakes the wording for a safeguard (D-023).
- **Tooling:** a Python heredoc whose string replacement failed left the file untouched, by design: everything was written at the end. The Edit tool is safer for multi-line code changes.

## P4 — Rules, roles, context questions (2026-11-29, in review)
_(Draft by Claude; rewrite in your own words.)_
- **A firing and a quiet case per rule found a real gap.** "He was +15" did not register as a plus-minus take until the keyword lists learned numbers with a sign.
- **Prefer computed thresholds.** The small-sample rule fires on the width of the computed interval rather than on a fixed attempt count, so the rate and the sample decide it together.
- **Short keywords need word boundaries.** "per" would have matched "percent" and "perimeter".
- **Generated references double as review sheets.** The maintainer approves texts by reading `references/rules.md`, not TOML.

## P5 — Render, SKILL.md, plugin (2026-11-29, in testing)
_(Draft by Claude; rewrite in your own words.)_
- **The linter caught its author.** My own "good" test draft typed "80 % interval" by hand, and the linter rejected it, as it should: the level has a placeholder too.
- **Statistic names contain digits.** 3P%, 2PA, per 40 and 3-point are not numbers. The linter needs an explicit allowlist, kept short and documented in the narrative contract.
- **The certainty ban had to reach the computed words.** Otherwise `{fg3_pct.wep}` could still print "almost certain" on a six-attempt sample (D-023).
- **Windows pipes are cp1252.** The CLI now reads and writes UTF-8 explicitly, or Finnish text and en dashes arrive garbled.
- **A plugin at the repository root ships everything.** Pointing the marketplace at the skill folder ships only the skill, and `claude plugin validate --strict` passes.

## P6 — Real NBA cases (2026-11-30, waiting for verification)
_(Draft by Claude; rewrite in your own words.)_
- **Two requests are enough.** LeagueGameLog with player rows and with team rows gives every player's line and both teams' totals for each game. That is exactly privacy-minimal input, so no per-game box-score requests are needed.
- **The search asks glueguy, not itself.** It only adds up counts. Each candidate's rates, intervals and fired rules come from `build_analysis`, so a case is chosen only if the skill would flag it the same way.
- **One bad line should not cost a season.** Invalid games are left out and counted, and a hot stretch may not cross one.
- **The column names matched.** The 2025-26 response has exactly the columns nba_api declares and the tests assumed. A required field without a column would still stop the conversion.
- **Real box scores passed validation.** All 26,651 player games of 582 players passed every check, with no false alarm from the identities. The data is clean, too: whole minutes for players, team minutes of only 240, 265 or 290, and empty cells only in percentages without attempts.
- **Real data found a hole in the guardrail.** `small_sample_rate` fired on 5/6 but not on 6/6, because the interval narrows at 100 % (D-033). The search hid the hole at first, since it dropped every candidate the rule did not flag. Now it reports such cases as missed. The lesson: a search that filters on the thing under test cannot find that thing's failures.
- **The certainty ban needed numbers too.** On 6/6, `.prob` said 1.00 and `.more` said 0. A ban on words alone left the same claim open in digits.
- **An analysis takes about half a second.** Most of the time goes to the exact scan in `attempts_to_confidence`, about 70 ms per metric. A season of about 550 players therefore takes 4–5 minutes. That is fine once a season, but league-wide work in v0.2 may want it faster.
- **New channels, same terms.** MCP servers and wrappers for NBA data reach the same sources, so they do not change D-009.
- **stats.nba.com stops answering.** The two season requests worked in the morning. A few hours later, even a one-player request timed out. The verification script now caches its requests, pauses between them, gives up after two failures, and reports "unchecked" apart from a real difference.
- **"Looks good" is not a check.** The maintainer's quick look at `VERIFY.md` was honest about what it was, so the comparison became code that records what it compared with.

## P7 — Evals and the v0.1 release (2026-11-30, started)
_(Draft by Claude; rewrite in your own words.)_
- **The runner documents itself.** `claude plugin eval init` carries a full authoring guide, and the case schema, with strict grader keys, is in the CLI itself. Reading it there gave the exact format of this version.
- **Reports are published by default.** `claude plugin eval` publishes its HTML report to claude.ai unless it gets `--no-publish`. For a project whose data must not leave the machine, that default needs a flag every time.
- **A regex cannot tell a claim from its denial.** "Not an elite shooter" contains "elite shooter", so wording is checked by an llm grader, and regex is kept for computed numbers.
- **A number has many spellings.** The same TS% is written 49.0 %, 49 % or .490, and a grader that accepts only one form would fail correct answers.
- **Synthetic data needs the same identities as real data.** Swapping a designed line into a synthetic game broke the cross-team rebound bound. The generator now gives the teammates the missed shots that the rebounds need, and each case asserts its trap before it is written.
- **The pilot ran nothing, and still scored.** On this Windows machine, the runner refused every run, because Bash was granted and there was no sandbox to confine it. It graded the empty answers anyway: 0.33 in both arms, from a rubric that forbade something an empty answer cannot do. A rubric that only forbids can be passed by silence, and a score can hide an error.

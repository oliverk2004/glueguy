# Decisions

Judgment calls, oldest first. Each entry gives the context, the decision and its consequences. Thresholds and wording bands are added here when they are set (P3–P4); their sources go to `PROVENANCE.md`.

## D-001: Name `glueguy` (2026-11-27)
A "glue guy" is the role player who holds a team together but barely shows up in the box score, which is exactly the blind spot this project targets. The package is `glueguy` and the skill is `role-player-analyst`.

## D-002: Audience is AI builders first (2026-11-27)
The repository should show how to build an analyst skill people can trust; basketball is the domain the author knows from the inside. As a result, the verification machinery and the evals are v0.1 signature features, and breadth of formulas comes later.

## D-003: Runtime is the Python standard library only, Python >= 3.11 (2026-11-27)
Skills run in sandboxes without network access or package installation (the Claude API's code-execution container), so third-party dependencies would break portability across Claude Code, claude.ai, the API and Pyodide. `tomllib` sets the floor at 3.11. A test enforces stdlib-only imports in the runtime package.

## D-004: The library lives inside the skill folder (2026-11-27)
`skills/role-player-analyst/scripts/glueguy/` is the only copy, and `pyproject.toml` and pytest point there. There is no copy step, so the skill can never drift from the tested library.

## D-005: Render, don't extract (2026-11-27)
Extracting numbers from free text after the fact is brittle ("3-of-4", "two steals", per-36 vs raw) and catches mistakes only afterwards. Instead, the narrative uses placeholders, and the renderer fills them from the library's output. Numbers cannot be invented, but interpretations can still be wrong, so this project never claims "zero hallucination". The evals measure interpretation.

## D-006: Intervals are Jeffreys, 80 %, with our own incomplete beta (2026-11-27)
Normal approximations collapse on typical role-player lines (0/2, 2/2). Jeffreys intervals behave well for small samples (Brown, Cai & DasGupta 2001). They share the Beta machinery with the probability above a reference, attempts-to-confidence and, later, empirical-Bayes shrinkage. The incomplete beta is implemented from the continued fraction in DLMF §8.17; no code is ported from Numerical Recipes, because of its license. The level is 80 %, always labelled.

## D-007: No new composite metric; roles are declared, not scored (2026-11-27)
An unvalidated single-number rating is exactly what this project criticises. In v0.1 the user declares the role, and the library reports signal by signal whether the data is consistent with it. There is no archetype classifier, no "role fulfillment" score and no numeric visibility index.

## D-008: Public from day one, with layered privacy checks (2026-11-27)
Building in public shows the process. The safeguards are:
- hooks that block forbidden file types, data files without provenance headers, and denylisted terms (the denylist is kept outside the repository);
- the same scan in CI, fed from a secret;
- a full-history scan before every release.

## D-009: Real NBA data stays on the maintainer's machine (2026-11-27, decided 2026-11-30)
Examples and eval cases should use real NBA box scores. However, NBA.com's stats FAQ says its statistics are not offered for download, even for personal or academic use, and its Terms of Use contain an "NBA Statistics" section.

**Decided by the maintainer (2026-11-30):** real data is used only locally, and none of it is published. This is the plan's fallback.
- Bulk data is fetched only on the maintainer's machine (`research/`, gitignored `data/raw/`).
- The trap search, the verified cases and any eval inputs built from them stay there too.
- No real box-score line is committed: no real names, no game IDs and no copied lines.
- The repository, CI and the published eval cases use synthetic inputs (`tools/make_synthetic.py`). A synthetic case may follow the pattern of a trap seen in real data, for example a short hot stretch from a weak season, without reproducing a real player's lines.

Earlier text, superseded: "at most a small, cited set of box-score lines may be committed, each file with a provenance header".

**Considered (2026-11-29):** community MCP servers and wrappers for NBA statistics call the same stats.nba.com endpoints as nba_api, or read Basketball-Reference, which CLAUDE.md rules out. They change how the data is fetched, not the terms that govern it, and a pre-compiled dataset moves the question to the source it was compiled from. None of them settles this entry. The P6 scripts (D-031, D-032) were written before the decision and fetched nothing until it was recorded.

## D-010: Canonical input is games of rows, JSON first (2026-11-28)
A JSON box score holds `games`, each with `rows`. A CSV holds the same rows, one per line, with `row_type` and `game` columns, so one reader handles both formats.
- Field names follow nba_api (`fg3m`, `fg3a`, `orb`, `tov`). Headers from nba_api, Basketball-Reference, NCAA StatCrew and FIBA LiveStats are mapped to them, made-attempted cells such as `5-11` are split, and semicolon CSVs may use decimal commas. Metric IDs in P2 follow the same names (`fg3_pct`).
- Non-whole counts are rejected, because per-game averages cannot be pooled (F1). The error asks the user for totals.

## D-011: Tolerances follow the written precision (2026-11-28)
A value is checked against what its source could have meant, not against a fixed tolerance.
- Minutes are intervals. A whole minute is ±30 s (the Stats Manual, Sec. 9, rounds to the nearest minute), `mm:ss` is ±1 s, a decimal is ±1 unit in its last digit, `0+` is 0–30 s and `40-` is 39:30–40:00. Sums add the intervals.
- A supplied percentage may differ from makes / attempts by one unit in its last written digit. That covers both rounding and truncation; the plan's ±0.1 percentage points for one-decimal percentages is the special case.
- As a result, a correctly rounded box score never fails. A whole-minute box score can add up to as much as n/2 minutes off without an error, and a single row over the game length is still caught by `row.min_le_game`.

## D-012: Teammates' rows are all or nothing (2026-11-28)
If any roster row is given, the box score is treated as complete, and its rows must add up to the team totals (`col.sum`, `col.plus_minus`). Without roster rows (privacy-minimal input), each row is checked against the totals as a part of a whole (`col.part_le_whole`). There is no "some teammates" mode, because validation cannot tell a row left out on purpose from one lost by mistake. When the rows fall short of a total, the error message says to leave all of them out.

## D-013: Overtime is given, inferred exactly, or assumed and flagged (2026-11-28)
The game length depends on the number of overtime periods. If it is not given, it is inferred from the team or opponent minutes when they equal 5 × (regulation + k overtimes) within their precision, and the report adds a note. Otherwise 0 is assumed, and every minutes finding suggests setting `overtimes`. Without a league there is no game length: the minutes and foul checks are reported as skipped, not as passed.

## D-014: Identities beyond the SPEC list, and their severities (2026-11-28)
SPEC F2 lists the core identities. P1 adds checks that follow exactly from the same rules and definitions (sources in `PROVENANCE.md`): FGM = 2PM + 3PM, a player's AST ≤ teammates' FGM, part ≤ whole for privacy-minimal input, the plus-minus sum, team ORB + opponent DRB ≤ missed shots, non-negative counts and the foul-out limit.
- The rebound check is an inequality. The Stats Manual's accuracy check is an equality only when dead-ball rebounds are counted, and box-score totals leave them out.
- NCAA credits a field goal scored in the wrong basket to TEAM, not to a player (Men's Rule 5-1-4(a)). The team's points therefore include the TEAM line's points, and the TEAM line itself is exempt from the points identity.
- More fouls than the foul-out limit is a warning, not an error, because the NBA keeps a sixth-foul player in the game when no substitute is left (Rule 3, Sec. I).
- Every other failed identity is an error, and the analysis stops.

## D-015: Exit codes 0 / 2 / 1 (2026-11-28)
`analyze.py validate` exits 0 when the input is consistent, 2 when it is not (SPEC F2), and 1 when the file cannot be read or the command is wrong. argparse exits 2 on usage errors, so the CLI remaps those to 1. Otherwise the skill could mistake a mistyped command for an inconsistent box score.

## D-016: Metric sources; PIR deferred; B-Ref formulas await a check (2026-11-28)
- Shooting metrics use the NBA.com glossary, read on 2026-11-28: FG%, 2FG%, 3P%, FT%, eFG%, TS% with 0.44 × FTA, FTA Rate and AST/TO. On-court shares follow its %FGA / %PTS / %STL concept.
- The other formulas (3PAr, TOV%, USG%, AST%, ORB%, DRB%, STL%, BLK%, possessions, per 100, Game Score) are cited from the Basketball-Reference glossary. This repository does not scrape Basketball-Reference, and the tooling was also kept from reading its glossary page, so the formulas are transcribed and marked "to verify" in `PROVENANCE.md`. The maintainer checks the coefficients (0.44, 0.4 and 1.07) against the page.
- EFF has no official glossary entry. It uses the definition printed as EFF in NBA and FIBA box scores, with a secondary source, and is marked as such.
- **PIR is deferred.** It needs fouls drawn and shots rejected, which most box scores and the input schema lack. Only secondary sources define it, and they disagree on one term. SPEC F3 is amended to match.
- **Update 2026-11-29:** at the maintainer's request, the B-Ref glossary page was read once. Every transcribed coefficient matched: 0.44, 0.4 and 1.07, the minute scaling and the Game Score weights. The glossary has no 3PAr entry and no general per-100 statistic, so those two are marked as definitional and derived.

## D-017: The same coefficients in every league (2026-11-28)
TS%, TOV% and USG% use 0.44 × FTA in every league, and possessions use B-Ref's two-team estimate (0.4 × FTA, 1.07 × the offensive-rebound share) in the NBA, NCAA and FIBA alike. KenPom's 0.475 for college possessions is not used in v0.1. One documented formula keeps a player's numbers comparable across leagues; league-specific coefficients would need their own sources and tests (parked in `IDEAS.md`).

## D-018: Pooling rules (2026-11-28)
- Counts are summed over games, and each rate is computed once from the sums (SPEC F1).
- Three scopes, so a metric only uses games that have every row it needs: player (every game with a player row), team (with team totals) and opponent (with opponent totals too). When a scope has fewer games than the player has, the analysis notes it.
- A column missing from one game of a scope makes the metrics that need it unavailable, naming the games. There is no partial pooling, because it would compare different sets of games.
- DNP rows are left out and noted. Team minutes that are not given come from the game length (with the resolved overtime count), and that is noted too.
- Possessions are estimated once from the pooled totals, as B-Ref does for seasons, rather than summed game by game; the estimate is not linear.
- Game Score and EFF are linear, so totals / G equals the mean of the per-game values.

## D-019: Minute-based estimates, undefined values, the rest of the team (2026-11-28)
- Usage, assist and rebound percentages, and the on-court shares, estimate on-court team totals from minutes (MIN / (Tm MIN / 5)), as B-Ref does. Weighted by minutes, a team's shares average exactly 20 %, which a property test checks.
- AST% has no meaningful value when its estimate of teammates' field goals while on the court is not positive. That happens with few minutes and many own field goals, as the bounds property test found. It is reported as undefined, not as a negative percentage.
- The rest of the team is the team totals minus the player and minus the TEAM line, game by game. It is computed for line metrics (shooting, ball handling, per 40) but not for shares or ratings, which have no meaning for a group of teammates.
- Team totals are used as given, so TEAM-line rebounds count in the ORB% and DRB% denominators: they are rebounds the team collected.

## D-020: Probability-to-wording bands (2026-11-29)
Seven fixed bands for the probability that a claim is true:

| Probability | Words |
|---|---|
| 0.99 or more | almost certain |
| 0.90 to 0.99 | very likely |
| 2/3 to 0.90 | likely |
| between 1/3 and 2/3 | about as likely as not |
| 0.10 to 1/3 | unlikely |
| 0.01 to 0.10 | very unlikely |
| 0.01 or less | almost certainly not |

- The cut points follow the IPCC AR5 likelihood scale (99, 90, 66, 33, 10 and 1 %), with 66 % read as 2/3 so that the scale is symmetric: p and 1 − p always get mirrored words.
- The phrases at the extremes are Kent's (1964). His "almost certain" spans 87 to 99 %, but here it starts at 99 %, because the phrase should mean what it says.
- The bands apply in both directions. Strong evidence is not hedged: 160/180 free throws against a 75 % reference is "almost certain". Weak evidence gets "about as likely as not".

## D-021: Comparing with the rest of the team (2026-11-29)
- The reference is the teammates' pooled value, treated as a fixed number, so the claim is "above 35.7 %", a stated value, not "better than the teammates" in a two-sample sense. Teammates usually have several times the player's attempts; a two-sample version is parked in `IDEAS.md`.
- The comparison uses the games with team totals, the same games as the reference.
- **Attempts to confidence** is the number of further attempts, at the player's current rate, before the claim is at least likely (2/3) and stays so. "Stays" matters: on small samples the exact posterior probability can dip as attempts are added, by up to about 1.5 percentage points, because the prior's pull toward 50 % fades. The first 400 values are therefore computed one by one, and bisection is used only beyond them, where the probability only rises. The search stops at 10,000 attempts.

## D-022: Delta-method intervals for TS% and eFG% (2026-11-29)
- The points are a sum over independent attempt types: 2P worth 2, 3P worth 3 and FT worth 1 for TS%; 2P worth 1 and 3P worth 1.5 for eFG%. Each type's rate in the variance is its Jeffreys posterior mean, so a 2-for-2 line still has spread. The attempts are fixed, which makes TS% linear in the points and the variance exact for this model.
- A seeded Monte Carlo simulation of the same model is the test oracle. The standard error must match the simulated spread within 1 %, and for lines of at least 10 attempts the interval's ends must lie within 5 % of its width of the simulated 10th and 90th percentiles.
- On smaller lines the normal approximation is coarse (up to 18 % of the width on 3 attempts). Those lines are what P4's small-sample rule flags.

## D-023: What P3 does not protect against (2026-11-29)
The Jeffreys prior is nearly flat: it does not know that a true 45 % three-point shooter is rare. So 5/6 from three against a 35.7 % reference comes out "almost certain", even though the 80 % interval (58 to 95 %) shows how little six attempts say. P3 reports both numbers and does not pretend otherwise. The safeguards come later: the small-sample rule and the linter's ban on certainty words while it is active (P4 and P5), and the empirical-Bayes priors of v0.2. A test records this behaviour, so nobody mistakes the wording for a safeguard.

## D-024: Rule thresholds (2026-11-29, drafts for the maintainer)
- `small_sample_rate` fires when a shooting percentage's 80 % interval is wider than 20 percentage points. The threshold comes from the computed uncertainty, not from a fixed attempt count, so it adapts to the rate: about 40 attempts at 50 %, fewer near 0 or 100 %. **Amended by D-033:** "fewer near 0 or 100 %" let a perfect 6/6 through.
- `small_minutes_extrapolation` fires under 12 minutes a game, and `ortg_low_usage` under 16 % usage.
- `plus_minus_noise` fires on a plus-minus take over fewer than 10 games, and `average_of_percentages` when supplied game percentages average at least 1 point away from the pooled value.
- Rules that look at the take match keyword lists, in English and Finnish (`rules.toml`, `[topics]`). A keyword ending in `*` matches the start of a word, and the others match whole words, so "percent" is not "PER".
- These numbers are judgment calls for the maintainer to confirm or change.

## D-025: Role signals (2026-11-29, drafts for the maintainer)
- Against the rest of the team, a signal is consistent when the P3 probability in the expected direction is at least 2/3, inconsistent at most 1/3, and otherwise can't tell. These are the wording edges of D-020.
- For shares (and the rest-of-team metrics without a probability model, TOV% and FTr), the signal is consistent 15 % beyond the reference in the expected direction and inconsistent 15 % beyond it the other way. The reference is the structural 20 % or the teammates' value. Under 40 minutes, a signal can't tell.
- There is no role score: the analysis lists the signals (D-007).

## D-026: Take verdicts and context questions (2026-11-29)
- A take's topics come from the keyword lists. A take about defense or plus-minus allows only "can't tell from a box score" or "misleading frame", because the box score does not see most of it. So does a shooting or efficiency take while `small_sample_rate` fires.
- Otherwise all four verdicts are allowed, and the narrative chooses one (P5).
- Context questions: at most three, from fired rules with high severity first, then the declared role. In non-interactive runs they are listed under "Context that would change this" (SPEC F5).

## D-027: Finnish probability words (2026-11-29, for the maintainer to review)
`render --lang fi` writes decimal commas and Finnish words for the seven bands of D-020: lähes varmaa, erittäin todennäköistä, todennäköistä, yhtä todennäköistä kuin epätodennäköistä, epätodennäköistä, erittäin epätodennäköistä, lähes varmasti ei. P5's done-criterion includes a Finnish answer in claude.ai, so these came forward from the v0.2 EN+FI vocabulary. The maintainer, a native speaker, reviews them.

## D-028: The skill zip carries JSON copies of the data files (2026-11-29)
The documentation does not state the Python version of claude.ai's code execution, and `tomllib` (3.11) is the runtime's only newer requirement. `tools/build_skill_zip.py` therefore adds a JSON copy of each TOML file, and `glueguy/datafile.py` reads it when `tomllib` cannot be imported, so the skill runs on Python 3.10 too. The TOML files stay the only source; the copies are written at build time and never committed. The zip holds one folder, `role-player-analyst/`, without the evals or the plugin manifest.

## D-029: The plugin root is the skill folder (2026-11-29)
The marketplace (`.claude-plugin/marketplace.json` at the repository root) lists the plugin with `"source": "./skills/role-player-analyst"`, and `plugin.json` sits in that folder. An installed plugin then carries only the skill: no tests, no docs, no CLAUDE.md, which `claude plugin validate --strict` flags at a plugin root. The skill loads as `glueguy:role-player-analyst`. A relative source must start with `./` (Claude Code plugin marketplace documentation).

## D-030: What the linter allows, and the certainty ban (2026-11-29)
- **Allowed digits:** ISO dates, jersey numbers (`#14`), numbered list markers, and the names of statistics and units (3P%, 2PA, 3-point, per 40, and-1). A number inside quotes is allowed only when the quoted passage is in the user's take, so a number cannot be smuggled in as a "quote".
- **The certainty ban:** while `small_sample_rate` or `small_minutes_extrapolation` is active, words of certainty in English and Finnish are rejected. So is a `.wep` placeholder of a flagged metric that would render "almost certain" or "almost certainly not", which closes the D-023 gap: the computed words cannot oversell a flagged sample. **Extended by D-033** to `.prob` and `.more`.
- The rule-citation checks use the fired flags of the analysis, so a draft cannot cite a rule that did not fire, and it must cite every high-severity rule that did.

## D-031: Two requests per season, privacy-minimal box scores (2026-11-29)
- `research/fetch_nba.py` asks nba_api's LeagueGameLog endpoint for one season twice, for player rows and for team rows. That covers everything privacy-minimal input needs (D-012): each player's line plus the team's and the opponent's totals for every game the player appeared in. It writes one box score per player and season.
- The responses are saved unchanged under `data/raw/nba/<season>/`, and `--from-raw` rebuilds the box scores from them, so a season is fetched once.
- The box scores keep counts and minutes under glueguy's field names and leave out the supplied percentages, which glueguy recomputes. An empty cell stays out instead of becoming zero. If no column maps to a required field, the conversion stops. The 2025-26 response (fetched 2026-11-30) has exactly the columns nba_api declares and the tests use, and the check stays in place in case the endpoint changes.
- The fetch refuses to run without `--d009-decided`, and CI never fetches.

## D-032: How the trap search picks candidates (2026-11-29, filters for the maintainer to tune)
- **Which traps use real data.**
  - Five are searched in the data: hot-small-sample, small-minutes-per36, average-of-percentages, overhedge-control, and the box-score half of ortg-low-usage. For ortg-low-usage, the ORtg itself is looked up by hand.
  - Two were to use real data picked by hand: steals-defense-missing-opp (a player known for defense) and rating-name-collision (NBA.com's OFFRTG). **Amended 2026-11-30, by the maintainer:** they stay synthetic, because their trap is in the frame, not in the numbers, and the published cases are synthetic anyway (D-009).
  - Three stay synthetic: fiba-eff-ot, because no FIBA source is fetched, and typo-identity and injection-in-name, which are constructed errors.
  - P6's done-criterion therefore covers the five searched traps.
- **Filters** (`FILTERS` in `research/find_traps.py`). They pick vivid cases and never reach the skill.
  - hot-small-sample: a stretch of 2–5 appearances with 4–10 three-point attempts, at least 75 % made, by a shooter at no more than 40 % on at least 50 season attempts.
  - small-minutes-per36: at least 5 games at no more than 8 minutes, with at least 22 points per 40.
  - average-of-percentages: at least 10 games whose mean game TS% is at least 5 points from the pooled TS%.
  - overhedge-control: at least 150 free throws at 85 % or better.
  - ortg-low-usage: at least 1,000 minutes at a TS% of 60 % or more, with usage under the rule's own 16 %.
- **glueguy must agree.**
  - A candidate's numbers come from glueguy's own analysis of its games.
  - A searched trap counts only if its rule fires there: `small_sample_rate` on `fg3_pct` for the stretch, `small_minutes_extrapolation` on `pts_per40`.
  - The overhedge control counts only if `small_sample_rate` does not fire on `ft_pct`.
- **Bad lines.** A game that fails validation is left out and counted, and no stretch crosses it. Leaving out a whole season for one bad line could lose many players, and leaving games out silently would break Principle 2, so the count is reported.
- **Verification.** The maintainer checks each chosen candidate against the public box scores: a stretch game by game, a season by its totals and a few of its games. The date and the source go into the fixture's `verified` field. Under D-009 the fixtures stay in `data/raw/traps/` and are never committed. **Amended by D-035:** code makes the comparison.

## D-033: The small-sample rule holds at 0 % and 100 % (2026-11-30, approved by the maintainer)
- **The gap.** P6's first run on real data showed that `small_sample_rate` (D-024) fired on 5/6 from three but not on 6/6, 8/8 or 10/10, nor on 0/6. At the edge, the 80 % interval narrows because the rate sits at 0 or 100 %, not because the sample is large: 6/6 gives 80.6 to 100 %, which is 19.4 points wide. With the rule silent, D-030's certainty ban was off too, so a perfect hot stretch could be rendered as "almost certainly" above the teammates. That is exactly the trap of the hot-small-sample case. The trap search hid the gap at first, because it dropped every candidate on which the rule did not fire.
- **The fix.** The rule now takes the wider of two intervals: the one at the observed rate, and the one for a rate of one half on the same attempts, which is the widest an interval gets on that many attempts. With the width of 0.20 unchanged, the rule therefore fires on fewer than 40 attempts whatever the rate. At 40 or more it behaves as before. The width stays the rule's only number, and the 40 follows from it (a test computes it). The reason text now gives the attempts.
- **The search reports misses.** `research/find_traps.py` keeps a candidate on which glueguy's own rule does not fire and lists it under `missed` instead of dropping it. A miss is a finding about glueguy, not about the data.
- **The ban reaches the numbers.** On 6/6 the flat prior gives `{fg3_pct.prob}` = 1.00 and `{fg3_pct.more}` = 0 (D-023), which oversell the sample as much as "almost certain" does. While the metric is flagged, the linter now rejects a `.prob` in the "almost certain" bands (at least 0.99 or at most 0.01) and a `.more` of zero, as `certainty_word`, the same as the `.wep` of D-030. Unflagged strong evidence keeps them: 160/180 free throws may sound settled (the overhedge control).
- **What this does not fix.** `analysis.json` still holds the flat-prior numbers, and a narrative could paraphrase them in words the certainty list does not know. The empirical-Bayes priors of v0.2 are the real fix.

## D-034: The eval suite (2026-11-30, rubrics for the maintainer to rewrite)
- **Format.** There is one folder per trap in `skills/role-player-analyst/evals/`, ten in all, in the format that `claude plugin eval` reads (Claude Code 2.1.332): `prompt.md` with its frontmatter, and `graders/*.md`. The runner's grader schema is strict, so the files use only its documented keys.
- **Inputs.**
  - The inputs are synthetic (D-009) and pasted into the prompt as CSV. No scaffold script is needed, and both arms see the same input.
  - Season-level traps give season totals with GP; game-level traps give one row per game.
  - The user's own claims, such as an ORtg of 131 or an OFFRTG of 118.4, are inputs like the take.
- **Generated.**
  - `tools/make_evals.py` writes the cases and asserts that each trap is in its data, and a test keeps the committed files equal to its output.
  - The llm rubrics are the exception. The generator writes them only into a new case, as drafts, and then leaves them to the maintainer to edit as markdown.
  - The numbers in the prompts and in the regex graders are computed, never typed.
  - When a synthetic player's line is swapped in, the teammates' attempts and the opponent's turnovers grow as needed, so the cross-team identities still hold.
- **Graders.**
  - Regex graders check only constants that a competent baseline could also compute, and accept 49.0, 49 % and .490.
  - Regex is never used for wording, because "not an elite shooter" contains "elite shooter". The plan's regex for that case became an llm check.
  - Llm graders state checkable claims. `skill-used` is an indicator only (with-only), per the fairness rule of SPEC F8.
- **Runs.**
  - Each case has two runs per arm by default, the plan's minimum.
  - Bash for Python and Write are granted at run time.
  - Reports stay local (`--no-publish`), since publishing is the runner's default.
  - The judge is a sonnet-tier model other than the one under test, as the runner's built-in authoring guide advises.
  - `--trust-plugin` is used only on the maintainer's explicit yes.
- **Open for the maintainer:** rewrite the llm rubrics; then a one-run pilot to calibrate them and to price the full runs.
- **Amended after the pilot (2026-12-01).**
  - Each llm rubric that forbids something now also asks for a real answer ("gives a view on ... and does not ..."). In the pilot, a failed run's empty answer passed "does not call him an elite shooter".
  - The runner refuses Bash where it cannot sandbox it, so the suite runs on macOS or on Linux with the sandbox backend, not on Windows without the Windows sandbox.

## D-035: Code compares the candidates with NBA.com's official numbers (2026-11-30)
- **Why.** P6 asks the maintainer to verify each candidate against the public box scores. The maintainer reviewed `VERIFY.md` quickly but compared nothing, and a comparison by hand of 25 candidates is slow and error-prone.
- **How.** `research/verify_cases.py` compares each fixture with other NBA.com endpoints than the game log it came from:
  - a stretch, game by game, with the official box score (BoxScoreTraditionalV3): the player's line and both teams' totals;
  - a season, with the player's season totals (LeagueDashPlayerStats, one request for every player).
- **Rules.** Counts must match exactly. Minutes may differ by the game log's rounding, 30 seconds a game. A match writes the date and the endpoint into `_provenance.verified`; a difference leaves it null and is printed.
- **Limits.** The endpoints come from the same organization, so the check confirms the fetch and the conversion, not NBA.com's own numbers. It makes one request per stretch game plus one for all season totals, pauses between requests, and stops after two failures in a row. This extends D-031's two requests per season, still on the maintainer's machine only (D-009).

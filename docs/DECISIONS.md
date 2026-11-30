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

## D-009: Real NBA data, but bulk data stays local (2026-11-27, partly open)
Examples and eval cases should use real NBA box scores. However, NBA.com's stats FAQ says its statistics are not offered for download, even for personal or academic use, and its Terms of Use contain an "NBA Statistics" section. Therefore:
- bulk data is fetched only locally (`research/`, gitignored `data/raw/`);
- at most a small, cited set of box-score lines may be committed, each file with a provenance header.

**Open:** after reading the terms, the maintainer decides whether to commit real lines or to generate eval inputs locally (fallback: synthetic inputs in CI). This must be settled before P6.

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
- `small_sample_rate` fires when a shooting percentage's 80 % interval is wider than 20 percentage points. The threshold comes from the computed uncertainty, not from a fixed attempt count, so it adapts to the rate: about 40 attempts at 50 %, fewer near 0 or 100 %.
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
- **The certainty ban:** while `small_sample_rate` or `small_minutes_extrapolation` is active, words of certainty in English and Finnish are rejected. So is a `.wep` placeholder of a flagged metric that would render "almost certain" or "almost certainly not", which closes the D-023 gap: the computed words cannot oversell a flagged sample.
- The rule-citation checks use the fired flags of the analysis, so a draft cannot cite a rule that did not fire, and it must cite every high-severity rule that did.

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

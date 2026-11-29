# Specification (v0.1)

## Problem

Box scores, and the composite ratings built on them (PER, Game Score, EFF/PIR), systematically misjudge role players:

- volume is rewarded, so low-usage players look worse than they are;
- low usage inflates offensive rating;
- steals and blocks count events, not positioning, rotations or deterrence;
- small samples are read as if they were certain.

Language models repeat the same mistakes, and on top of that they make numbers up.

## Users

1. People who analyse basketball with Claude: players, coaches, scouts and agents, analysts, fans. Especially for role players, and for NCAA and FIBA leagues, where little advanced data exists.
2. Developers who want a reusable pattern for a trustworthy analyst skill in another domain.

## Principles

See `CLAUDE.md`: numbers from code, validate first, standard-library runtime, computed uncertainty in both directions, no new composite metric, everything sourced.

## Functional requirements

### F1 Input
- JSON is the canonical format. CSV uses one row per line with a `row_type` column (`player`, `roster`, `unassigned` for the TEAM line, `team`, `opponent`). The skill transcribes pasted tables and screenshots into the CSV template. The format is specified in `skills/role-player-analyst/references/input-format.md`.
- One player's line(s) plus team and opponent totals are enough (privacy-minimal input); teammates' rows are optional.
- Optional fields: `league`, `declared_role`, `external` (user-supplied ORtg / PER / EFF, interpreted, not recomputed), `context`, `take`.
- Multiple games are pooled: counts are summed, percentages are never averaged.

### F2 Validation
- Accounting identities: row (PTS = 2·FGM + 3PM + FTM, REB = ORB + DRB, makes ≤ attempts, 3PM ≤ FGM, MIN ≤ game length), column (roster sums = team totals, minutes = 5 · (game length + OT)), cross-team (STL ≤ opponent TOV, BLK ≤ opponent missed FGA, AST ≤ FGM), and recomputation of supplied percentages.
- On failure: exit code 2 and no analysis, unless `--accept` is given, which is recorded in the output.
- Every check has an ID and reports the cells involved; the full list is in `references/input-format.md`, with sources in `PROVENANCE.md`.

### F3 Metrics

| Data available | Metrics |
|---|---|
| Player line | FG/2P/3P/FT%, eFG%, TS%, 3PAr, FTr, TOV%, AST/TOV, per-40, Game Score, EFF (PIR deferred, D-016) |
| + team totals and minutes | USG%, AST%, rest-of-team references, on-court shares |
| + opponent totals | possessions, ORB%, DRB%, STL%, BLK%, per-100 |
| League constants | interpreted only, or user-supplied (PER) |

Each metric declares its formula source and required inputs (capability matrix). `explain <id>` shows the formula and the inputs used.

### F4 Uncertainty and wording
- Jeffreys intervals (80 %, always labelled), probability above a reference, attempts-to-confidence, delta-method interval for TS%.
- Fixed probability-to-wording bands, applied in both directions.

### F5 Rules, roles and takes
- 9 rules (TOML): `small_sample_rate`, `small_minutes_extrapolation`, `ortg_low_usage`, `composite_volume_bias`, `steals_blocks_as_defense`, `plus_minus_noise`, `average_of_percentages`, `linear_role_scaling`, `rating_name_collision`.
- 5 declared roles (creator, spacer, connector, interior finisher/rebounder, defensive specialist) with team-relative signals (consistent / inconsistent / can't tell), visibility levels and film checks. No score.
- Take verdicts: supported · not supported · can't tell from a box score · misleading frame.
- Up to 3 context questions; in non-interactive runs they are listed under "Context that would change this".

### F6 Render and lint
- Placeholders are filled from `analysis.json`; `[F:rule_id]` citations become numbered footnotes with sources; a receipt shows the version and the input's SHA-256.
- Lint errors: a digit outside a placeholder, an unknown placeholder, an unavailable metric, citing a rule that did not fire, omitting a high-severity rule that did fire, certainty words while a small-sample flag is active.

### F7 Distribution
- A Claude skill (`skills/role-player-analyst/`), a Claude Code plugin with a single-plugin marketplace, and a zip for claude.ai.

### F8 Evals
- 8–10 trap cases in `skills/role-player-analyst/evals/`, run with and without the skill via `claude plugin eval`. Skill-specific artifacts (placeholders, receipts, footnotes) are never scored.

## Non-functional requirements
- Python >= 3.11, standard library only at runtime; works on Windows, macOS and Linux, and in sandboxes without network access.
- Deterministic: the same input gives the same output (seeded wherever randomness is used, e.g. test oracles).
- Tests with pytest and hypothesis; CI on Ubuntu/Python 3.11 and Windows/Python 3.14.

## Out of scope for v0.1

- Computing PER or any metric that needs league constants; Dean Oliver's individual ORtg (v0.2).
- Any new composite rating; a numeric "visibility index"; an archetype classifier or role score.
- League-wide datasets and empirical-Bayes priors (v0.2).
- Correcting screenshot transcriptions (v0.2; v0.1 transcribes and validates only).
- An MCP server; a web dashboard (a Pyodide demo is planned for v0.2).
- Usage-scaling predictions ("could he handle a bigger role?").
- An open manual tracking schema.
- Scraping any website, committing bulk data, or using non-public data of any kind.

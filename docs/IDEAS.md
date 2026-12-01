# Ideas (backlog)

Parked ideas. Nothing here gets built until it is moved into the roadmap.

## Maintainer TODO

- [ ] **Write the story: why a role player built this.** A short personal essay for the README and the portfolio, planned for around the v0.1 release.

## Parked for later versions

See the v0.2, v0.3 and moonshot lists in [ROADMAP.md](ROADMAP.md).

Parked during P1:
- **Dead-ball rebounds as an optional input.** They would turn `cross.reb_le_misses` into the Stats Manual's exact accuracy check (team A ORB + team B DRB = team A missed shots). That is useful for the v0.2 screenshot checksums.
- **An opponent TEAM line.** In NCAA, points scored in the wrong basket go to TEAM. The team side handles this through the `unassigned` row, but an opponent's TEAM points still fail its points identity, and the error message says why.

Parked during P2:
- **PIR (EuroLeague Performance Index Rating).** It needs fouls drawn and shots rejected as input columns, plus an official definition (D-016).
- **League-specific coefficients**, such as KenPom's 0.475 × FTA for college possessions. Each would need a source and tests (D-017).
- **Pace** (possessions per 40 or 48 minutes). It is not in SPEC F3, and possessions are already reported.

Parked during P3:
- **A two-sample comparison with the teammates**, P(player's rate > teammates' rate) with both posteriors, instead of a fixed reference (D-021). It matters when the teammates' sample is small.
- **Intervals for per-40 rates** (a Poisson model with a Gamma posterior), which needs the incomplete gamma function.
- **Finnish wording** for the bands, with the v0.2 EN+FI vocabulary.

Parked during P6:
- **A faster attempts-to-confidence** for league-wide runs (v0.2 priors, v0.3 validation studies). Its exact scan takes most of a full analysis (LEARNING_LOG P6).
- **`find_traps.py --pick TRAP=FILE`** for the hand-picked traps (steals-defense-missing-opp, rating-name-collision). It would write the fixture with the trap applied, such as the opponent rows dropped.

Parked during P7:
- **Finnish eval cases.** The skill answers in Finnish too (D-027), but v0.1's graders are written for English answers.
- **A local run on the verified real cases** (D-009 allows it on the maintainer's machine). It would be a private check that the synthetic cases behave like the real ones, with no published numbers.

## Considered and not planned

| Idea | Why not (for now) |
|---|---|
| A new composite "role player rating" | Unvalidated single numbers are the problem this project targets (D-007). |
| A numeric "box-score visibility index" | It would be an invented number that nobody can validate; qualitative levels are used instead. |
| An archetype classifier or role-fulfillment score in v0.1 | There is no validated reference population. Roles are declared and checked signal by signal (D-007). |
| An MCP server | It would duplicate the skill's scripts and add maintenance; the skill and the Claude Code plugin already cover distribution. |
| Usage-scaling predictions in v0.1 ("could he handle a bigger role?") | The literature is contested and selection bias is hard to handle. v0.1 only warns against linear extrapolation. |
| An open manual tracking ("hustle") schema | Not planned. |
| "Zero hallucination" claims | Numbers cannot be invented, but interpretations can still be wrong (D-005). |

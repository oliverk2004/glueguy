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

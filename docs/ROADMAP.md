# Roadmap

One phase at a time (`/phase <n>`). A phase is done when its done-criteria pass. Estimate for v0.1: 3–5 weeks.

**v0.1 = four signature features:**
- **S1** parameterized narrative (the model never types a number),
- **S2** honest uncertainty and computed wording,
- **S3** role-aware take checker,
- **S4** trap-case evals with and without the skill.

---

## P0 — Skeleton and privacy firewall
- [x] Repository skeleton: pyproject (stdlib runtime; dev and research extras), ruff, pytest, MIT license, `.gitattributes`
- [x] CI: tests and lint on Ubuntu/3.11 and Windows/3.14, provenance check, privacy scan
- [x] `CLAUDE.md`, `/phase` command, docs (SPEC, ROADMAP, DECISIONS, PROVENANCE, IDEAS, LEARNING_LOG)
- [x] Hooks for forbidden files, provenance headers and the denylist (content, file names, commit messages), with end-to-end tests
- [x] Repository public on GitHub, `DENYLIST` secret set
- [x] Data decision recorded (D-009), by the maintainer before P6: real data stays local (2026-11-30)

**Done when:** the hook blocks a denylisted term and a CSV without a provenance header, CI is green, and the repository is public.
→ **Status 2026-11-27:** done. The hook blocked both test cases in this repository, 31 tests pass, and CI is green on Ubuntu/3.11 and Windows/3.14 with the privacy scan active. The D-009 data decision is still open and is due before P6.

## P1 — Schema, IO, presets, validation
- [x] JSON as the canonical input; CSV with `row_type`; column aliases (3P / FG3M / 3PM; FIBA 2PM-A → FGM); the provenance comment line is skipped
- [x] League presets `nba`, `ncaa_m`, `ncaa_w`, `fiba`, each value cited
- [x] Accounting identities (row, column, minutes, cross-team); recomputation of supplied percentages
- [x] Privacy-minimal mode: one player row plus team and opponent totals
- [x] `tools/make_synthetic.py`: seeded box scores that satisfy every identity, with trap injection

**Done when:** every injected error yields exactly the right check ID and cell, and privacy-minimal input works.
→ **Status 2026-11-28:** done.
- There are 29 checks with IDs, and `analyze.py validate` exits 0 when the input is consistent, 2 when it is not and 1 when the file cannot be read.
- Every injection scenario yields exactly its expected check IDs and cells: 25 scenarios × 4 leagues × 3 seeds × JSON and CSV. Each row, column and cross-team identity also has a scenario in which it is the only finding.
- Privacy-minimal input validates, and the part-of-whole and cross-team checks run on it.
- The preset values cite the 2026 rulebooks.

## P2 — Metrics, pooling, rest-of-team
- [x] Metric registry (`MetricSpec`), capability matrix, `explain <id>`
- [x] v0.1 metrics (SPEC F3) with season pooling and rest-of-team references
- [x] Generated `references/metrics.md`; CI checks that it is fresh

**Done when:** every metric has a hand-computed test with its source, a test shows that pooled ≠ averaged, and the property tests pass.
→ **Status 2026-11-28:** done.
- The registry has 49 metrics, each with its formula, declared inputs and source. `analyze.py analyze` writes analysis.json, and `explain <id> [file]` shows a formula and the inputs it used.
- Every metric has a hand-computed test, and a test shows pooled ≠ averaged (3/11 against 0.6).
- The property tests pass: doubling changes no rate, the bounds hold, minutes-weighted shares average 20 %, and the rest of the team equals the teammates' rows.
- The B-Ref formulas were checked against the glossary on 2026-11-29 and all matched (D-016). PIR is deferred.

## P3 — Uncertainty and wording
- [x] `betainc` / `betaincinv`, Jeffreys intervals, probability above a reference, attempts-to-confidence, delta-method TS% interval
- [x] Probability-to-wording bands (recorded as a D-entry)

**Done when:** closed-form identities and frozen vectors pass, the TS% interval is within the Monte Carlo tolerance, and attempts-to-confidence is monotone.
→ **Status 2026-11-29:** done.
- The incomplete beta passes its closed forms, the DLMF identities and 1,690 frozen mpmath values (within 1e-11).
- Jeffreys intervals match the frozen values, and their exact coverage averages about 80 %, where the normal approximation falls to 59–75 %.
- The TS% and eFG% delta intervals agree with a seeded Monte Carlo oracle: the SE within 1 %, the ends within 5 % of the width for lines of 10 or more attempts.
- Attempts-to-confidence is monotone in the target, in the evidence and in makes, and once the target is reached it stays reached (D-021).
- Wording bands: D-020.
- Open: on tiny samples the flat prior is bold (D-023), which P4 and v0.2 address.

## P4 — Rules, roles, context questions
- [x] 9 rules in `rules.toml`; 5 declared roles in `roles.toml` with visibility levels and film checks; the `take` field; `elicit`
- [x] Meta-tests: each rule has a triggering and a non-triggering fixture, non-empty sources and valid metric IDs
- [ ] The maintainer has approved every interpretation and film-check text (`references/rules.md`; set `status = "approved"`)

**Done when:** the meta-tests pass and the maintainer has approved every interpretation and film-check text.
→ **Status 2026-11-29:** the meta-tests pass. The texts and thresholds (D-024 to D-026) are drafts awaiting the maintainer's approval.

## P5 — Render, SKILL.md, plugin
- [x] Placeholders, footnotes, receipt; the linter covers every error class (SPEC F6)
- [x] `SKILL.md` (~150 lines) and references; `plugin.json` and `marketplace.json`; zip build for claude.ai
- [ ] The plugin installs from the GitHub marketplace (after the merge to `main`)
- [ ] The zip works in claude.ai: CSV, screenshot and Finnish (maintainer's test)

**Done when:** the linter catches every error class, the plugin installs from the GitHub marketplace, and the zip works in claude.ai (CSV, screenshot, Finnish).
→ **Status 2026-11-29:** the linter catches all six error classes, and `claude plugin validate --strict` passes for the plugin and the marketplace. The zip runs from an extracted folder, also without `tomllib`. Still open: the install from GitHub and the claude.ai test.

## P6 — Real NBA cases
- [x] `research/fetch_nba.py` and `research/find_traps.py`, tested without the network (D-031, D-032)
- [x] D-009 recorded; a season fetched locally and searched (2025-26)
- [ ] The maintainer verifies the candidates → local fixtures with provenance headers (D-009: never committed)

**Done when:** every trap that uses real data has at least one verified case.
→ **Status 2026-11-30:** the 2025-26 regular season is fetched and searched on the maintainer's machine (D-009).
- All 26,651 player games of 582 players validate.
- Each of the five searched traps has candidates, and `data/raw/traps/VERIFY.md` lists the figures to check.
- The first run exposed a gap in `small_sample_rate`: a perfect 6/6 did not fire it. It is fixed, and the certainty ban now reaches `.prob` and `.more` (D-033).
- The two hand-picked traps stay synthetic (D-032, amended by the maintainer), so the criterion covers the five searched traps.
- The maintainer reviewed `VERIFY.md` quickly without comparing it to a source. The comparison with NBA.com's official numbers is now code (`research/verify_cases.py`, D-035), but stats.nba.com did not answer on 2026-11-30. Still open: run it again; P6 is done when every searched trap has a matching case.

## P7 — Evals and the v0.1 release
- [ ] 8–10 trap cases with maintainer-written expectations; billed runs with and without the skill (at least 2 runs)
- [ ] README results table, `docs/PATTERN.md` v1, tag `v0.1.0` and a GitHub release

**Done when:** the README numbers come from the report file, variance is reported, and the full-history privacy scan is clean.
→ **Status 2026-11-30:** started alongside P6's verification, by the maintainer's choice.
- Ten synthetic cases, one per trap, are generated by `tools/make_evals.py`, and each asserts that its trap is in the data. Tests keep them fresh, well-formed and fair to the baseline (D-034).
- The llm rubrics are Claude's drafts, waiting for the maintainer to rewrite them.
- The pilot (2026-12-01, two cases, on the maintainer's Pro plan) ran no agent. The runner refuses Bash without a sandbox, and Windows has none here. The suite needs macOS, or Linux with the sandbox backend.
- The pilot also showed that a rubric that only forbids passes an empty answer. Those drafts now ask for a real answer too (D-034).

**If behind schedule, cut in this order:** STL%/BLK%/per-100 → roles 5 → 3 → evals 10 → 6 → the Windows CI leg.

---

## v0.2 (Jan–Feb)
- Screenshot input with accounting identities as checksums: a single misread cell is localized as in a 2D parity check, and a correction is suggested, never applied automatically. Plus a vision benchmark (misread rate with and without the check loop).
- Empirical-Bayes shrinkage with priors estimated from real NBA data, including stabilization points.
- Dean Oliver's individual ORtg, implemented twice independently and cross-checked. PER is interpreted, never computed.
- Cross-model evals (does the skill lift a small model?), with cost per analysis.
- Audience modes (player / coach / scout) and the full EN+FI confidence vocabulary.
- A Pyodide demo on GitHub Pages (the deterministic part, no API key).

## v0.3 (spring)
- "RoleBench", but only with at least 30 cases and at least one outside annotator; cases published under CC-BY-4.0.
- Validation studies on real NBA data, published to Pages: shrinkage vs raw, PER vs usage, All-Defensive players with low STL% and BLK%.
- Per-game trend bands; cross-league per-100 comparisons with user-supplied league references.
- Data-driven archetypes, only if validation supports them; PyPI release.

## Moonshots
- Usage-scaling ranges, backtested.
- Play-by-play integration (assisted vs unassisted, on/off with uncertainty).
- An expert loop in which disagreements with the skill become new eval cases.

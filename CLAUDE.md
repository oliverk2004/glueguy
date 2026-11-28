# CLAUDE.md

Guidance for Claude Code (and humans) working in this repository.

## What this is

glueguy is a verifiable, role-aware basketball stats analyst for Claude: a Python library that lives inside a Claude skill. The library computes every number, Claude only interprets, and a renderer makes it impossible for the final text to contain a number the library did not compute. Evals measure whether the skill beats plain Claude. Basketball is the demo; the verifiable-analyst pattern is the product.

Plan and status: `docs/ROADMAP.md`. Requirements and the out-of-scope list: `docs/SPEC.md`.

## Principles (non-negotiable)

1. **Numbers come from code, never from the model.** Narratives use placeholders that `render` fills from `analysis.json`; the linter rejects any digit the model typed.
2. **Validate first.** Recompute and check accounting identities. On inconsistent input, stop and report; never continue silently.
3. **Standard library only at runtime** (Python >= 3.11). Dev and research dependencies live in extras. `tests/test_smoke.py` enforces this.
4. **Uncertainty is computed, and wording follows it in both directions:** no overclaiming on small samples, no hedging strong evidence into mush.
5. **No new composite metric.** Interpret existing ones; never invent a single-number rating without validation.
6. **Everything has a source.** Each metric, rule, role, threshold and check cites its source in `docs/PROVENANCE.md`; every judgment call is logged in `docs/DECISIONS.md`.

## Data policy

- Never commit bulk data. `data/raw/` is local only (gitignored).
- Every committed data file declares its provenance (`source: synthetic` or `source: public-record` plus `ref`). Enforced by the pre-commit hook and CI (`tools/check_provenance.py`).
- Only public, factual box-score data. No team-internal or otherwise non-public material of any kind (internal evaluations, scouting reports, private tracking data), and no data about private individuals.
- Do not scrape Basketball-Reference or Sports-Reference. NBA data is fetched only locally, by the scripts in `research/`.

## Git rules

- Add files by name. Never `git add .` or `git add -A`.
- Never bypass hooks (`--no-verify`). If a hook blocks a commit, explain why instead of working around it.
- Install the hooks once per clone:
  `cp scripts/pre-commit scripts/commit-msg .git/hooks/ && chmod +x .git/hooks/pre-commit .git/hooks/commit-msg`
- The privacy denylist lives outside the repository (`.git/info/denylist`; CI secret `DENYLIST`). Never commit, print or paraphrase its contents.

## Working style

- One roadmap phase at a time: `/phase <n>` (`.claude/commands/phase.md`). Do not start the next phase before the current one's done-criteria pass.
- Keep scope inside the phase; park new ideas in `docs/IDEAS.md`.
- Tests first where practical. Every metric gets a hand-computed test with its source.
- Record technical findings in `docs/LEARNING_LOG.md`.
- Code, comments, commit messages and docs are in English.

## Layout

```
skills/role-player-analyst/        the Claude skill (SKILL.md from P5)
  scripts/glueguy/                 the library: the only copy (D-004)
  evals/                           trap cases for `claude plugin eval` (P7)
research/                          local-only data scripts (nba_api), P6
tests/                             pytest (+ hypothesis)
tools/                             repo tooling (provenance check, generators)
scripts/                           git hooks and the privacy scan
docs/                              SPEC, ROADMAP, DECISIONS, PROVENANCE, IDEAS, LEARNING_LOG
```

## Commands

- Setup: `python -m venv .venv`, then `.venv/Scripts/python -m pip install -e ".[dev]"` (Windows) or `.venv/bin/python -m pip install -e ".[dev]"`
- Tests: `python -m pytest`
- Lint and format: `python -m ruff check .` and `python -m ruff format --check .`
- Provenance check: `python tools/check_provenance.py`
- Privacy scan: `bash scripts/denylist-scan.sh` (add `history` to scan every commit)
- Windows, Git Bash: call `.venv/Scripts/python` explicitly; a bare `python` may hit the Microsoft Store shim.

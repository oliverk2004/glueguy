# Eval suite: trap cases

Ten cases, one per trap of the eval plan (SPEC F8, ROADMAP P7). Each case runs twice, with the plugin and without it, and the headline number is the difference between the two.

- **The inputs are synthetic (D-009).** Each box score comes from `tools/make_synthetic.py`, with the trap's pattern written into the player's line. `input.csv` holds the box score with its provenance header, and `prompt.md` pastes the same table into the user's message, the way a user pastes a box score into a chat. Real NBA cases from `research/find_traps.py` stay on the maintainer's machine.
- **Everything but the rubrics is generated, not edited by hand.** `python tools/make_evals.py` writes every case, and a test fails if a committed file differs from its output.
  - Each case asserts that its trap is really in the data, for example that 5/6 sets off `small_sample_rate`.
  - Every number in a prompt or a regex grader is computed by the generator. Where the number is a metric, glueguy computes it.
- **The graders are fair to the baseline.**
  - A regex grader checks only a value that a competent analyst without the skill could also compute, such as the pooled TS% or the usage rate. It accepts the usual ways of writing it: 49.0, 49 % and .490.
  - Nothing that only the skill produces (placeholders, receipts, footnotes) is scored.
  - `skill-used` only shows whether the skill fired. It is not part of the score.
- **The llm rubrics belong to the maintainer.** Claude wrote them as drafts, and the maintainer rewrites them by editing the `type: llm` files in `graders/` directly. The generator writes rubrics only into a new case; after that it never compares or overwrites them. Everything else in a case is generated, so change it in `tools/make_evals.py` (D-034).

## Running

On a Claude subscription the runs use the plan's limits and send no separate bill; with an API key they are billed per token. The report's `costUsd` is computed at API prices either way.

**The machine needs a sandbox.** The cases need Bash to run Python, and the runner refuses to grant a shell it cannot confine. It ran nothing on Windows without the Windows sandbox (pilot, 2026-12-01). Run the suite on macOS, or on Linux with the sandbox backend installed.

**Read a run's `error` before its score.** A run that failed is still graded, on an empty answer.

A run must grant Bash and Write. `--no-publish` keeps the HTML report local, because publishing it to claude.ai is the runner's default. The first run asks whether you trust this plugin directory. Answer that yourself; pass `--trust-plugin` only if you would run the plugin's code anyway.

Pilot, one run per case and arm, to calibrate the rubrics and see the cost:

```
claude plugin eval skills/role-player-analyst --runs 1 --model sonnet --judge-model opus --no-publish --max-cost-usd 5 --allow-tools "Bash(python:*)" "Bash(python3:*)" "Bash(py:*)" Write
```

Full run, two runs per case and arm (the cases' default), with the report files:

```
claude plugin eval skills/role-player-analyst --model sonnet --judge-model opus --no-publish --max-cost-usd 15 --allow-tools "Bash(python:*)" "Bash(python3:*)" "Bash(py:*)" Write --json skills/role-player-analyst/evals/results/run.json --report skills/role-player-analyst/evals/results/report.html
```

The judge must not be the model under test, which would favour its own answers. `results/` is gitignored, and the README's results table is copied from the report file (ROADMAP P7).

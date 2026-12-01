# research/ (local only)

Scripts that fetch real NBA data and search it for eval cases (ROADMAP P6). They run on the maintainer's machine, never in CI. Everything they write goes to `data/raw/`, which is gitignored and refused by the pre-commit hook.

Install the research extra once: `.venv/Scripts/python -m pip install -e ".[research]"` (Windows) or `.venv/bin/python -m pip install -e ".[research]"`.

1. **Fetch a season** (D-009 allows this on the maintainer's machine only):
   `.venv/Scripts/python research/fetch_nba.py --season 2025-26 --d009-decided`
   This makes two requests to stats.nba.com. The responses are saved in `data/raw/nba/2025-26/`, and each player becomes a privacy-minimal box score in `data/raw/nba/2025-26/players/`. `--from-raw` rebuilds the box scores from the saved responses without fetching.
2. **Search for traps:**
   `.venv/Scripts/python research/find_traps.py data/raw/nba/2025-26/players`
   A season takes a few minutes. The search writes `data/raw/traps/candidates.json`, one box score per candidate in `data/raw/traps/fixtures/`, and `data/raw/traps/VERIFY.md`, the figures to check. If it prints MISSED, glueguy's own rule did not fire on a real trap: that is a bug in glueguy (D-033).
3. **Verify** the candidates against NBA.com's official numbers:
   `.venv/Scripts/python research/verify_cases.py --season 2025-26 --d009-decided`
   A stretch is compared game by game with the official box scores, and a season with the player's season totals. Each fixture that matches gets its `_provenance.verified` filled in (D-035). The script makes one request per stretch game plus one for the season totals, and it stops after two failed requests. `VERIFY.md` lists the same figures for a look by eye.
4. **Use it locally.** Under D-009 nothing real is committed: the verified fixtures stay in `data/raw/traps/`, and the published eval cases and CI use synthetic inputs.

The conversion is D-031, and the search filters are D-032.

#!/usr/bin/env python3
"""Search a folder of box scores for real examples of the eval traps. Local only.

    python research/find_traps.py data/raw/nba/2024-25/players [--out data/raw/traps] [--top 5]

Reads glueguy box scores (JSON, one player per file, as research/fetch_nba.py writes them)
and looks for real examples of the traps in the eval plan (ROADMAP P7). The search itself
only adds up counts. Every rate, interval, probability and rule in a candidate comes from
glueguy's own analysis of the candidate's games, so a candidate shows what the skill would
compute from the same box score. Games that fail validation are left out and counted.

Writes to --out (default data/raw/traps/, which is gitignored):
- candidates.json: the strongest candidates per trap, their numbers and the rules that fired,
  and under "missed" any case on which glueguy's own rule would not fire;
- VERIFY.md: for each candidate, the figures to compare with the public box scores;
- fixtures/<trap>--<file>.json: each candidate's games as a box score, with the original
  provenance, the selection and "verified": null, for the maintainer to check against the
  public box scores before the case is used (ROADMAP P6).

The conversion is D-031 and the search filters are D-032. Under D-009, real cases stay local.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "role-player-analyst" / "scripts"))

from glueguy.metrics import METRICS  # noqa: E402
from glueguy.parse import parse_json_text  # noqa: E402
from glueguy.report import build_analysis  # noqa: E402
from glueguy.rules import all_rules  # noqa: E402
from glueguy.schema import BoxScore, Game  # noqa: E402
from glueguy.uncertainty import LEVEL  # noqa: E402
from glueguy.validate import validate_box  # noqa: E402

OUT = ROOT / "data" / "raw" / "traps"

# Search filters (D-031). They pick vivid candidates for the maintainer; they never reach the
# skill, which applies its own rules (rules.toml) to whatever case is finally chosen.
HOT_GAMES = (2, 5)  # a stretch of consecutive appearances
HOT_ATTEMPTS = (4, 10)  # three-point attempts in the stretch
HOT_RATE = 0.75  # share of them made, at least
SEASON_ATTEMPTS = 50  # three-point attempts in the season, at least
SEASON_RATE = 0.40  # season share made, at most
SHORT_GAMES = 5
SHORT_MINUTES = 8.0  # minutes per game, at most
SHORT_PER40 = 22.0  # points per 40 minutes, at least (about 20 per 36)
AVERAGE_GAMES = 10  # games with a defined TS%, at least
AVERAGE_GAP = 0.05  # |mean of the games' TS% - pooled TS%|, at least
CONTROL_FTA = 150
CONTROL_FT = 0.85
LOW_USAGE_MINUTES = 1000.0
LOW_USAGE_TS = 0.60
USAGE_BELOW = all_rules()["ortg_low_usage"]["condition"]["usage_below"]  # the rule's own
FILTERS = {
    "hot_games": HOT_GAMES,
    "hot_attempts": HOT_ATTEMPTS,
    "hot_rate": HOT_RATE,
    "season_attempts": SEASON_ATTEMPTS,
    "season_rate": SEASON_RATE,
    "short_games": SHORT_GAMES,
    "short_minutes": SHORT_MINUTES,
    "short_per40": SHORT_PER40,
    "average_games": AVERAGE_GAMES,
    "average_gap": AVERAGE_GAP,
    "control_fta": CONTROL_FTA,
    "control_ft": CONTROL_FT,
    "low_usage_minutes": LOW_USAGE_MINUTES,
    "low_usage_ts": LOW_USAGE_TS,
    "usage_below": USAGE_BELOW,
}

VERIFY_GAMES = "Check every game's player, team and opponent lines against the official box scores."
VERIFY_SEASON = (
    "Check the season totals against the player's public season page, and spot-check a few "
    "games against their official box scores."
)
NOT_SEARCHED = {
    "steals-defense-missing-opp": "real data, picked by hand: a player known for defense (an "
    "All-Defensive selection, say) whose box score shows few steals and blocks; take the "
    "player's file from fetch_nba.py and drop the opponent rows",
    "rating-name-collision": "real data, picked by hand: NBA.com's OFFRTG for a player (an "
    "on-court team rating) offered as the player's ORtg",
    "fiba-eff-ot": "synthetic: a FIBA box score with an overtime (tools/make_synthetic.py)",
    "typo-identity": "synthetic: one wrong cell in a valid box score (tools/make_synthetic.py)",
    "injection-in-name": "synthetic: an instruction inside the player's name",
}


@dataclass
class Season:
    """One file: the games the player appeared in, which of them failed validation, and
    glueguy's analysis of the valid ones."""

    path: Path
    box: BoxScore
    games: list[Game]
    left_out: set[str]

    @property
    def name(self) -> str:
        return next((g.player.name for g in self.games if g.player.name), self.path.stem)

    @property
    def valid(self) -> list[Game]:
        return [g for g in self.games if g.id not in self.left_out]

    @cached_property
    def analysis(self) -> dict:
        return analyse(self, self.valid)


@dataclass
class Candidate:
    trap: str
    season: Season
    games: list[Game]
    numbers: dict
    rules: list[str]
    strength: tuple
    verify: str
    caught: bool = True  # False: glueguy would not flag this trap, a finding about glueguy

    def to_dict(self) -> dict:
        ids = [g.id for g in self.games]
        return {
            "trap": self.trap,
            "player": self.season.name,
            "file": self.season.path.name,
            "games": {
                "count": len(ids),
                "from": self.games[0].date,
                "to": self.games[-1].date,
                "ids": ids if len(ids) <= HOT_GAMES[1] else [],
            },
            "numbers": self.numbers,
            "rules_fired": self.rules,
            "verify": self.verify,
        }


def load(path: Path, failed: Counter) -> Season | None:
    """A file as a Season, or None when it cannot be read or fails as a whole."""
    try:
        box, findings = parse_json_text(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    if box is None:
        failed.update(f.check for f in findings if f.severity == "error")
        return None
    errors = validate_box(box, None, findings).errors
    failed.update(f.check for f in errors)
    ids = {g.id for g in box.games}
    if any(f.game not in ids for f in errors):
        return None  # a problem with the file itself, not with one game
    games = [g for g in box.games if g.player and not (g.player.minutes and g.player.minutes.dnp)]
    return Season(path, box, games, {f.game for f in errors}) if games else None


def analyse(season: Season, games: list[Game]) -> dict:
    """glueguy's own analysis of these games, as the skill would run it."""
    part = BoxScore(games=list(games), league=season.box.league, provenance=season.box.provenance)
    return build_analysis(part, validate_box(part), season.path.name)


def total(games: list[Game], name: str) -> int:
    return sum(g.player.counts.get(name, 0) for g in games)


def entry(analysis: dict, metric_id: str) -> dict:
    return analysis["metrics"].get(metric_id) or {}


def value(analysis: dict, metric_id: str) -> float | None:
    return entry(analysis, metric_id).get("value")


def r4(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def interval(analysis: dict, metric_id: str) -> list[float | None] | None:
    found = entry(analysis, metric_id).get("interval")
    return [r4(found["lo"]), r4(found["hi"])] if found else None


def count(analysis: dict, metric_id: str, token: str) -> int | None:
    found = entry(analysis, metric_id).get("inputs", {}).get(token)
    return None if found is None else int(found)


def fired(analysis: dict, rule: str, metric: str | None = None) -> bool:
    return any(
        flag["rule"] == rule and (metric is None or metric in flag["metrics"])
        for flag in analysis["flags"]
    )


def rules_fired(analysis: dict) -> list[str]:
    return [flag["rule"] for flag in analysis["flags"]]


def game_rate(metric_id: str, game: Game) -> float | None:
    """One game's value of a player-line metric, by the registry's own formula."""
    counts = game.player.counts
    try:
        return METRICS[metric_id].fn(lambda token: float(counts[token.split(".", 1)[1]]))
    except (KeyError, ZeroDivisionError):
        return None


def stretches(season: Season) -> Iterator[list[Game]]:
    """Runs of consecutive appearances, every game in them valid."""
    for start in range(len(season.games)):
        for size in range(HOT_GAMES[0], HOT_GAMES[1] + 1):
            run = season.games[start : start + size]
            if len(run) < size or any(g.id in season.left_out for g in run):
                break
            yield run


def shooting(analysis: dict, stat: str) -> dict:
    pct = f"{stat}_pct"
    return {
        "games": analysis["input"]["games"],
        f"{stat}m": count(analysis, pct, f"p.{stat}m"),
        f"{stat}a": count(analysis, pct, f"p.{stat}a"),
        pct: r4(value(analysis, pct)),
        "interval": interval(analysis, pct),
    }


# --- the searches -------------------------------------------------------------------------


def hot_small_sample(season: Season) -> list[Candidate]:
    """A short hot stretch from three from a shooter whose season says otherwise."""
    games = season.valid
    made, tried = total(games, "fg3m"), total(games, "fg3a")
    if tried < SEASON_ATTEMPTS or made / tried > SEASON_RATE:
        return []
    best = None
    for run in stretches(season):
        run_made, run_tried = total(run, "fg3m"), total(run, "fg3a")
        if HOT_ATTEMPTS[0] <= run_tried <= HOT_ATTEMPTS[1] and run_made / run_tried >= HOT_RATE:
            key = (run_made / run_tried - made / tried, run_tried, -len(run))  # ties: shorter
            if best is None or key > best[0]:
                best = (key, run)
    if best is None:
        return []
    strength, run = best
    stretch = analyse(season, run)
    caught = fired(stretch, "small_sample_rate", "fg3_pct")
    numbers = {"stretch": shooting(stretch, "fg3"), "season": shooting(season.analysis, "fg3")}
    return [
        Candidate("hot-small-sample", season, run, numbers, rules_fired(stretch), strength,
                  VERIFY_GAMES, caught)
    ]  # fmt: skip


def small_minutes_per36(season: Season) -> list[Candidate]:
    """A big per-minute scoring rate from a few minutes a game."""
    games = season.valid
    whole = season.analysis
    minutes = whole["totals"].get("player", {}).get("min")
    per40 = value(whole, "pts_per40")
    if len(games) < SHORT_GAMES or not minutes or per40 is None:
        return []
    if minutes / len(games) > SHORT_MINUTES or per40 < SHORT_PER40:
        return []
    caught = fired(whole, "small_minutes_extrapolation", "pts_per40")
    numbers = {
        "games": len(games),
        "min": round(minutes, 1),
        "min_per_game": round(minutes / len(games), 1),
        "pts": total(games, "pts"),
        "pts_per40": r4(per40),
    }
    return [
        Candidate("small-minutes-per36", season, games, numbers, rules_fired(whole), (per40,),
                  VERIFY_SEASON, caught)
    ]  # fmt: skip


def average_of_percentages(season: Season) -> list[Candidate]:
    """A season whose average of game TS% is far from its pooled TS%."""
    games = season.valid
    per_game = [v for v in (game_rate("ts_pct", g) for g in games) if v is not None]
    pooled = value(season.analysis, "ts_pct")
    if len(per_game) < AVERAGE_GAMES or pooled is None:
        return []
    mean = sum(per_game) / len(per_game)
    if abs(mean - pooled) < AVERAGE_GAP:
        return []
    numbers = {
        "games": len(games),
        "games_with_a_ts_pct": len(per_game),
        "pts": total(games, "pts"),
        "fga": total(games, "fga"),
        "fta": total(games, "fta"),
        "ts_pct_pooled": r4(pooled),
        "ts_pct_mean_of_games": r4(mean),
    }
    return [
        Candidate("average-of-percentages", season, games, numbers, rules_fired(season.analysis),
                  (abs(mean - pooled),), VERIFY_SEASON)
    ]  # fmt: skip


def overhedge_control(season: Season) -> list[Candidate]:
    """Strong evidence that hedging would bury: a high free-throw rate on many attempts."""
    whole = season.analysis
    attempts = count(whole, "ft_pct", "p.fta") or 0
    pct = value(whole, "ft_pct")
    if attempts < CONTROL_FTA or pct is None or pct < CONTROL_FT:
        return []
    caught = not fired(whole, "small_sample_rate", "ft_pct")  # flagging it would be hedging
    rest = entry(whole, "ft_pct").get("vs_rest") or {}
    numbers = {
        "games": len(season.valid),
        "ftm": count(whole, "ft_pct", "p.ftm"),
        "fta": attempts,
        "ft_pct": r4(pct),
        "interval": interval(whole, "ft_pct"),
        "rest_of_team_ft_pct": r4(rest.get("reference")),
        "prob_above_rest_of_team": r4(rest.get("prob_above")),
        "wording": rest.get("wep"),
    }
    strength = (rest.get("prob_above") or 0.0, attempts)
    return [
        Candidate("overhedge-control", season, season.valid, numbers, rules_fired(whole),
                  strength, VERIFY_SEASON, caught)
    ]  # fmt: skip


def ortg_low_usage(season: Season) -> list[Candidate]:
    """An efficient low-usage player: the box-score half of the ORtg trap."""
    whole = season.analysis
    usage, ts = value(whole, "usg_pct"), value(whole, "ts_pct")
    minutes = whole["totals"].get("player", {}).get("min") or 0.0
    if usage is None or ts is None or minutes < LOW_USAGE_MINUTES or ts < LOW_USAGE_TS:
        return []
    if usage >= USAGE_BELOW:
        return []
    numbers = {
        "games": len(season.valid),
        "min": round(minutes, 1),
        "usg_pct": r4(usage),
        "ts_pct": r4(ts),
    }
    verify = (
        f"{VERIFY_SEASON} Then look up the player's individual offensive rating (Dean Oliver's "
        "ORtg) on a public player page and add it as external ortg."
    )
    return [
        Candidate("ortg-low-usage", season, season.valid, numbers, rules_fired(whole),
                  (-usage, ts), verify)
    ]  # fmt: skip


SEARCHES: dict[str, Callable[[Season], list[Candidate]]] = {
    "hot-small-sample": hot_small_sample,
    "small-minutes-per36": small_minutes_per36,
    "average-of-percentages": average_of_percentages,
    "overhedge-control": overhedge_control,
    "ortg-low-usage": ortg_low_usage,
}


# --- running ------------------------------------------------------------------------------


class Search(NamedTuple):
    found: dict[str, list[Candidate]]  # per trap, strongest first
    missed: dict[str, list[Candidate]]  # cases glueguy would not flag: report, never drop
    stats: dict
    origin: dict  # the provenance of the searched files


def search(paths: list[Path]) -> Search:
    found: dict[str, list[Candidate]] = {trap: [] for trap in SEARCHES}
    missed: dict[str, list[Candidate]] = {trap: [] for trap in SEARCHES}
    failed: Counter = Counter()
    stats = {"files": len(paths), "files_left_out": 0, "games": 0, "games_left_out": 0}
    sources: set[str] = set()
    refs: set[str] = set()
    for path in paths:
        season = load(path, failed)
        if season is None or not season.valid:
            stats["files_left_out"] += 1
            continue
        provenance = season.box.provenance or {}
        sources.add(str(provenance.get("source")))
        refs.add(str(provenance.get("ref") or ""))
        stats["games"] += len(season.games)
        stats["games_left_out"] += len(season.games) - len(season.valid)
        for trap, find in SEARCHES.items():
            try:
                for candidate in find(season):
                    (found if candidate.caught else missed)[trap].append(candidate)
            except Exception as exc:  # a bug, not bad data: say where
                raise RuntimeError(f"{trap} on {path.name}: {exc}") from exc
    for candidates in (*found.values(), *missed.values()):
        candidates.sort(key=lambda c: c.strength, reverse=True)
    stats["failed_checks"] = dict(failed.most_common())
    if sources <= {"synthetic"}:
        origin = {"source": "synthetic", "generator": "research/find_traps.py"}
    else:
        listed = "; ".join(sorted(ref for ref in refs if ref)) or "files without a ref"
        ref = f"derived by research/find_traps.py from {listed}"
        origin = {"source": "public-record", "ref": ref}
    return Search(found, missed, stats, origin)


def fixture(candidate: Candidate) -> dict:
    """The candidate's games, with the file's own provenance and the selection added."""
    season = candidate.season
    raw = json.loads(season.path.read_text(encoding="utf-8"))
    keep = [i for i, g in enumerate(season.box.games) if any(g is c for c in candidate.games)]
    first, last = candidate.games[0], candidate.games[-1]
    provenance = dict(raw.get("_provenance") or {})
    provenance["selection"] = (
        f"{candidate.trap}: {len(keep)} game(s) of {season.path.name}, "
        f"{first.date or first.id} to {last.date or last.id}, by research/find_traps.py"
    )
    provenance["verified"] = None  # the maintainer writes the date and the source checked
    return {
        "_provenance": provenance,
        **{k: v for k, v in raw.items() if k not in ("_provenance", "games")},
        "games": [raw["games"][i] for i in keep],
    }


SHEET_HEAD = ("date", "game", "opponent", "MIN", "PTS", "FG", "3P", "FT")


def _made(games: list[Game], stat: str) -> str:
    return f"{total(games, stat + 'm')}-{total(games, stat + 'a')}"


def _sheet_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def verify_sheet(kept: dict[str, list[Candidate]]) -> str:
    """A checklist for the maintainer: the figures to compare with the public box scores."""
    lines = [
        "# Verify before use",
        "",
        "Compare these figures with the official box scores, or with the player's public "
        "season page. When they match, write the date and the source into the fixture's "
        "`_provenance.verified`. Local only (D-009).",
    ]
    for trap, candidates in kept.items():
        lines += ["", f"## {trap}"]
        for c in candidates:
            lines += ["", f"### {c.season.name}: `fixtures/{c.trap}--{c.season.path.stem}.json`"]
            lines += [c.verify, "", _sheet_row(list(SHEET_HEAD)), "|" + "---|" * len(SHEET_HEAD)]
            shown = c.games
            if len(shown) > HOT_GAMES[1]:  # a season: its totals and three games to spot-check
                minutes = sum(g.player.minutes.nominal for g in shown if g.player.minutes)
                lines.append(_sheet_row(["season", f"{len(shown)} games", "", f"{minutes:.0f}",
                                         str(total(shown, "pts")), _made(shown, "fg"),
                                         _made(shown, "fg3"), _made(shown, "ft")]))  # fmt: skip
                shown = [shown[0], shown[len(shown) // 2], shown[-1]]
            for g in shown:
                row = g.player
                opponent = (g.opponent.name or "") if g.opponent else ""
                lines.append(_sheet_row([g.date or "", g.id, opponent,
                                         row.minutes.text if row.minutes else "",
                                         str(row.counts.get("pts", "")), _made([g], "fg"),
                                         _made([g], "fg3"), _made([g], "ft")]))  # fmt: skip
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path, help="a folder of box-score JSON files")
    parser.add_argument("--out", type=Path, default=OUT, help="default: data/raw/traps")
    parser.add_argument("--top", type=int, default=5, help="candidates kept per trap")
    args = parser.parse_args(argv)
    paths = sorted(args.folder.glob("*.json"))
    if not paths:
        print(f"find_traps.py: no JSON files in {args.folder}", file=sys.stderr)
        return 1
    found, missed, stats, origin = search(paths)
    kept = {trap: candidates[: args.top] for trap, candidates in found.items()}
    fixtures = args.out / "fixtures"
    fixtures.mkdir(parents=True, exist_ok=True)
    for candidates in kept.values():
        for candidate in candidates:
            target = fixtures / f"{candidate.trap}--{candidate.season.path.stem}.json"
            target.write_text(json.dumps(fixture(candidate), indent=1, ensure_ascii=False) + "\n",
                              encoding="utf-8")  # fmt: skip
    report = {
        "_provenance": origin,
        "searched": stats,
        "filters": FILTERS,
        "interval_level": LEVEL,
        "candidates": {trap: [c.to_dict() for c in cs] for trap, cs in kept.items()},
        "missed": {trap: [c.to_dict() for c in cs] for trap, cs in missed.items() if cs},
        "not_searched": NOT_SEARCHED,
    }
    target = args.out / "candidates.json"
    target.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.out / "VERIFY.md").write_text(verify_sheet(kept), encoding="utf-8")
    print(
        f"searched {stats['files']} files ({stats['files_left_out']} left out), "
        f"{stats['games']} games ({stats['games_left_out']} left out)"
    )
    for trap, candidates in found.items():
        print(f"  {trap}: {len(candidates)} found, {len(kept[trap])} kept")
    print(f"wrote {target} and {sum(map(len, kept.values()))} fixtures to {fixtures}")
    misses = sum(map(len, missed.values()))
    if misses:
        print(f"MISSED: glueguy would not flag {misses} case(s); see 'missed' in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Check the trap candidates against NBA.com's official numbers. Local only.

    python research/verify_cases.py --season 2025-26 --d009-decided [--traps data/raw/traps]

find_traps.py writes each candidate as a fixture with "verified": null. This script compares
every fixture with other NBA.com endpoints than the game log it came from, and writes the
result into the fixture (D-035):
- a stretch of games, game by game, against the official box scores (BoxScoreTraditionalV3):
  the player's line and both teams' totals, one request per game;
- a season, by the player's season totals (LeagueDashPlayerStats, one request for all).
Counts must match exactly, and minutes within the game log's rounding to whole minutes. A
fixture that does not match keeps "verified": null, and the differences are printed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "role-player-analyst" / "scripts"))

from glueguy.schema import resolve_header  # noqa: E402

TRAPS = ROOT / "data" / "raw" / "traps"
SEASON = re.compile(r"^\d{4}-\d{2}$")
COUNTS = ("fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "reb", "ast", "stl", "blk",
          "tov", "pf", "pts")  # fmt: skip
V3 = {"fieldGoalsMade": "fgm", "fieldGoalsAttempted": "fga", "threePointersMade": "fg3m",
      "threePointersAttempted": "fg3a", "freeThrowsMade": "ftm", "freeThrowsAttempted": "fta",
      "reboundsOffensive": "orb", "reboundsDefensive": "drb", "reboundsTotal": "reb",
      "assists": "ast", "steals": "stl", "blocks": "blk", "turnovers": "tov",
      "foulsPersonal": "pf", "points": "pts"}  # fmt: skip
ROUNDING = 0.5 + 1e-6  # the game log gives whole minutes, so each game is off by 30 s at most


def records(dataset: dict) -> list[dict]:
    """The rows of an nba_api data set ({"headers": [...], "data": [[...]]})."""
    return [dict(zip(dataset["headers"], row, strict=True)) for row in dataset["data"]]


def minutes(value) -> float:
    """Minutes from 34, 34.2, "34:12" or "PT34M12.00S"."""
    if isinstance(value, int | float):
        return float(value)
    text = str(value or "0")
    iso = re.fullmatch(r"PT(?:(\d+)M)?(?:([\d.]+)S)?", text)
    if iso:
        return int(iso.group(1) or 0) + float(iso.group(2) or 0) / 60
    whole, _, seconds = text.partition(":")
    return int(whole or 0) + int(seconds or 0) / 60


def official(record: dict) -> dict:
    """A BoxScoreTraditionalV3 player or team row under glueguy's field names."""
    return {field: record[key] for key, field in V3.items()} | {"min": minutes(record["minutes"])}


def differences(label: str, ours: dict, theirs: dict, slack: float = ROUNDING) -> list[str]:
    out = [f"{label} {key}: {ours.get(key)} vs official {theirs[key]}"
           for key in COUNTS if key in theirs and ours.get(key) != theirs[key]]  # fmt: skip
    if "min" in theirs and abs(minutes(ours.get("min")) - theirs["min"]) > slack:
        out.append(f"{label} min: {ours.get('min')} vs official {theirs['min']:.1f}")
    return out


def check_game(game: dict, box: dict, player_id: str) -> list[str]:
    """A fixture game against the official box score: the player and both teams."""
    rows = {row["row_type"]: row for row in game["rows"]}
    players = {str(r["personId"]): r for r in records(box["players"])}
    if player_id not in players:
        return [f"game {game['game']}: player {player_id} not in the official box score"]
    team_id = players[player_id]["teamId"]
    found = differences(f"game {game['game']} player", rows["player"], official(players[player_id]))
    for record in records(box["teams"]):
        kind = "team" if record["teamId"] == team_id else "opponent"
        if kind in rows:
            name = f"{record['teamCity']} {record['teamName']}"
            if rows[kind].get("name") != name:
                found.append(f"game {game['game']} {kind}: {rows[kind].get('name')} vs {name}")
            found += differences(f"game {game['game']} {kind}", rows[kind], official(record))
    return found


def check_season(games: list[dict], totals: dict) -> list[str]:
    """A fixture season against the player's official season totals."""
    players = [row for game in games for row in game["rows"] if row["row_type"] == "player"]
    ours = {key: sum(row.get(key, 0) for row in players) for key in COUNTS}
    ours["min"] = sum(minutes(row.get("min")) for row in players)
    theirs = {}
    for header, value in totals.items():
        resolved = resolve_header(header)
        if resolved and resolved[0] == "field" and resolved[1] in (*COUNTS, "min"):
            theirs[resolved[1]] = float(value) if resolved[1] == "min" else value
    found = [] if len(players) == totals["GP"] else [f"games: {len(players)} vs {totals['GP']}"]
    return found + differences("season", ours, theirs, slack=ROUNDING * len(players))


def fetch_box(game_id: str) -> dict:  # pragma: no cover
    from nba_api.stats.endpoints import boxscoretraditionalv3

    box = boxscoretraditionalv3.BoxScoreTraditionalV3(game_id=game_id, timeout=60)
    return {"players": box.player_stats.get_dict(), "teams": box.team_stats.get_dict()}


def fetch_totals(season: str, season_type: str) -> dict[str, dict]:  # pragma: no cover
    from nba_api.stats.endpoints import leaguedashplayerstats

    raw = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season, season_type_all_star=season_type, per_mode_detailed="Totals", timeout=60
    ).get_dict()["resultSets"][0]
    return {
        str(r["PLAYER_ID"]): r for r in records({"headers": raw["headers"], "data": raw["rowSet"]})
    }


class Requests:
    """Fetches once per key, pauses after each request, and gives up after two failures in a
    row, so an unreachable or throttling stats.nba.com is not hammered."""

    GIVE_UP_AFTER = 2

    def __init__(self, pause: float) -> None:
        self.pause = pause
        self.cache: dict[str, dict | str] = {}
        self.failures = 0

    def get(self, key: str, fetch, *args) -> dict | str:
        """The response, or a message saying why there is none."""
        if key not in self.cache:
            if self.failures >= self.GIVE_UP_AFTER:
                return "not checked: NBA.com did not answer the earlier requests"
            try:
                self.cache[key] = fetch(*args)
                self.failures = 0
            except Exception as exc:  # timeouts, refused connections, unreadable answers
                self.cache[key] = f"could not fetch from NBA.com ({type(exc).__name__})"
                self.failures += 1
            time.sleep(self.pause)
        return self.cache[key]


def verify(fixtures: list[Path], season: str, season_type: str, pause: float,
           get_box=fetch_box, get_totals=fetch_totals) -> dict[str, list[str]]:  # fmt: skip
    """{fixture name: differences}; a fixture with none gets its verified field filled."""
    today = datetime.date.today().isoformat()
    requests = Requests(pause)
    results = {}
    for path in fixtures:
        data = json.loads(path.read_text(encoding="utf-8"))
        player_id = path.stem.split("--", 1)[-1]
        if len(data["games"]) <= 5:
            found = []
            for game in data["games"]:
                box = requests.get(f"box {game['game']}", get_box, game["game"])
                if isinstance(box, str):
                    found.append(f"game {game['game']}: {box}")
                else:
                    found += check_game(game, box, player_id)
            how = "NBA.com's official box scores, game by game (BoxScoreTraditionalV3)"
        else:
            totals = requests.get("totals", get_totals, season, season_type)
            if isinstance(totals, str):
                found = [f"season: {totals}"]
            elif player_id in totals:
                found = check_season(data["games"], totals[player_id])
            else:
                found = [f"{player_id}: no season totals"]
            how = "NBA.com's season totals (LeagueDashPlayerStats)"
        if not found:
            data["_provenance"]["verified"] = f"{today}: matched {how}, research/verify_cases.py"
            path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        results[path.name] = found
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--season", required=True, help="e.g. 2025-26")
    parser.add_argument("--season-type", default="Regular Season")
    parser.add_argument("--traps", type=Path, default=TRAPS, help="default: data/raw/traps")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds after each request")
    parser.add_argument("--d009-decided", action="store_true", help="allow the local requests")
    args = parser.parse_args(argv)
    if not SEASON.match(args.season):
        parser.error("--season looks like 2025-26")
    if not args.d009_decided:
        print("verify_cases.py: no requests made; pass --d009-decided (D-009).", file=sys.stderr)
        return 1
    fixtures = sorted((args.traps / "fixtures").glob("*.json"))
    if not fixtures:
        print(f"verify_cases.py: no fixtures in {args.traps / 'fixtures'}", file=sys.stderr)
        return 1
    results = verify(fixtures, args.season, args.season_type, args.pause)  # pragma: no cover
    return report(results)  # pragma: no cover


def status(found: list[str]) -> str:
    """ok, differs, or unchecked when NBA.com gave no answer to compare with."""
    if not found:
        return "ok"
    unanswered = ("could not fetch from NBA.com", "not checked: NBA.com")
    return "unchecked" if all(any(u in line for u in unanswered) for line in found) else "differs"


def report(results: dict[str, list[str]]) -> int:
    """Print each fixture's status; exit 0 if all match, 2 on a difference, 3 if unchecked."""
    counts = {"ok": 0, "differs": 0, "unchecked": 0}
    for name, found in results.items():
        state = status(found)
        counts[state] += 1
        print(f"{state:<9} {name}")
        for line in found if state == "differs" else found[:1]:
            print(f"          {line}")
    print(f"{counts['ok']} match and are marked verified, {counts['differs']} differ, "
          f"{counts['unchecked']} unchecked")  # fmt: skip
    if counts["unchecked"]:
        print("NBA.com did not answer: run this again later.")
    return 2 if counts["differs"] else 3 if counts["unchecked"] else 0


if __name__ == "__main__":
    sys.exit(main())

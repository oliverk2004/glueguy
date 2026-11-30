#!/usr/bin/env python3
"""Fetch one NBA season's game logs and turn them into glueguy box scores. Local only.

    python research/fetch_nba.py --season 2024-25 --d009-decided   fetch, then convert
    python research/fetch_nba.py --season 2024-25 --from-raw       convert the saved responses

The fetch makes two requests to stats.nba.com through nba_api's LeagueGameLog endpoint, one
for player rows and one for team rows, and saves both responses unchanged under
data/raw/nba/<season>/. That folder is gitignored and refused by the pre-commit hook.

Each player becomes one privacy-minimal box score for the season: the player's row plus the
team's and the opponent's totals for every game the player appeared in. The counts are kept
under glueguy's field names; supplied percentages are left out, because glueguy recomputes
them from the counts.

The fetch refuses to run until the maintainer has recorded the data decision D-009
(docs/DECISIONS.md) and passes --d009-decided. Bulk data is never committed (CLAUDE.md).
The fetch needs the research extra: pip install -e ".[research]".
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "role-player-analyst" / "scripts"))

from glueguy.parse import FORMAT_ID  # noqa: E402
from glueguy.schema import COUNT_FIELDS, SIGNED_FIELDS, resolve_header  # noqa: E402

RAW = ROOT / "data" / "raw" / "nba"
SEASON = re.compile(r"^\d{4}-\d{2}$")
REF = "NBA.com stats (stats.nba.com), nba_api LeagueGameLog, {season} {season_type}"
STAT_FIELDS = frozenset((*COUNT_FIELDS, *SIGNED_FIELDS, "min"))
RAW_FILES = {"P": "league_gamelog_players.json", "T": "league_gamelog_teams.json"}
# The fields every log must map to. The 2025-26 response matched nba_api's declared columns
# (2026-11-30); if the endpoint renames one, the conversion stops here instead of the field
# quietly dropping out of every box score.
REQUIRED = ("min", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "ast", "stl",
            "blk", "tov", "pf", "pts")  # fmt: skip


def table(raw: dict) -> list[dict]:
    """The rows of a stats.nba.com response ({"resultSets": [{"headers", "rowSet"}]})."""
    result = raw["resultSets"][0]
    return [dict(zip(result["headers"], row, strict=True)) for row in result["rowSet"]]


def unmapped(raw: dict) -> list[str]:
    """The required fields that no column of this response maps to."""
    headers = raw["resultSets"][0]["headers"]
    mapped = {found[1] for found in map(resolve_header, headers) if found}
    return [name for name in REQUIRED if name not in mapped]


def stats(record: dict) -> dict:
    """The counts and minutes of one log row, under glueguy's field names.

    Columns glueguy does not read (SEASON_ID, MATCHUP, WL, FANTASY_PTS, ...) and the supplied
    percentages are dropped; an empty cell stays out rather than becoming zero.
    """
    out = {}
    for header, value in record.items():
        resolved = resolve_header(header)
        if resolved and resolved[0] == "field" and resolved[1] in STAT_FIELDS and value is not None:
            out[resolved[1]] = value
    return out


def to_boxes(
    player_log: dict, team_log: dict, season: str, season_type: str = "Regular Season"
) -> dict[str, dict]:
    """One box score per player, keyed by PLAYER_ID, with games in date order."""
    sides: dict[str, list[dict]] = {}
    for record in table(team_log):
        sides.setdefault(str(record["GAME_ID"]), []).append(record)
    ref = REF.format(season=season, season_type=season_type)
    boxes: dict[str, dict] = {}
    for record in sorted(table(player_log), key=lambda r: (str(r["GAME_DATE"]), str(r["GAME_ID"]))):
        game_id = str(record["GAME_ID"])
        teams = sides.get(game_id, [])
        team = [t for t in teams if t["TEAM_ID"] == record["TEAM_ID"]]
        opponent = [t for t in teams if t["TEAM_ID"] != record["TEAM_ID"]]
        rows = [{"row_type": "player", "name": record["PLAYER_NAME"], **stats(record)}]
        if len(team) == 1:
            rows.append({"row_type": "team", "name": team[0]["TEAM_NAME"], **stats(team[0])})
        if len(opponent) == 1:
            rows.append(
                {"row_type": "opponent", "name": opponent[0]["TEAM_NAME"], **stats(opponent[0])}
            )
        box = boxes.setdefault(
            str(record["PLAYER_ID"]),
            {
                "_provenance": {"source": "public-record", "ref": ref},
                "format": FORMAT_ID,
                "league": "nba",
                "games": [],
            },
        )
        box["games"].append({"game": game_id, "date": str(record["GAME_DATE"]), "rows": rows})
    return boxes


def fetch(season: str, season_type: str, pause: float) -> dict[str, dict]:  # pragma: no cover
    """The only function that touches the network: two requests, a pause after each."""
    from nba_api.stats.endpoints import leaguegamelog

    logs = {}
    for who in RAW_FILES:
        endpoint = leaguegamelog.LeagueGameLog(
            season=season,
            season_type_all_star=season_type,
            player_or_team_abbreviation=who,
            timeout=60,
        )
        logs[who] = endpoint.get_dict()
        time.sleep(pause)
    return logs


def write_boxes(folder: Path, boxes: dict[str, dict]) -> Path:
    players = folder / "players"
    players.mkdir(parents=True, exist_ok=True)
    for player_id, box in boxes.items():
        text = json.dumps(box, indent=1, ensure_ascii=False) + "\n"
        (players / f"{player_id}.json").write_text(text, encoding="utf-8")
    return players


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--season", required=True, help="e.g. 2024-25")
    parser.add_argument(
        "--season-type", default="Regular Season", choices=["Regular Season", "Playoffs"]
    )
    parser.add_argument("--pause", type=float, default=3.0, help="seconds after each request")
    parser.add_argument("--out", type=Path, default=RAW, help="default: data/raw/nba (gitignored)")
    parser.add_argument("--from-raw", action="store_true", help="convert saved responses, no fetch")
    parser.add_argument(
        "--d009-decided",
        action="store_true",
        help="confirm that D-009 is recorded and allows this local fetch",
    )
    args = parser.parse_args(argv)
    if not SEASON.match(args.season):
        parser.error("--season looks like 2024-25")
    slug = args.season if args.season_type == "Regular Season" else f"{args.season}-playoffs"
    folder = args.out / slug
    if args.from_raw:
        try:
            logs = {
                who: json.loads((folder / name).read_text(encoding="utf-8"))
                for who, name in RAW_FILES.items()
            }
        except (OSError, json.JSONDecodeError) as exc:
            print(f"fetch_nba.py: cannot read the responses in {folder}: {exc}", file=sys.stderr)
            return 1
    elif not args.d009_decided:
        print(
            "fetch_nba.py: nothing fetched. Record the data decision D-009 in "
            "docs/DECISIONS.md first, then pass --d009-decided.",
            file=sys.stderr,
        )
        return 1
    else:
        logs = fetch(args.season, args.season_type, args.pause)  # pragma: no cover
        folder.mkdir(parents=True, exist_ok=True)  # pragma: no cover
        for who, name in RAW_FILES.items():  # pragma: no cover
            (folder / name).write_text(json.dumps(logs[who]), encoding="utf-8")
    for who, log in logs.items():
        missing = unmapped(log)
        if missing:
            print(
                f"fetch_nba.py: the {who} log has no column for {', '.join(missing)}; the "
                "endpoint may have changed. Nothing converted.",
                file=sys.stderr,
            )
            return 1
    boxes = to_boxes(logs["P"], logs["T"], args.season, args.season_type)
    players = write_boxes(folder, boxes)
    print(f"wrote {len(boxes)} player box scores to {players}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

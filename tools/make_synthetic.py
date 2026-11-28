#!/usr/bin/env python3
"""Seeded synthetic box scores that satisfy every accounting identity, and trap injection.

    python tools/make_synthetic.py --seed 7 --league ncaa_m --games 3 --mode minimal -o box.csv
    python tools/make_synthetic.py --seed 7 --league fiba --inject row.pts -o trap.json
    python tools/make_synthetic.py --list-scenarios

Modes: full (every teammate's row, and a TEAM line in NCAA and FIBA), minimal
(player + team + opponent totals) and player (the player's row only).

The identities hold by construction, not by luck: rebounds are drawn from missed
shots, steals from the opponent's turnovers, blocks from the opponent's missed
field goals, assists from teammates' field goals, and the players' +/- add up to
five times the margin.

`--inject <scenario>` builds a box score that breaks exactly one thing and prints
the findings validation must report (check ID, game, cells) to stderr. Isolating
scenarios are named after the check they trigger and compensate every other cell,
so that check is the only finding. The typo.* scenarios change a single cell and
expect both the row and the column identity to point at it.

Every file written here declares `source: synthetic` (docs/PROVENANCE.md).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "role-player-analyst" / "scripts"))

from glueguy.leagues import League, all_leagues, get_league  # noqa: E402
from glueguy.parse import FORMAT_ID  # noqa: E402

MODES = ("full", "minimal", "player")
PLAYER_NAME = "Player A"
LINE_FIELDS = ("fgm", "fga", "fg3m", "fg3a", "fg2m", "fg2a", "ftm", "fta", "orb", "drb", "reb",
               "ast", "stl", "blk", "tov", "pf", "pts")  # fmt: skip
CSV_COLUMNS = ("row_type", "game", "overtimes", "name", "min", *LINE_FIELDS, "plus_minus",
               "fg_pct", "fg3_pct", "fg2_pct", "ft_pct")  # fmt: skip
PCT_SOURCES = {"fg_pct": ("fgm", "fga"), "fg3_pct": ("fg3m", "fg3a"),
               "fg2_pct": ("fg2m", "fg2a"), "ft_pct": ("ftm", "fta")}  # fmt: skip

Expected = set[tuple[str, str, frozenset[tuple[str, str]]]]


@dataclass(frozen=True)
class Options:
    pcts: bool = False  # supplied percentages, to be recomputed
    pct_style: str = "percent"  # "percent" (45.5) or "fraction" (.455)
    split: bool = False  # 2P columns as in FIBA box scores
    drop_fg_totals: bool = False  # with split: FGM/FGA left out, as some FIBA sheets do
    team_line: bool | None = None  # TEAM line; default: NCAA and FIBA yes, NBA no
    overtimes: int | None = None  # None: 15 % of games get one overtime


# --- drawing numbers ----------------------------------------------------------------------


def _binomial(rng: random.Random, n: int, p: float) -> int:
    return sum(rng.random() < p for _ in range(n))


def _distribute(
    rng: random.Random, total: int, weights: list[float], caps: list[int] | None = None
) -> list[int]:
    """Hand out `total` units one at a time, weighted, never above a cap."""
    out = [0] * len(weights)
    for _ in range(total):
        eligible = [i for i in range(len(weights)) if caps is None or out[i] < caps[i]]
        out[rng.choices(eligible, weights=[weights[i] for i in eligible])[0]] += 1
    return out


def _split_seconds(rng: random.Random, total: int, cap: int, n: int) -> list[int]:
    """Playing time: n players, `total` seconds, nobody above `cap` (the game length)."""
    weights = sorted((rng.uniform(0.55, 0.9) for _ in range(5)), reverse=True)
    weights += [rng.uniform(0.08, 0.45) for _ in range(n - 5)]
    share, free, left = [0.0] * n, list(range(n)), float(total)
    while free:
        wsum = sum(weights[i] for i in free)
        over = [i for i in free if left * weights[i] / wsum > cap]
        if not over:
            for i in free:
                share[i] = left * weights[i] / wsum
            break
        for i in over:
            share[i], left = float(cap), left - cap
            free.remove(i)
    seconds = [int(s) for s in share]
    order = sorted(range(n), key=lambda i: share[i] - seconds[i], reverse=True)
    deficit = total - sum(seconds)
    while deficit:
        for i in order:
            if deficit and seconds[i] < cap:
                seconds[i] += 1
                deficit -= 1
    return seconds


def _shooting(rng: random.Random, minutes: float, foul_limit: int, featured: bool) -> dict:
    fga = int(minutes * rng.uniform(0.15, 0.55))
    fta = int(minutes * rng.uniform(0.0, 0.22))
    if featured:  # the analysed player: makes room for every injection scenario
        fga, fta = max(fga, 5), max(fta, 2)
    fg3a = _binomial(rng, fga, rng.uniform(0.1, 0.55))
    if featured:
        fg3a = min(max(fg3a, 1), fga - 2)
    fg2a = fga - fg3a
    fg3m = _binomial(rng, fg3a, rng.uniform(0.25, 0.45))
    fg2m = _binomial(rng, fg2a, rng.uniform(0.4, 0.62))
    ftm = _binomial(rng, fta, rng.uniform(0.6, 0.9))
    if featured:
        fg3m, fg2m, ftm = max(fg3m, 1), max(fg2m, 1), max(ftm, 1)
    return {
        "fgm": fg2m + fg3m, "fga": fga, "fg3m": fg3m, "fg3a": fg3a, "fg2m": fg2m, "fg2a": fg2a,
        "ftm": ftm, "fta": fta, "orb": 0, "drb": 0, "ast": 0, "stl": 0, "blk": 0,
        "tov": max(int(minutes * rng.uniform(0.0, 0.09)), 1 if featured else 0),
        "pf": min(foul_limit, int(minutes * rng.uniform(0.0, 0.14))),
    }  # fmt: skip


@dataclass
class _Side:
    """One team in one game, before it is written out as rows."""

    names: list[str]
    seconds: list[int]
    lines: list[dict]
    featured: int  # index of the analysed player, or -1
    team_line: dict = field(default_factory=lambda: {"orb": 0, "drb": 0, "tov": 0})

    def total(self, name: str) -> int:
        return sum(line[name] for line in self.lines) + self.team_line.get(name, 0)


def _make_side(
    rng: random.Random, league: League, game_seconds: int, featured: bool, team_line: bool
) -> _Side:
    n = rng.randint(8, 11)
    seconds = _split_seconds(rng, league.players_on_court * game_seconds, game_seconds, n)
    star = rng.randint(4, n - 1) if featured else -1  # a bench or role player
    lines = [
        _shooting(rng, s / 60, league.foul_limit, featured=i == star) for i, s in enumerate(seconds)
    ]
    names = [PLAYER_NAME if i == star else f"Teammate {i + 1:02d}" for i in range(n)]
    side = _Side(names, seconds, lines, star)
    if team_line:
        side.team_line["tov"] = rng.randint(0, 2)
    if side.total("tov") < 2:  # the opponent's steals need turnovers to come from
        side.lines[0]["tov"] += 2
    return side


def _rebounds(rng: random.Random, shooter: _Side, defender: _Side, team_line: bool) -> None:
    """Every rebound follows a missed shot; some misses end as dead balls."""
    misses = (shooter.total("fga") - shooter.total("fgm")) + (
        shooter.total("fta") - shooter.total("ftm")
    )
    live = misses - min(misses, rng.randint(0, 3))
    offensive = _binomial(rng, live, rng.uniform(0.2, 0.32))
    for side, key, count in ((shooter, "orb", offensive), (defender, "drb", live - offensive)):
        if team_line:  # team rebounds, e.g. a miss that goes out of bounds
            to_team = min(count, rng.randint(0, 2))
            side.team_line[key] += to_team
            count -= to_team
        shares = _distribute(rng, count, [float(s) for s in side.seconds])
        for line, share in zip(side.lines, shares, strict=True):
            line[key] += share


def _defence_and_passing(rng: random.Random, side: _Side, opponent: _Side) -> None:
    weights = [float(s) for s in side.seconds]
    steals = max(1, _binomial(rng, opponent.total("tov"), 0.5))
    blocks = _binomial(rng, opponent.total("fga") - opponent.total("fgm"), 0.08)
    for key, count in (("stl", steals), ("blk", blocks)):
        for line, share in zip(side.lines, _distribute(rng, count, weights), strict=True):
            line[key] += share
    fgm = side.total("fgm")
    caps = [fgm - line["fgm"] for line in side.lines]  # no assist on one's own basket
    assists = _binomial(rng, fgm, 0.6)
    if side.featured >= 0 and caps[side.featured] > 0:
        side.lines[side.featured]["ast"] = 1
        assists = max(assists - 1, 0)
        caps[side.featured] -= 1
    for line, share in zip(side.lines, _distribute(rng, assists, weights, caps), strict=True):
        line["ast"] += share


def _finish_lines(side: _Side) -> None:
    for line in side.lines:
        line["reb"] = line["orb"] + line["drb"]
        line["pts"] = 2 * line["fgm"] + line["fg3m"] + line["ftm"]


def _totals(side: _Side) -> dict:
    totals = {name: side.total(name) for name in LINE_FIELDS if name not in ("reb", "pts")}
    totals["reb"] = totals["orb"] + totals["drb"]
    totals["pts"] = 2 * totals["fgm"] + totals["fg3m"] + totals["ftm"]
    return totals


def _plus_minus(rng: random.Random, side: _Side, margin: int, game_seconds: int) -> list[int]:
    values = [round(margin * s / game_seconds + rng.uniform(-6, 6)) for s in side.seconds]
    busiest = max(range(len(values)), key=side.seconds.__getitem__)
    values[busiest] += 5 * margin - sum(values)
    return values


def _mmss(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _pct(made: int, attempted: int, style: str) -> str:
    if attempted == 0:
        return ""
    if style == "fraction":
        return f"{made / attempted:.3f}".removeprefix("0")
    return f"{100 * made / attempted:.1f}"


def _row(row_type: str, name: str, line: dict, seconds: int | None, opts: Options) -> dict:
    row: dict = {"row_type": row_type, "name": name}
    if seconds is not None:
        row["min"] = _mmss(seconds)
    for key in LINE_FIELDS:
        if key in line:
            row[key] = line[key]
    if not opts.split:
        row.pop("fg2m", None)
        row.pop("fg2a", None)
    elif opts.drop_fg_totals:
        row.pop("fgm", None)
        row.pop("fga", None)
    if opts.pcts and row_type != "unassigned":
        for pct, (made, attempted) in PCT_SOURCES.items():
            if pct == "fg2_pct" and not opts.split:
                continue
            row[pct] = _pct(line[made], line[attempted], opts.pct_style)
    return row


def make_game(rng: random.Random, league: League, game_id: str, mode: str, opts: Options) -> dict:
    overtimes = opts.overtimes if opts.overtimes is not None else int(rng.random() < 0.15)
    game_seconds = 60 * league.game_minutes(overtimes=overtimes)
    team_line = opts.team_line if opts.team_line is not None else league.id != "nba"
    team = _make_side(rng, league, game_seconds, featured=True, team_line=team_line)
    opponent = _make_side(rng, league, game_seconds, featured=False, team_line=team_line)
    for shooter, defender in ((team, opponent), (opponent, team)):
        _rebounds(rng, shooter, defender, team_line)
    for side, other in ((team, opponent), (opponent, team)):
        _defence_and_passing(rng, side, other)
        _finish_lines(side)
    team_totals, opponent_totals = _totals(team), _totals(opponent)
    margin = team_totals["pts"] - opponent_totals["pts"]
    plus_minus = _plus_minus(rng, team, margin, game_seconds)

    rows = []
    for i, (name, line) in enumerate(zip(team.names, team.lines, strict=True)):
        if i == team.featured or mode == "full":
            row = _row(
                "player" if i == team.featured else "roster", name, line, team.seconds[i], opts
            )
            row["plus_minus"] = plus_minus[i]
            rows.append(row)
    rows.sort(key=lambda r: r["row_type"] != "player")
    if mode == "full" and team_line:
        line = dict(team.team_line)
        line["reb"] = line["orb"] + line["drb"]
        rows.append({"row_type": "unassigned", "name": "TEAM", **line})
    if mode != "player":
        total_seconds = league.players_on_court * game_seconds
        rows.append(_row("team", "Team A", team_totals, total_seconds, opts))
        rows.append(_row("opponent", "Team B", opponent_totals, total_seconds, opts))
    return {"game": game_id, "overtimes": overtimes, "rows": rows}


def make_box(
    seed: int = 0, league: str = "nba", games: int = 1, mode: str = "full", **options
) -> dict:
    """A box score in the canonical JSON form (a dict), reproducible from the seed."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    opts = Options(**options)
    preset = get_league(league)
    rng = random.Random(f"{seed}:{preset.id}:{mode}")
    return {
        "_provenance": {
            "source": "synthetic",
            "generator": "tools/make_synthetic.py",
            "seed": seed,
        },
        "format": FORMAT_ID,
        "league": preset.id,
        "games": [make_game(rng, preset, str(i + 1), mode, opts) for i in range(games)],
    }


# --- output -------------------------------------------------------------------------------


def to_json(box: dict) -> str:
    return json.dumps(box, indent=2) + "\n"


def to_csv(box: dict) -> str:
    """The same box score as CSV: provenance and league on comment lines, one row per line."""
    rows = []
    for game in box["games"]:
        for row in game["rows"]:
            rows.append({"game": game["game"], "overtimes": game.get("overtimes"), **row})
    extra = sorted({key for row in rows for key in row} - set(CSV_COLUMNS))
    columns = [c for c in CSV_COLUMNS if any(c in row for row in rows)] + extra
    out = io.StringIO()
    out.write("# source: synthetic\n")
    out.write(f"# league: {box['league']}\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else row.get(c) for c in columns])
    return out.getvalue()


# --- trap injection -----------------------------------------------------------------------


def _rows(box: dict, row_type: str, game: int = 0) -> list[dict]:
    return [row for row in box["games"][game]["rows"] if row["row_type"] == row_type]


def _one(box: dict, row_type: str) -> dict:
    return _rows(box, row_type)[0]


def _cells(*pairs: tuple[str, str]) -> frozenset[tuple[str, str]]:
    return frozenset(pairs)


def _expect(check: str, *pairs: tuple[str, str]) -> Expected:
    return {(check, "1", _cells(*pairs))}


def _player(*columns: str) -> list[tuple[str, str]]:
    return [("player", c) for c in columns]


def _seconds(text: str) -> int:
    minutes, seconds = text.split(":")
    return 60 * int(minutes) + int(seconds)


def _game_minutes(box: dict) -> int:
    league = get_league(box["league"])
    return league.game_minutes(overtimes=box["games"][0]["overtimes"])


@dataclass(frozen=True)
class Scenario:
    name: str
    mode: str
    apply: Callable[[dict], Expected]
    description: str
    options: dict = field(default_factory=dict)


def _row_pts(box: dict) -> Expected:
    _one(box, "player")["pts"] += 1
    return _expect("row.pts", *_player("pts", "fgm", "fg3m", "ftm"))


def _row_reb(box: dict) -> Expected:
    _one(box, "player")["reb"] += 1
    return _expect("row.reb", *_player("reb", "orb", "drb"))


def _row_made_le_attempts(box: dict) -> Expected:
    player = _one(box, "player")
    player["fta"] = player["ftm"] - 1
    return _expect("row.made_le_attempts", *_player("ftm", "fta"))


def _row_fg3_le_fg(box: dict) -> Expected:
    player = _one(box, "player")
    player["fgm"] = player["fg3m"] - 1
    player["pts"] = 2 * player["fgm"] + player["fg3m"] + player["ftm"]
    return _expect("row.fg3_le_fg", *_player("fg3m", "fgm"))


def _row_fg_split(box: dict) -> Expected:
    _one(box, "player")["fg2m"] -= 1
    return _expect("row.fg_split", *_player("fgm", "fg2m", "fg3m"))


def _row_pct(box: dict) -> Expected:
    player = _one(box, "player")
    rate = player["fgm"] / player["fga"]
    player["fg_pct"] = f"{100 * (rate - 0.1 if rate > 0.5 else rate + 0.1):.1f}"
    return _expect("row.pct", *_player("fg_pct", "fgm", "fga"))


def _row_min_le_game(box: dict) -> Expected:
    _one(box, "player")["min"] = _mmss(60 * (_game_minutes(box) + 1))
    return _expect("row.min_le_game", *_player("min"))


def _row_pf_le_limit(box: dict) -> Expected:
    limit = get_league(box["league"]).foul_limit
    team = _one(box, "team")
    _one(box, "player")["pf"] = limit + 1
    team["pf"] = max(team["pf"], limit + 1)
    return _expect("row.pf_le_limit", *_player("pf"))


def _row_nonnegative(box: dict) -> Expected:
    _one(box, "player")["blk"] = -1
    return _expect("row.nonnegative", *_player("blk"))


def _row_ast_le_fgm(box: dict) -> Expected:
    team = _one(box, "team")
    team["ast"] = team["fgm"] + 1
    return _expect("row.ast_le_fgm", ("team", "ast"), ("team", "fgm"))


def _col_part_le_whole(box: dict) -> Expected:
    _one(box, "player")["tov"] = _one(box, "team")["tov"] + 1
    return _expect("col.part_le_whole", ("player", "tov"), ("team", "tov"))


def _col_sum(box: dict) -> Expected:
    _rows(box, "roster")[0]["tov"] += 1
    return _expect("col.sum", ("team", "tov"))


def _col_minutes(box: dict) -> Expected:
    _one(box, "team")["min"] = _mmss(60 * (5 * _game_minutes(box) - 5))
    return _expect("col.minutes", ("team", "min"))


def _col_plus_minus(box: dict) -> Expected:
    _rows(box, "roster")[0]["plus_minus"] += 1
    return _expect("col.plus_minus", ("rows", "plus_minus"), ("team", "pts"), ("opponent", "pts"))


def _col_ast_le_teammate_fgm(box: dict) -> Expected:
    player, team = _one(box, "player"), _one(box, "team")
    player["ast"] = team["fgm"] - player["fgm"] + 1
    team["ast"] = max(team["ast"], player["ast"])
    return _expect("col.ast_le_teammate_fgm", ("player", "ast"), ("player", "fgm"), ("team", "fgm"))


def _cross_stl(box: dict) -> Expected:
    _one(box, "opponent")["tov"] = _one(box, "team")["stl"] - 1
    return _expect("cross.stl_le_opp_tov", ("team", "stl"), ("opponent", "tov"))


def _cross_blk(box: dict) -> Expected:
    opponent = _one(box, "opponent")
    _one(box, "team")["blk"] = opponent["fga"] - opponent["fgm"] + 1
    return _expect(
        "cross.blk_le_opp_missed_fga", ("team", "blk"), ("opponent", "fga"), ("opponent", "fgm")
    )


def _cross_reb(box: dict) -> Expected:
    team, opponent = _one(box, "team"), _one(box, "opponent")
    misses = (team["fga"] - team["fgm"]) + (team["fta"] - team["ftm"])
    extra = misses - (team["orb"] + opponent["drb"]) + 1
    team["orb"] += extra
    team["reb"] += extra
    cells = [("team", c) for c in ("orb", "fga", "fgm", "fta", "ftm")] + [("opponent", "drb")]
    return _expect("cross.reb_le_misses", *cells)


def _schema_value(box: dict) -> Expected:
    _one(box, "player")["fgm"] = "4.5"
    return _expect("schema.value", ("player", "fgm"))


def _schema_row_type(box: dict) -> Expected:
    box["games"][0]["rows"].append({"row_type": "bench", "name": "Extra", "pts": 2})
    return _expect("schema.row_type", ("unknown", "row_type"))


def _schema_duplicate_row(box: dict) -> Expected:
    box["games"][0]["rows"].append(dict(_one(box, "team")))
    return _expect("schema.duplicate_row", ("team", "row_type"))


def _schema_unknown_field(box: dict) -> Expected:
    _one(box, "player")["fouls_drawn"] = 3
    return _expect("schema.unknown_field", ("player", "fouls_drawn"))


def _schema_game_field(box: dict) -> Expected:
    # On the last row, so that in CSV the earlier rows set the value and this one conflicts.
    _one(box, "opponent")["overtimes"] = box["games"][0]["overtimes"] + 1
    return _expect("schema.game_field", ("opponent", "overtimes"))


def _typo_pts(box: dict) -> Expected:
    _one(box, "player")["pts"] += 1
    return _expect("row.pts", *_player("pts", "fgm", "fg3m", "ftm")) | _expect(
        "col.sum", ("team", "pts")
    )


def _typo_fg3a(box: dict) -> Expected:
    _one(box, "player")["fg3a"] += 1
    return _expect("col.sum", ("team", "fg3a"))


SCENARIOS: dict[str, Scenario] = {
    s.name: s
    for s in [
        Scenario("row.pts", "minimal", _row_pts, "the player's PTS is one too high"),
        Scenario("row.reb", "minimal", _row_reb, "the player's REB is one too high"),
        Scenario("row.made_le_attempts", "minimal", _row_made_le_attempts, "FTA below FTM"),
        Scenario("row.fg3_le_fg", "minimal", _row_fg3_le_fg, "FGM below 3PM, PTS consistent"),
        Scenario("row.fg_split", "minimal", _row_fg_split, "2PM one short", {"split": True}),
        Scenario("row.pct", "minimal", _row_pct, "FG% off by 10 points", {"pcts": True}),
        Scenario("row.min_le_game", "minimal", _row_min_le_game, "a minute over the game length"),
        Scenario("row.pf_le_limit", "minimal", _row_pf_le_limit, "one foul over the limit"),
        Scenario("row.nonnegative", "minimal", _row_nonnegative, "a negative BLK"),
        Scenario("row.ast_le_fgm", "minimal", _row_ast_le_fgm, "team AST above team FGM"),
        Scenario("col.sum", "full", _col_sum, "a teammate's TOV is one too high"),
        Scenario("col.part_le_whole", "minimal", _col_part_le_whole, "player TOV above team"),
        Scenario("col.minutes", "minimal", _col_minutes, "team minutes one player-minute short"),
        Scenario("col.plus_minus", "full", _col_plus_minus, "a teammate's +/- off by one"),
        Scenario(
            "col.ast_le_teammate_fgm",
            "minimal",
            _col_ast_le_teammate_fgm,
            "AST above teammates' FGM",
        ),
        Scenario("cross.stl_le_opp_tov", "full", _cross_stl, "opponent TOV below team STL"),
        Scenario("cross.blk_le_opp_missed_fga", "minimal", _cross_blk, "BLK above opp. misses"),
        Scenario("cross.reb_le_misses", "minimal", _cross_reb, "more rebounds than missed shots"),
        Scenario("schema.value", "minimal", _schema_value, "a per-game average in FGM"),
        Scenario("schema.row_type", "minimal", _schema_row_type, "an extra row of unknown type"),
        Scenario("schema.duplicate_row", "minimal", _schema_duplicate_row, "the team row twice"),
        Scenario("schema.unknown_field", "minimal", _schema_unknown_field, "an unknown column"),
        Scenario("schema.game_field", "minimal", _schema_game_field, "overtimes disagree"),
        Scenario("typo.pts", "full", _typo_pts, "one PTS typo in a full box: row and column"),
        Scenario("typo.fg3a", "full", _typo_fg3a, "one 3PA typo: only the column sum sees it"),
    ]
}


def scenario_box(name: str, seed: int = 0, league: str = "nba", **options) -> tuple[dict, Expected]:
    """Build the scenario's box score and return it with the findings validation must report."""
    scenario = SCENARIOS[name]
    box = make_box(seed, league, 1, scenario.mode, **{**options, **scenario.options})
    return box, scenario.apply(box)


# --- command line -------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--league", default="nba", choices=sorted(all_leagues()))
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--mode", default="full", choices=MODES)
    parser.add_argument("--pcts", action="store_true", help="add FG%%, 3P%% and FT%% columns")
    parser.add_argument("--split", action="store_true", help="add 2PM/2PA columns (FIBA style)")
    parser.add_argument("--inject", metavar="SCENARIO", help="build a trap box score")
    parser.add_argument("--format", choices=("json", "csv"), help="default: from -o, else json")
    parser.add_argument("-o", "--output", type=Path, help="file to write (default: stdout)")
    parser.add_argument("--list-scenarios", action="store_true")
    args = parser.parse_args(argv)

    if args.list_scenarios:
        for scenario in SCENARIOS.values():
            print(f"{scenario.name:30} {scenario.mode:8} {scenario.description}")
        return 0
    options = {"pcts": args.pcts, "split": args.split}
    if args.inject:
        if args.inject not in SCENARIOS:
            parser.error(f"unknown scenario {args.inject!r} (see --list-scenarios)")
        box, expected = scenario_box(args.inject, args.seed, args.league, **options)
        listed = [
            {"check": check, "game": game, "cells": sorted(map(list, cells))}
            for check, game, cells in sorted(expected, key=str)
        ]
        print(json.dumps({"expected_findings": listed}, indent=2), file=sys.stderr)
    else:
        box = make_box(args.seed, args.league, args.games, args.mode, **options)
    fmt = args.format or ("csv" if args.output and args.output.suffix == ".csv" else "json")
    text = to_csv(box) if fmt == "csv" else to_json(box)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

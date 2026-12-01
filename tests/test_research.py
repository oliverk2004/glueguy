"""research/fetch_nba.py and research/find_traps.py, without the network (P6).

The game logs here are made up in the shape of nba_api's LeagueGameLog responses: the
headers are the endpoint's, the players and numbers are invented for the tests.
"""

import ast
import datetime
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from glueguy.parse import parse_json_text
from glueguy.validate import validate_box

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look the module up while the class is built
    spec.loader.exec_module(module)
    return module


fetch_nba = _load("fetch_nba", ROOT / "research" / "fetch_nba.py")
find_traps = _load("find_traps", ROOT / "research" / "find_traps.py")
verify_cases = _load("verify_cases", ROOT / "research" / "verify_cases.py")
cp = _load("check_provenance", ROOT / "tools" / "check_provenance.py")

P_HEADERS = [
    "SEASON_ID", "PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION", "TEAM_NAME",
    "GAME_ID", "GAME_DATE", "MATCHUP", "WL", "MIN", "FGM", "FGA", "FG_PCT", "FG3M", "FG3A",
    "FG3_PCT", "FTM", "FTA", "FT_PCT", "OREB", "DREB", "REB", "AST", "STL", "BLK", "TOV", "PF",
    "PTS", "PLUS_MINUS", "FANTASY_PTS", "VIDEO_AVAILABLE",
]  # fmt: skip
T_HEADERS = [h for h in P_HEADERS if h not in ("PLAYER_ID", "PLAYER_NAME", "FANTASY_PTS")]

# Two team lines that satisfy every identity: 2 * 40 + 12 + 18 = 110, 2 * 39 + 11 + 16 = 105.
TEAM = {"MIN": 240, "FGM": 40, "FGA": 88, "FG3M": 12, "FG3A": 34, "FTM": 18, "FTA": 23,
        "OREB": 10, "DREB": 33, "REB": 43, "AST": 25, "STL": 8, "BLK": 5, "TOV": 13, "PF": 19,
        "PTS": 110, "PLUS_MINUS": 5}  # fmt: skip
OPPONENT = {"MIN": 240, "FGM": 39, "FGA": 87, "FG3M": 11, "FG3A": 33, "FTM": 16, "FTA": 21,
            "OREB": 9, "DREB": 34, "REB": 43, "AST": 24, "STL": 7, "BLK": 4, "TOV": 14, "PF": 21,
            "PTS": 105, "PLUS_MINUS": -5}  # fmt: skip
START = datetime.date(2024, 10, 22)


def line(fgm=0, fga=0, fg3m=0, fg3a=0, ftm=0, fta=0, minutes=20, tov=0) -> dict:
    """A player's game as LeagueGameLog writes it, percentages and extra columns included."""
    return {
        "MIN": minutes, "FGM": fgm, "FGA": fga, "FG3M": fg3m, "FG3A": fg3a, "FTM": ftm,
        "FTA": fta, "OREB": 1, "DREB": 2, "REB": 3, "AST": 1, "STL": 0, "BLK": 0, "TOV": tov,
        "PF": 2, "PTS": 2 * fgm + fg3m + ftm, "PLUS_MINUS": 0,
        "FG_PCT": round(fgm / fga, 3) if fga else None,
        "FG3_PCT": round(fg3m / fg3a, 3) if fg3a else None,
        "FT_PCT": round(ftm / fta, 3) if fta else None,
        "FANTASY_PTS": 99.9, "VIDEO_AVAILABLE": 1,
    }  # fmt: skip


def game_id(i: int) -> str:
    return f"00224{i:05d}"


def logs(players: dict[str, list[dict]]) -> tuple[dict, dict]:
    """LeagueGameLog responses (P and T) for players who all play for team 1 in games 1..n."""
    player_rows, games = [], set()
    for number, (name, lines) in enumerate(players.items(), start=1):
        for i, played in enumerate(lines, start=1):
            games.add(i)
            record = {
                "SEASON_ID": "22024", "PLAYER_ID": 100 + number, "PLAYER_NAME": name,
                "TEAM_ID": 1, "TEAM_ABBREVIATION": "AAA", "TEAM_NAME": "Team A",
                "GAME_ID": game_id(i), "GAME_DATE": str(START + datetime.timedelta(days=2 * i)),
                "MATCHUP": "AAA vs. BBB", "WL": "W", **played,
            }  # fmt: skip
            player_rows.append([record.get(h) for h in P_HEADERS])
    team_rows = []
    for i in sorted(games):
        for team_id, name, totals in ((1, "Team A", TEAM), (2, "Team B", OPPONENT)):
            record = {
                "SEASON_ID": "22024", "TEAM_ID": team_id, "TEAM_ABBREVIATION": name[-1] * 3,
                "TEAM_NAME": name, "GAME_ID": game_id(i),
                "GAME_DATE": str(START + datetime.timedelta(days=2 * i)), "MATCHUP": "",
                "WL": "W" if team_id == 1 else "L", "FG_PCT": 0.45, "FG3_PCT": 0.35,
                "FT_PCT": 0.78, "VIDEO_AVAILABLE": 1, **totals,
            }  # fmt: skip
            team_rows.append([record.get(h) for h in T_HEADERS])
    return response(P_HEADERS, player_rows), response(T_HEADERS, team_rows)


def response(headers: list[str], rows: list[list]) -> dict:
    return {"resultSets": [{"name": "LeagueGameLog", "headers": headers, "rowSet": rows}]}


# One season per trap, each built to set off its own search and no other, and a plain one.
HOT = [line(2, 6, 1, 4)] * 12 + [line(4, 5, 2, 2), line(3, 4, 1, 1), line(4, 6, 2, 3)]
HOT += [line(2, 6, 1, 4)] * 12  # 5/6 from three in games 13-15, 29/102 for the season
SHORT = [line(1, 2, 0, 0, 1, 2, minutes=5)] * 10  # 30 points in 50 minutes
SPREAD = [line(1, 1, 1, 1), line(2, 10)] * 6  # TS% 1.5 and 0.2 by game, 42 / 132 pooled
FREE = [line(3, 7, 0, 0, 6, 6, minutes=30)] * 20 + [line(3, 7, 0, 0, 5, 6, minutes=30)] * 10
QUIET = [line(3, 4, 0, 0, 2, 2, minutes=34, tov=1)] * 30  # few shots, made efficiently
PLAIN = [line(5, 11, 1, 3, 2, 3, minutes=30, tov=2)] * 20
SEASONS = {
    "Hot Stretch": HOT,
    "Short Minutes": SHORT,
    "Spread Games": SPREAD,
    "Free Throws": FREE,
    "Quiet Usage": QUIET,
    "Plain Player": PLAIN,
}
EXPECTED = {
    "hot-small-sample": "Hot Stretch",
    "small-minutes-per36": "Short Minutes",
    "average-of-percentages": "Spread Games",
    "overhedge-control": "Free Throws",
    "ortg-low-usage": "Quiet Usage",
}


@pytest.fixture(scope="module")
def boxes() -> dict[str, dict]:
    player_log, team_log = logs(SEASONS)
    return fetch_nba.to_boxes(player_log, team_log, "2024-25")


@pytest.fixture(scope="module")
def searched(boxes, tmp_path_factory):
    folder = tmp_path_factory.mktemp("players")
    for player_id, box in boxes.items():
        (folder / f"{player_id}.json").write_text(json.dumps(box), encoding="utf-8")
    return find_traps.search(sorted(folder.glob("*.json")))


def _by_name(boxes: dict[str, dict]) -> dict[str, dict]:
    return {box["games"][0]["rows"][0]["name"]: box for box in boxes.values()}


# --- fetch_nba ----------------------------------------------------------------------------


def test_every_logged_stat_maps_and_the_rest_is_dropped():
    record = {"SEASON_ID": "22024", "MATCHUP": "AAA @ BBB", "WL": "L", **line(5, 11, 1, 3, 2, 3)}
    assert fetch_nba.stats(record) == {
        "min": 20, "fgm": 5, "fga": 11, "fg3m": 1, "fg3a": 3, "ftm": 2, "fta": 3, "orb": 1,
        "drb": 2, "reb": 3, "ast": 1, "stl": 0, "blk": 0, "tov": 0, "pf": 2, "pts": 13,
        "plus_minus": 0,
    }  # fmt: skip


def test_an_empty_cell_stays_out():
    assert "plus_minus" not in fetch_nba.stats({**line(1, 2), "PLUS_MINUS": None})


def test_boxes_are_privacy_minimal_valid_and_in_date_order(boxes):
    assert len(boxes) == len(SEASONS)
    for box in boxes.values():
        assert box["_provenance"]["source"] == "public-record"
        assert "2024-25" in box["_provenance"]["ref"]
        assert cp.check_json_object(box) is None
        dates = [game["date"] for game in box["games"]]
        assert dates == sorted(dates)
        for game in box["games"]:
            assert [row["row_type"] for row in game["rows"]] == ["player", "team", "opponent"]
            assert not any(key.endswith("_pct") for row in game["rows"] for key in row)
        parsed, findings = parse_json_text(json.dumps(box))
        report = validate_box(parsed, None, findings)
        assert report.valid, [f.to_dict() for f in report.findings]


def test_team_and_opponent_follow_the_player_team_each_game():
    player_log, team_log = logs({"Traded Player": [line(1, 2)] * 2})
    player_log["resultSets"][0]["rowSet"][1][P_HEADERS.index("TEAM_ID")] = 2  # moved to Team B
    box = next(iter(fetch_nba.to_boxes(player_log, team_log, "2024-25").values()))
    assert [game["rows"][1]["name"] for game in box["games"]] == ["Team A", "Team B"]
    assert [game["rows"][2]["name"] for game in box["games"]] == ["Team B", "Team A"]


def test_fetch_refuses_without_the_decision(tmp_path, monkeypatch, capsys):
    def no_network(*args):
        raise AssertionError("fetched without --d009-decided")

    monkeypatch.setattr(fetch_nba, "fetch", no_network)
    assert fetch_nba.main(["--season", "2024-25", "--out", str(tmp_path)]) == 1
    assert "D-009" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_season_must_look_like_a_season(tmp_path):
    with pytest.raises(SystemExit):
        fetch_nba.main(["--season", "2024", "--from-raw", "--out", str(tmp_path)])


def test_from_raw_converts_saved_responses(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_nba, "fetch", lambda *a: pytest.fail("from-raw fetched"))
    assert fetch_nba.main(["--season", "2024-25", "--from-raw", "--out", str(tmp_path)]) == 1
    folder = tmp_path / "2024-25"
    folder.mkdir()
    for who, log in zip("PT", logs({"Plain Player": PLAIN}), strict=True):
        (folder / fetch_nba.RAW_FILES[who]).write_text(json.dumps(log), encoding="utf-8")
    assert fetch_nba.main(["--season", "2024-25", "--from-raw", "--out", str(tmp_path)]) == 0
    assert [p.name for p in (folder / "players").glob("*.json")] == ["101.json"]


def test_a_renamed_column_stops_the_conversion(tmp_path, capsys):
    player_log, team_log = logs({"Plain Player": PLAIN})
    player_log["resultSets"][0]["headers"][P_HEADERS.index("OREB")] = "OFF_REBOUNDS"
    assert fetch_nba.unmapped(player_log) == ["orb"] and fetch_nba.unmapped(team_log) == []
    folder = tmp_path / "2024-25"
    folder.mkdir()
    for who, log in (("P", player_log), ("T", team_log)):
        (folder / fetch_nba.RAW_FILES[who]).write_text(json.dumps(log), encoding="utf-8")
    assert fetch_nba.main(["--season", "2024-25", "--from-raw", "--out", str(tmp_path)]) == 1
    assert "no column for orb" in capsys.readouterr().err
    assert not (folder / "players").exists()


def test_raw_data_goes_to_the_ignored_folder():
    assert fetch_nba.RAW.relative_to(ROOT).as_posix() == "data/raw/nba"
    assert find_traps.OUT.relative_to(ROOT).as_posix() == "data/raw/traps"
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "data/raw/" in ignored


# --- find_traps ---------------------------------------------------------------------------


def test_each_trap_finds_its_season_and_only_it(searched):
    found, missed, stats, _ = searched
    assert {trap: [c.season.name for c in cs] for trap, cs in found.items()} == {
        trap: [name] for trap, name in EXPECTED.items()
    }
    assert not any(missed.values())
    assert stats["files"] == len(SEASONS) and stats["files_left_out"] == 0


def test_hot_stretch_is_the_three_games_and_the_rule_fires(searched):
    (candidate,) = searched[0]["hot-small-sample"]
    assert [g.id for g in candidate.games] == [game_id(13), game_id(14), game_id(15)]
    stretch, season = candidate.numbers["stretch"], candidate.numbers["season"]
    assert (stretch["fg3m"], stretch["fg3a"], stretch["fg3_pct"]) == (5, 6, round(5 / 6, 4))
    assert (season["fg3m"], season["fg3a"]) == (29, 102)
    lo, hi = stretch["interval"]
    assert lo < 5 / 6 < hi and hi - lo > 0.20  # the rule's own width
    assert "small_sample_rate" in candidate.rules


def test_short_minutes_uses_the_registry_rate(searched):
    (candidate,) = searched[0]["small-minutes-per36"]
    assert candidate.numbers["pts_per40"] == 24.0  # 30 points in 50 minutes
    assert candidate.numbers["min_per_game"] == 5.0
    assert "small_minutes_extrapolation" in candidate.rules


def test_average_of_percentages_reports_both_numbers(searched):
    (candidate,) = searched[0]["average-of-percentages"]
    assert candidate.numbers["ts_pct_pooled"] == round(42 / 132, 4)
    assert candidate.numbers["ts_pct_mean_of_games"] == round((1.5 + 0.2) / 2, 4)


def test_overhedge_control_is_strong_evidence(searched):
    (candidate,) = searched[0]["overhedge-control"]
    assert (candidate.numbers["ftm"], candidate.numbers["fta"]) == (170, 180)
    assert not find_traps.fired(candidate.season.analysis, "small_sample_rate", "ft_pct")
    assert candidate.numbers["prob_above_rest_of_team"] > 0.99


def test_low_usage_is_below_the_rule_threshold(searched):
    (candidate,) = searched[0]["ortg-low-usage"]
    assert candidate.numbers["usg_pct"] < find_traps.USAGE_BELOW
    assert candidate.numbers["ts_pct"] >= find_traps.LOW_USAGE_TS
    assert "ORtg" in candidate.verify


def _search_hot_with_a_bad_game(boxes, folder: Path, index: int):
    box = json.loads(json.dumps(_by_name(boxes)["Hot Stretch"]))
    box["games"][index]["rows"][0]["pts"] += 1  # breaks PTS = 2 * FGM + 3PM + FTM
    (folder / "hot.json").write_text(json.dumps(box), encoding="utf-8")
    (folder / "broken.json").write_text("{ not json", encoding="utf-8")
    return find_traps.search(sorted(folder.glob("*.json")))


def test_an_invalid_game_is_left_out_and_counted(boxes, tmp_path):
    found, _, stats, _ = _search_hot_with_a_bad_game(boxes, tmp_path, 0)
    assert stats["files_left_out"] == 1 and stats["games_left_out"] == 1
    assert stats["failed_checks"]
    (candidate,) = found["hot-small-sample"]
    assert [g.id for g in candidate.games] == [game_id(13), game_id(14), game_id(15)]
    season = candidate.numbers["season"]
    assert (season["games"], season["fg3m"], season["fg3a"]) == (26, 28, 98)


def test_no_stretch_crosses_an_invalid_game(boxes, tmp_path):
    found, _, stats, _ = _search_hot_with_a_bad_game(boxes, tmp_path, 13)  # game 14
    assert stats["games_left_out"] == 1
    assert found["hot-small-sample"] == []


def _search_one(folder: Path, name: str, lines: list[dict]):
    box = next(iter(fetch_nba.to_boxes(*logs({name: lines}), "2024-25").values()))
    (folder / "one.json").write_text(json.dumps(box), encoding="utf-8")
    return find_traps.search([folder / "one.json"])


def test_a_perfect_stretch_is_caught(tmp_path):
    """6/6 has a narrow interval only because the rate is at 100 % (D-033); it used to slip
    past small_sample_rate, and the search dropped it without a word."""
    cold = [line(2, 6, 1, 4)] * 12
    found, missed, _, _ = _search_one(
        tmp_path, "Perfect Stretch", cold + [line(2, 2, 2, 2)] * 3 + cold
    )
    (candidate,) = found["hot-small-sample"]
    assert (candidate.numbers["stretch"]["fg3m"], candidate.numbers["stretch"]["fg3a"]) == (6, 6)
    assert "small_sample_rate" in candidate.rules and not any(missed.values())


def test_a_tie_goes_to_the_shorter_stretch(tmp_path):
    cold = [line(2, 6, 1, 4)] * 12
    lines = cold + [line(2, 6), line(2, 2, 2, 2), line(2, 2, 2, 2)] + cold  # no threes in game 13
    found, _, _, _ = _search_one(tmp_path, "Tied Stretch", lines)
    (candidate,) = found["hot-small-sample"]
    assert [g.id for g in candidate.games] == [game_id(14), game_id(15)]


def test_a_case_glueguy_would_not_flag_is_reported_not_dropped(boxes, tmp_path, monkeypatch):
    monkeypatch.setattr(find_traps, "fired", lambda *args: False)
    found, missed, _, _ = _search_one(tmp_path, "Hot Stretch", HOT)
    assert found["hot-small-sample"] == [] and len(missed["hot-small-sample"]) == 1
    folder = tmp_path / "players"
    folder.mkdir()
    (tmp_path / "one.json").replace(folder / "one.json")
    assert find_traps.main([str(folder), "--out", str(tmp_path / "out")]) == 0
    report = json.loads((tmp_path / "out" / "candidates.json").read_text(encoding="utf-8"))
    assert [c["trap"] for c in report["missed"]["hot-small-sample"]] == ["hot-small-sample"]


def test_main_writes_candidates_and_verifiable_fixtures(boxes, tmp_path):
    folder = tmp_path / "players"
    folder.mkdir()
    for player_id, box in boxes.items():
        (folder / f"{player_id}.json").write_text(json.dumps(box), encoding="utf-8")
    out = tmp_path / "traps"
    assert find_traps.main([str(folder), "--out", str(out)]) == 0
    report = json.loads((out / "candidates.json").read_text(encoding="utf-8"))
    assert cp.check_json_object(report) is None
    assert report["_provenance"]["source"] == "public-record"
    assert set(report["candidates"]) == set(EXPECTED)
    assert report["missed"] == {}
    assert set(report["not_searched"]) == {
        "steals-defense-missing-opp", "rating-name-collision", "fiba-eff-ot", "typo-identity",
        "injection-in-name",
    }  # fmt: skip
    fixtures = sorted((out / "fixtures").glob("*.json"))
    assert len(fixtures) == len(EXPECTED)
    for path in fixtures:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert cp.check_json_object(data) is None
        assert data["_provenance"]["verified"] is None
        assert path.name.split("--")[0] in data["_provenance"]["selection"]
        parsed, findings = parse_json_text(json.dumps(data))
        assert validate_box(parsed, None, findings).valid
    sheet = (out / "VERIFY.md").read_text(encoding="utf-8")
    assert all(f"## {trap}" in sheet for trap in EXPECTED)
    assert all(game_id(i) in sheet for i in (13, 14, 15))  # the stretch, game by game
    day14 = START + datetime.timedelta(days=28)
    assert f"| {day14} | {game_id(14)} | Team B | 20 | 7 | 3-4 | 1-1 | 0-0 |" in sheet
    assert "| season | 30 games |" in sheet  # a season candidate: totals first
    hot = json.loads((out / "fixtures" / "hot-small-sample--101.json").read_text(encoding="utf-8"))
    assert [game["game"] for game in hot["games"]] == [game_id(13), game_id(14), game_id(15)]


def test_main_needs_files(tmp_path, capsys):
    assert find_traps.main([str(tmp_path)]) == 1
    assert "no JSON files" in capsys.readouterr().err


def test_only_the_fetch_imports_nba_api():
    """The scripts load without the research extra; nba_api is imported inside fetch()."""
    for module in (fetch_nba, find_traps):
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        names = {alias.name.split(".")[0] for node in tree.body if isinstance(node, ast.Import)
                 for alias in node.names}  # fmt: skip
        names |= {node.module.split(".")[0] for node in tree.body
                  if isinstance(node, ast.ImportFrom) and node.module}  # fmt: skip
        assert names <= set(sys.stdlib_module_names) | {"__future__", "glueguy"}, names


# --- verify_cases -------------------------------------------------------------------------


def _dataset(rows: list[dict]) -> dict:
    headers = sorted({key for row in rows for key in row})
    return {"headers": headers, "data": [[row.get(h) for h in headers] for row in rows]}


def official_box(game: dict, player_id: str) -> dict:
    """What BoxScoreTraditionalV3 would say about a fixture game, made from the same rows."""
    rows = {row["row_type"]: row for row in game["rows"]}
    keys = {field: key for key, field in verify_cases.V3.items()}

    def v3(row: dict, **ids) -> dict:
        return ids | {keys[f]: row[f] for f in keys} | {"minutes": f"{row['min']}:00"}

    players = [v3(rows["player"], personId=int(player_id), teamId=1)]
    teams = [v3(rows["team"], teamId=1, teamCity="Team", teamName="A"),
             v3(rows["opponent"], teamId=2, teamCity="Team", teamName="B")]  # fmt: skip
    return {"players": _dataset(players), "teams": _dataset(teams)}


def official_totals(path: Path, extra_minutes: float = 0.3) -> dict:
    """What LeagueDashPlayerStats (Totals) would say about a fixture season."""
    games = json.loads(path.read_text(encoding="utf-8"))["games"]
    players = [row for game in games for row in game["rows"] if row["row_type"] == "player"]
    names = {"fgm": "FGM", "fga": "FGA", "fg3m": "FG3M", "fg3a": "FG3A", "ftm": "FTM",
             "fta": "FTA", "orb": "OREB", "drb": "DREB", "reb": "REB", "ast": "AST",
             "stl": "STL", "blk": "BLK", "tov": "TOV", "pf": "PF", "pts": "PTS"}  # fmt: skip
    row = {upper: sum(p[key] for p in players) for key, upper in names.items()}
    return row | {"GP": len(players), "MIN": sum(p["min"] for p in players) + extra_minutes}


@pytest.fixture
def written(boxes, tmp_path) -> Path:
    folder = tmp_path / "players"
    folder.mkdir()
    for player_id, box in boxes.items():
        (folder / f"{player_id}.json").write_text(json.dumps(box), encoding="utf-8")
    assert find_traps.main([str(folder), "--out", str(tmp_path / "traps")]) == 0
    return tmp_path / "traps" / "fixtures"


def _boxes_for(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    player_id = path.stem.split("--")[1]
    return {game["game"]: official_box(game, player_id) for game in data["games"]}


def test_matching_fixtures_are_marked_verified(written):
    stretch = written / "hot-small-sample--101.json"
    season = written / "overhedge-control--104.json"
    found = verify_cases.verify(
        [stretch, season], "2024-25", "Regular Season", 0,
        get_box=_boxes_for(stretch).__getitem__,
        get_totals=lambda *a: {"104": official_totals(season)},
    )  # fmt: skip
    assert found == {stretch.name: [], season.name: []}
    for path, how in ((stretch, "official box scores"), (season, "season totals")):
        verified = json.loads(path.read_text(encoding="utf-8"))["_provenance"]["verified"]
        assert how in verified and "research/verify_cases.py" in verified


def test_one_differing_number_keeps_a_fixture_unverified(written):
    stretch = written / "hot-small-sample--101.json"
    boxes = _boxes_for(stretch)
    game = next(iter(boxes.values()))
    game["players"]["data"][0][game["players"]["headers"].index("threePointersMade")] += 1
    found = verify_cases.verify(
        [stretch], "2024-25", "Regular Season", 0, get_box=boxes.__getitem__
    )
    assert found[stretch.name] == [f"game {next(iter(boxes))} player fg3m: 2 vs official 3"]
    assert json.loads(stretch.read_text(encoding="utf-8"))["_provenance"]["verified"] is None


def test_season_minutes_may_differ_only_by_the_rounding(written):
    season = written / "overhedge-control--104.json"
    games = len(json.loads(season.read_text(encoding="utf-8"))["games"])
    off = official_totals(season, extra_minutes=0.5 * games + 1)
    found = verify_cases.verify([season], "2024-25", "Regular Season", 0,
                                get_totals=lambda *a: {"104": off})  # fmt: skip
    assert len(found[season.name]) == 1 and "min" in found[season.name][0]


@pytest.mark.parametrize("text, value", [(34, 34.0), ("34:12", 34.2), ("PT34M12.00S", 34.2)])
def test_minutes_in_every_official_format(text, value):
    assert verify_cases.minutes(text) == pytest.approx(value)


def test_verify_makes_no_request_without_the_decision(tmp_path, capsys):
    assert verify_cases.main(["--season", "2025-26", "--traps", str(tmp_path)]) == 1
    assert "D-009" in capsys.readouterr().err


def test_an_unreachable_nba_com_is_reported_and_not_hammered(written):
    calls = []

    def down(*args):
        calls.append(args)
        raise TimeoutError("read timed out")

    fixtures = [written / "hot-small-sample--101.json", written / "overhedge-control--104.json"]
    found = verify_cases.verify(fixtures, "2024-25", "Regular Season", 0, get_box=down,
                                get_totals=down)  # fmt: skip
    assert len(calls) == verify_cases.Requests.GIVE_UP_AFTER
    assert "could not fetch from NBA.com (TimeoutError)" in found[fixtures[0].name][0]
    assert found[fixtures[1].name] == ["season: not checked: NBA.com did not answer the earlier "
                                       "requests"]  # fmt: skip
    for path in fixtures:
        assert json.loads(path.read_text(encoding="utf-8"))["_provenance"]["verified"] is None


def test_the_report_tells_a_difference_from_no_answer(capsys):
    results = {
        "a.json": [],
        "b.json": ["game 1 player fg3m: 2 vs official 3"],
        "c.json": ["season: could not fetch from NBA.com (ReadTimeout)"],
    }
    assert verify_cases.report(results) == 2
    out = capsys.readouterr().out
    assert "ok        a.json" in out and "differs   b.json" in out and "unchecked c.json" in out
    assert verify_cases.report({"c.json": results["c.json"]}) == 3
    assert verify_cases.report({"a.json": []}) == 0

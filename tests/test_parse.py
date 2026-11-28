"""Reading box scores: value formats, header aliases, CSV and JSON structure."""

import json
from pathlib import Path

import pytest

from glueguy.parse import FORMAT_ID, load_path, parse_csv_text, parse_json_text, parse_text
from glueguy.schema import (
    HEADER_LOOKUP,
    ValueProblem,
    normalize_header,
    parse_count,
    parse_minutes,
    parse_percent,
    resolve_header,
    split_made_attempted,
)

DATA = Path(__file__).parent / "data"


def checks(findings):
    return sorted(f.check for f in findings)


# --- headers ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("FG3M", ("field", "fg3m")),  # nba_api
        ("3P", ("field", "fg3m")),  # Basketball-Reference
        ("3PM", ("field", "fg3m")),  # FIBA
        ("3FG", ("field", "fg3m")),  # NCAA StatCrew
        ("FG3_PCT", ("field", "fg3_pct")),
        ("3P%", ("field", "fg3_pct")),
        ("OREB", ("field", "orb")),
        ("TOT", ("field", "reb")),
        ("TP", ("field", "pts")),  # StatCrew total points
        ("A", ("field", "ast")),
        ("+/-", ("field", "plus_minus")),
        ("PLUS_MINUS", ("field", "plus_minus")),
        ("MP", ("field", "min")),
        ("FGM-A", ("combined", "fg")),
        ("FG M/A", ("combined", "fg")),
        ("2PM-A", ("combined", "fg2")),
        ("3FG-FGA", ("combined", "fg3")),
        ("FTM-A", ("combined", "ft")),
        ("EFF", None),
    ],
)
def test_resolve_header(header, expected):
    assert resolve_header(header) == expected


def test_every_canonical_name_is_its_own_alias():
    canonical = {target for kind, target in HEADER_LOOKUP.values() if kind == "field"}
    for name in canonical:
        assert resolve_header(name) == ("field", name)


def test_normalize_header_ignores_case_and_punctuation():
    assert normalize_header(" fg3_pct ") == normalize_header("FG3 PCT") == "fg3pct"


# --- values -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [("12", 12), ("12.0", 12), (12.0, 12), (7, 7), ("+5", 5), ("-3", -3), ("", None), ("-", None)],
)
def test_parse_count(value, expected):
    assert parse_count(value) == expected


def test_parse_count_rejects_averages_with_a_hint():
    with pytest.raises(ValueProblem, match="give totals"):
        parse_count("4.5")
    with pytest.raises(ValueProblem, match="not a number"):
        parse_count("abc")
    with pytest.raises(ValueProblem):
        parse_count(True)


@pytest.mark.parametrize(
    ("value", "lo", "hi"),
    [
        ("31:12", 31.2 - 1 / 60, 31.2 + 1 / 60),  # to the second
        ("31", 30.5, 31.5),  # to the nearest minute (NCAA manual Sec. 9 Art. 2)
        (31, 30.5, 31.5),
        ("0+", 0.0, 0.5),  # played less than 30 seconds
        ("40-", 39.5, 40.0),  # at least 39:30 but not the whole game
        ("31.5", 31.4, 31.6),
        ("PT34M12.00S", 34.2 - 1 / 60, 34.2 + 1 / 60),  # ISO 8601 (NBA.com)
        ("0", 0.0, 0.5),
    ],
)
def test_parse_minutes_intervals(value, lo, hi):
    minutes = parse_minutes(value)
    assert minutes.lo == pytest.approx(lo)
    assert minutes.hi == pytest.approx(hi)


def test_parse_minutes_special_forms():
    assert parse_minutes("DNP - Coach's Decision").dnp
    assert parse_minutes("31,5", decimal_comma=True).nominal == pytest.approx(31.5)
    assert parse_minutes("") is None
    with pytest.raises(ValueProblem, match="minutes value"):
        parse_minutes("31:75")


@pytest.mark.parametrize(
    ("value", "fraction", "tol"),
    [
        ("45.5", 0.455, 0.001),
        (".455", 0.455, 0.001),
        ("45.5%", 0.455, 0.001),
        ("45", 0.45, 0.01),
        (0.455, 0.455, 0.001),
        (45.5, 0.455, 0.001),
        ("1.000", 1.0, 0.001),
        ("100", 1.0, 0.01),
    ],
)
def test_parse_percent(value, fraction, tol):
    pct = parse_percent(value)
    assert pct.value == pytest.approx(fraction)
    assert pct.tol == pytest.approx(tol)


def test_parse_percent_decimal_comma_and_errors():
    assert parse_percent("45,5", decimal_comma=True).value == pytest.approx(0.455)
    with pytest.raises(ValueProblem):
        parse_percent("-5")


@pytest.mark.parametrize(
    ("value", "expected"),
    [("5-11", (5, 11)), ("5/11", (5, 11)), (" 5 - 11 ", (5, 11)), ("-3", None)],
)
def test_split_made_attempted(value, expected):
    assert split_made_attempted(value) == expected


# --- CSV ----------------------------------------------------------------------------------


def test_nba_api_style_headers():
    box, findings = load_path(DATA / "nba_api_style.csv")
    assert findings == []
    assert box.league == "nba"
    assert box.provenance == {"source": "synthetic"}
    player = box.games[0].player
    assert player.name == "Player A"
    assert player.counts["fg3m"] == 2
    assert player.counts["tov"] == 1
    assert player.counts["plus_minus"] == 5
    assert player.pcts["fg_pct"].value == pytest.approx(0.444)
    assert player.minutes.nominal == pytest.approx(24.5)
    assert player.source == "line 4"
    assert player.headers["fg3m"] == "FG3M"


def test_fiba_semicolons_decimal_commas_and_combined_cells():
    box, findings = load_path(DATA / "fiba_semicolon.csv")
    assert findings == []
    player = box.games[0].player
    assert (player.counts["fg2m"], player.counts["fg2a"]) == (2, 4)
    # FGM and FGA are derived from 2P and 3P, and point back to them.
    assert (player.counts["fgm"], player.counts["fga"]) == (3, 7)
    assert player.derived["fgm"] == ("fg2m", "fg3m")
    assert [c.column for c in player.cells("fgm")] == ["fg2m", "fg3m"]
    assert player.pcts["fg_pct"].value == pytest.approx(0.429)


def test_statcrew_full_box_with_team_line():
    box, findings = load_path(DATA / "statcrew_full_box.csv")
    assert findings == []
    game = box.games[0]
    assert game.id == "g1"
    assert game.full_box
    assert [row.label for row in game.roster] == [f"roster:Teammate {i}" for i in range(1, 5)]
    assert game.unassigned.counts == {"orb": 1, "drb": 2, "reb": 3, "tov": 1}


def test_csv_groups_rows_into_games_in_order():
    text = (
        "row_type,game,pts\n"
        "player,b,3\nteam,b,70\nopponent,b,60\n"
        "player,a,5\nteam,a,80\nopponent,a,75\n"
    )
    box, findings = parse_csv_text(text)
    assert findings == []
    assert [g.id for g in box.games] == ["b", "a"]
    assert box.games[1].player.counts["pts"] == 5


def test_combined_value_in_a_single_column():
    box, findings = parse_csv_text("row_type,FG,3P\nplayer,5-11,1-4\n")
    assert findings == []
    assert box.games[0].player.counts == {"fgm": 5, "fga": 11, "fg3m": 1, "fg3a": 4}


def test_csv_problems_name_row_and_column():
    text = (
        "row_type,name,FGM,FGA,EFF,PTS\n"
        "player,Player A,4.5,9,12,11\n"
        "bench,Someone,1,2,,2\n"
        "team,Team A,40,86,,107\n"
        "team,Team A again,40,86,,107\n"
    )
    box, findings = parse_csv_text(text)
    by_check = {f.check: f for f in findings}
    assert set(by_check) == {
        "schema.value",
        "schema.unknown_field",
        "schema.row_type",
        "schema.duplicate_row",
    }
    value = by_check["schema.value"]
    assert (value.cells[0].row, value.cells[0].column) == ("player", "fgm")
    assert (value.cells[0].source, value.cells[0].header) == ("line 2", "FGM")
    assert "give totals" in value.message
    assert by_check["schema.unknown_field"].severity == "warning"
    assert by_check["schema.row_type"].cells[0].source == "line 3"
    assert len(box.games[0].rows) == 2  # the unknown and the duplicate rows are dropped


def test_csv_duplicate_column_keeps_the_first():
    box, findings = parse_csv_text("row_type,FGM,FGM-A\nplayer,4,5-11\n")
    assert checks(findings) == ["schema.column"]
    assert box.games[0].player.counts["fgm"] == 4


def test_csv_structure_errors():
    assert checks(parse_csv_text("name,pts\nPlayer A,3\n")[1]) == ["schema.format"]
    assert checks(parse_csv_text("# source: synthetic\n")[1]) == ["schema.format"]
    _, findings = parse_csv_text("row_type,pts\nplayer,3,4\n")
    assert checks(findings) == ["schema.format", "schema.no_player"]


def test_game_fields_must_agree_within_a_game():
    text = "row_type,overtimes,pts\nplayer,1,3\nteam,0,80\n"
    box, findings = parse_csv_text(text)
    assert checks(findings) == ["schema.game_field"]
    assert box.games[0].overtimes == 1  # the first value is kept


def test_conflicting_league_values():
    text = "# league: nba\nrow_type,league,pts\nplayer,fiba,3\n"
    box, findings = parse_csv_text(text)
    assert checks(findings) == ["schema.league"]
    assert box.league == "nba"


def test_player_rows():
    _, findings = parse_csv_text("row_type,pts\nteam,80\n")
    assert checks(findings) == ["schema.no_player"]
    text = "row_type,game,name,pts\nplayer,1,A,3\nteam,2,T,80\nplayer,3,B,4\n"
    _, findings = parse_csv_text(text)
    assert checks(findings) == ["schema.missing_player_row", "schema.player_name"]
    assert all(f.severity == "warning" for f in findings)


# --- JSON ---------------------------------------------------------------------------------


def _json_box(**extra):
    return {
        "_provenance": {"source": "synthetic"},
        "format": FORMAT_ID,
        "league": "ncaa_w",
        "games": [
            {
                "game": "2026-11-14",
                "overtimes": 1,
                "rows": [
                    {"row_type": "player", "name": "Player A", "min": "31:12", "pts": 9, "fgm": 3},
                    {"row_type": "team", "pts": 70},
                ],
            }
        ],
        **extra,
    }


def test_json_canonical():
    box, findings = parse_json_text(json.dumps(_json_box(take="cannot shoot")))
    assert findings == []
    game = box.games[0]
    assert (game.id, game.overtimes, box.league) == ("2026-11-14", 1, "ncaa_w")
    assert game.player.source == "games[0].rows[0]"
    assert box.extras == {"take": "cannot shoot"}


def test_json_errors():
    _, findings = parse_json_text("{not json")
    assert checks(findings) == ["schema.format"]
    assert "line 1" in findings[0].message
    assert checks(parse_json_text("[]")[1]) == ["schema.format"]
    assert checks(parse_json_text(json.dumps(_json_box(format="other/v9")))[1]) == ["schema.format"]
    _, findings = parse_json_text(json.dumps(_json_box(colour="blue")))
    assert checks(findings) == ["schema.unknown_field"]


def test_json_duplicate_game_ids():
    data = _json_box()
    data["games"].append(dict(data["games"][0]))
    box, findings = parse_json_text(json.dumps(data))
    assert checks(findings) == ["schema.game_field"]
    assert [g.id for g in box.games] == ["2026-11-14", "2026-11-14 (2)"]


def test_parse_text_sniffs_the_format_and_strips_a_bom():
    box, findings = parse_text("﻿" + json.dumps(_json_box()))
    assert findings == [] and box.league == "ncaa_w"
    box, findings = parse_text("row_type,pts\nplayer,3\n")
    assert findings == [] and box.games[0].player.counts == {"pts": 3}

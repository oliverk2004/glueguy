"""Accounting identities on hand-computed box scores, one changed cell at a time.

Each fixture in tests/data/ was computed by hand to satisfy every identity
(test_clean_fixtures checks that). A test changes one cell and asserts the exact
set of findings: the check ID, the game and the cells, as (row, column) pairs.
"""

import json
from pathlib import Path

import pytest

from glueguy.checks import CHECKS
from glueguy.validate import validate_path, validate_text

DATA = Path(__file__).parent / "data"
NBA = DATA / "nba_api_style.csv"  # privacy-minimal: player + team + opponent
FIBA = DATA / "fiba_semicolon.csv"  # privacy-minimal, 2P/3P split, decimal commas
NCAA = DATA / "statcrew_full_box.csv"  # full box with a TEAM line


def edit(path: Path, row: str, column: str, value: str) -> str:
    """Return the file's CSV text with one cell changed; `row` is a row_type or a name."""
    return edit_text(path.read_text(encoding="utf-8"), row, column, value)


def edit_text(text: str, row: str, column: str, value: str) -> str:
    """Like edit(), on CSV text already in memory."""
    lines = text.splitlines()
    header_at = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    delimiter = ";" if ";" in lines[header_at] else ","
    header = lines[header_at].split(delimiter)
    col = header.index(column)
    for i in range(header_at + 1, len(lines)):
        cells = lines[i].split(delimiter)
        if row in (cells[0], *cells[1:3]):
            cells[col] = value
            lines[i] = delimiter.join(cells)
            return "\n".join(lines) + "\n"
    raise AssertionError(f"no row {row!r}")


def found(report) -> set:
    return {(check, game, frozenset(cells)) for check, game, cells in report.finding_keys()}


def expect(check, game, *cells) -> tuple:
    return (check, game, frozenset(cells))


@pytest.mark.parametrize("path", [NBA, FIBA, NCAA])
def test_clean_fixtures(path):
    report = validate_path(path)
    assert report.findings == []
    assert report.valid
    assert report.notes == []


def test_privacy_minimal_input_works():
    report = validate_path(NBA)
    assert report.valid
    assert report.skipped["col.sum"] == ["no teammates' rows (privacy-minimal input)"]
    for check in (
        "col.part_le_whole",
        "col.minutes",
        "col.ast_le_teammate_fgm",
        "cross.stl_le_opp_tov",
        "cross.blk_le_opp_missed_fga",
        "cross.reb_le_misses",
    ):
        assert report.run[check] > 0, check


def test_full_box_runs_the_column_identities():
    report = validate_path(NCAA)
    assert report.run["col.sum"] == 16  # 15 count columns + minutes
    assert report.run["col.plus_minus"] == 1
    assert "col.part_le_whole" in report.skipped


# --- one cell changed: privacy-minimal NBA box ---------------------------------------------

PLAYER_PTS = ("player", "pts"), ("player", "fgm"), ("player", "fg3m"), ("player", "ftm")


@pytest.mark.parametrize(
    ("row", "column", "value", "expected"),
    [
        ("player", "PTS", "12", {expect("row.pts", "1", *PLAYER_PTS)}),
        (
            "player",
            "REB",
            "5",
            {expect("row.reb", "1", *[("player", c) for c in ("reb", "orb", "drb")])},
        ),
        (
            "player",
            "FTA",
            "0",
            {
                expect("row.made_le_attempts", "1", ("player", "ftm"), ("player", "fta")),
                expect("row.pct", "1", ("player", "ft_pct"), ("player", "ftm"), ("player", "fta")),
            },
        ),
        (
            "player",
            "FG_PCT",
            ".500",
            {expect("row.pct", "1", ("player", "fg_pct"), ("player", "fgm"), ("player", "fga"))},
        ),
        ("player", "MIN", "50:00", {expect("row.min_le_game", "1", ("player", "min"))}),
        ("player", "PF", "7", {expect("row.pf_le_limit", "1", ("player", "pf"))}),
        ("player", "BLK", "-1", {expect("row.nonnegative", "1", ("player", "blk"))}),
        (
            "player",
            "TO",
            "13",
            {expect("col.part_le_whole", "1", ("player", "tov"), ("team", "tov"))},
        ),
        ("team", "AST", "41", {expect("row.ast_le_fgm", "1", ("team", "ast"), ("team", "fgm"))}),
        (
            "team",
            "STL",
            "14",
            {expect("cross.stl_le_opp_tov", "1", ("team", "stl"), ("opponent", "tov"))},
        ),
        (
            "team",
            "BLK",
            "51",
            {
                expect(
                    "cross.blk_le_opp_missed_fga",
                    "1",
                    ("team", "blk"),
                    ("opponent", "fga"),
                    ("opponent", "fgm"),
                )
            },
        ),
        ("team", "MIN", "238:00", {expect("col.minutes", "1", ("team", "min"))}),
    ],
)
def test_nba_single_cell_errors(row, column, value, expected):
    report = validate_text(edit(NBA, row, column, value), "csv")
    assert found(report) == expected


def test_pf_above_the_limit_is_a_warning_only():
    report = validate_text(edit(NBA, "player", "PF", "7"), "csv")
    assert report.valid and len(report.warnings) == 1


def test_rebounds_cannot_exceed_misses():
    text = edit(NBA, "opponent", "DREB", "45")
    text = text.replace(
        "Team B,240:00,38,88,.432,10,30,.333,16,21,.762,11,45,46",
        "Team B,240:00,38,88,.432,10,30,.333,16,21,.762,11,45,56",
    )
    report = validate_text(text, "csv")
    cells = [("team", "orb"), ("opponent", "drb")] + [
        ("team", c) for c in ("fga", "fgm", "fta", "ftm")
    ]
    assert found(report) == {expect("cross.reb_le_misses", "1", *cells)}


def test_overtime_is_inferred_from_team_minutes():
    text = edit(NBA, "team", "MIN", "265:00")
    text = edit_text(text, "opponent", "MIN", "265:00")
    report = validate_text(text, "csv")
    assert report.findings == []
    assert report.notes == [
        "game 1: overtimes not given; 1 inferred from the team minutes (265:00)"
    ]


def test_impossible_team_minutes_mention_overtime():
    text = edit_text(edit(NBA, "team", "MIN", "238:00"), "opponent", "MIN", "238:00")
    report = validate_text(text, "csv")
    assert {f.check for f in report.findings} == {"col.minutes"}
    assert all("if the game went to overtime" in f.message for f in report.findings)
    # When the opponent's minutes fit a regulation game, the overtime hint would mislead.
    report = validate_text(edit(NBA, "team", "MIN", "238:00"), "csv")
    assert "overtime" not in report.findings[0].message.split(")")[-1]


def test_league_from_the_caller_must_agree_with_the_file():
    report = validate_text(NBA.read_text(encoding="utf-8"), "csv", league="fiba")
    assert [f.check for f in report.findings] == ["schema.league"]


def test_without_a_league_the_game_length_checks_are_skipped():
    text = NBA.read_text(encoding="utf-8").replace("# league: nba\n", "")
    report = validate_text(text, "csv")
    assert report.valid
    assert report.league is None
    assert report.skipped["row.min_le_game"] == ["league not set"]
    assert report.skipped["col.minutes"] == ["league not set"]
    assert validate_text(text, "csv", league="nba").run["col.minutes"] == 2


# --- FIBA: derived field goals point back to the 2P and 3P cells -------------------------------


def test_fiba_derived_cells():
    report = validate_text(edit(FIBA, "player", "2PM-A", "2-5"), "csv")
    cells = [("player", c) for c in ("fg_pct", "fg2m", "fg3m", "fg2a", "fg3a")]
    assert found(report) == {expect("row.pct", "1", *cells)}


# --- full box: a typo is located by its row and its column ------------------------------------


def test_typo_is_located_by_row_and_column_identity():
    report = validate_text(edit(NCAA, "Player A", "TP", "15"), "csv")
    assert found(report) == {
        expect("row.pts", "g1", *PLAYER_PTS),
        expect("col.sum", "g1", ("team", "pts")),
    }


@pytest.mark.parametrize(
    ("row", "column", "value", "expected"),
    [
        ("Teammate 2", "TO", "4", {expect("col.sum", "g1", ("team", "tov"))}),
        (
            "Teammate 3",
            "+/-",
            "4",
            {
                expect(
                    "col.plus_minus",
                    "g1",
                    ("rows", "plus_minus"),
                    ("team", "pts"),
                    ("opponent", "pts"),
                )
            },
        ),
        # Whole minutes are rounded (+-0.5 each), so a one-minute excess in the sum is
        # within rounding; the row identity still catches 41 minutes in a 40-minute game.
        (
            "Teammate 1",
            "MIN",
            "41",
            {expect("row.min_le_game", "g1", ("roster:Teammate 1", "min"))},
        ),
        (
            "Teammate 1",
            "MIN",
            "44",
            {
                expect("row.min_le_game", "g1", ("roster:Teammate 1", "min")),
                expect("col.sum", "g1", ("team", "min")),
            },
        ),
    ],
)
def test_ncaa_full_box_errors(row, column, value, expected):
    report = validate_text(edit(NCAA, row, column, value), "csv")
    assert found(report) == expected


def test_ncaa_points_credited_to_team():
    # NCAA Statisticians' Manual Sec. 1 Art. 8(b): points scored in the wrong basket go
    # on the TEAM line, not to a player. The team total includes them.
    text = edit(NCAA, "TEAM", "TP", "2")
    text = edit_text(text, "Team A", "TP", "68")
    for name in ("Player A", "Teammate 1", "Teammate 2", "Teammate 3", "Teammate 4"):
        text = edit_text(text, name, "+/-", "5")  # all five played 40 minutes: margin 68 - 63
    report = validate_text(text, "csv")
    assert report.findings == []
    without_team_line = validate_text(edit(NCAA, "Team A", "TP", "68"), "csv")
    pts = [f for f in without_team_line.findings if f.check == "row.pts"]
    assert len(pts) == 1 and "credited to TEAM" in pts[0].message


def test_report_is_json_serialisable():
    report = validate_text(edit(NCAA, "Player A", "TP", "15"), "csv")
    data = json.loads(json.dumps(report.to_dict()))
    assert data["valid"] is False and data["errors"] == 2
    assert {f["check"] for f in data["findings"]} <= set(CHECKS)

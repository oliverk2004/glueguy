"""The validation checks: one registry entry per check ID, and the Finding type.

Check IDs are stable: the skill shows them to the user, tests assert them and
docs/PROVENANCE.md cites a source for each one. Scopes:

- schema  the input cannot be read as a box score (structure, values)
- row     an identity inside one row (points, rebounds, makes <= attempts, ...)
- col     member rows against the team totals (column sums, minutes, plus-minus)
- cross   a team against its opponent (steals, blocks, rebounds)
"""

from __future__ import annotations

from dataclasses import dataclass

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class CheckSpec:
    id: str
    severity: str
    rule: str  # the identity or requirement, in one line


_SPECS = [
    # schema: reading the input
    CheckSpec("schema.format", ERROR, "The file is a box score in JSON or CSV form."),
    CheckSpec("schema.row_type", ERROR, "Every row has a known row type."),
    CheckSpec("schema.value", ERROR, "Every value can be read (whole counts, minutes, %)."),
    CheckSpec("schema.column", ERROR, "No statistic is given twice in one row."),
    CheckSpec("schema.unknown_field", WARNING, "Unknown columns and fields are reported."),
    CheckSpec("schema.duplicate_row", ERROR, "A game has at most one row of each total type."),
    CheckSpec("schema.game_field", ERROR, "Game-level fields agree within a game."),
    CheckSpec("schema.league", ERROR, "The league is a known preset, given consistently."),
    CheckSpec("schema.no_player", ERROR, "The input has at least one player row."),
    CheckSpec("schema.missing_player_row", WARNING, "Each game has a player row."),
    CheckSpec("schema.player_name", WARNING, "The player rows name the same player."),
    # row: identities inside one row
    CheckSpec("row.nonnegative", ERROR, "Counting statistics are not negative."),
    CheckSpec("row.made_le_attempts", ERROR, "FGM <= FGA, 3PM <= 3PA, 2PM <= 2PA, FTM <= FTA."),
    CheckSpec("row.fg3_le_fg", ERROR, "3PM <= FGM and 3PA <= FGA."),
    CheckSpec("row.fg_split", ERROR, "FGM = 2PM + 3PM and FGA = 2PA + 3PA."),
    CheckSpec(
        "row.pts", ERROR, "PTS = 2*FGM + 3PM + FTM (team totals: + points credited to TEAM)."
    ),
    CheckSpec("row.reb", ERROR, "REB = ORB + DRB."),
    CheckSpec("row.pct", ERROR, "A supplied percentage matches makes / attempts."),
    CheckSpec("row.min_le_game", ERROR, "A player's minutes <= the game length incl. overtime."),
    CheckSpec("row.pf_le_limit", WARNING, "A player's fouls <= the league's foul-out limit."),
    CheckSpec("row.ast_le_fgm", ERROR, "Team AST <= team FGM (one assist at most per field goal)."),
    # col: member rows against the team totals
    CheckSpec("col.sum", ERROR, "Player rows plus the TEAM row sum to the team totals."),
    CheckSpec(
        "col.part_le_whole", ERROR, "Without teammates' rows: a player's count <= team total."
    ),
    CheckSpec("col.minutes", ERROR, "Team minutes = players on court * game length incl. OT."),
    CheckSpec("col.plus_minus", ERROR, "Sum of players' +/- = players on court * point margin."),
    CheckSpec("col.ast_le_teammate_fgm", ERROR, "A player's AST <= teammates' FGM."),
    # cross: a team against its opponent
    CheckSpec("cross.stl_le_opp_tov", ERROR, "Team STL <= opponent TOV."),
    CheckSpec("cross.blk_le_opp_missed_fga", ERROR, "Team BLK <= opponent missed FGA."),
    CheckSpec("cross.reb_le_misses", ERROR, "Team ORB + opponent DRB <= team missed FGA + FTA."),
]

CHECKS: dict[str, CheckSpec] = {spec.id: spec for spec in _SPECS}


@dataclass(frozen=True)
class Cell:
    """One cell of the box score: a row (by label) and a column (canonical name)."""

    row: str  # "player", "team", "opponent", "unassigned", "roster:<name>", "rows" (their sum)
    column: str
    source: str = ""  # where the row was read: "line 7" or "games[0].rows[2]"
    header: str = ""  # the column header as written in the input

    def describe(self) -> str:
        name = self.header or self.column
        where = f" ({self.source})" if self.source else ""
        return f"{self.row}.{name}{where}"


@dataclass(frozen=True)
class Finding:
    check: str
    severity: str
    game: str
    cells: tuple[Cell, ...]
    message: str

    def key(self) -> tuple[str, str, frozenset[tuple[str, str]]]:
        """What tests compare: the check, the game and the cells as (row, column) pairs."""
        return self.check, self.game, frozenset((c.row, c.column) for c in self.cells)

    def to_dict(self) -> dict:
        return {
            "check": self.check,
            "severity": self.severity,
            "game": self.game,
            "cells": [
                {"row": c.row, "column": c.column, "source": c.source, "header": c.header}
                for c in self.cells
            ],
            "message": self.message,
        }


def make_finding(
    check: str, game: str, cells: list[Cell] | tuple[Cell, ...], message: str
) -> Finding:
    spec = CHECKS[check]  # KeyError on an unregistered check is a bug, not an input problem
    return Finding(check, spec.severity, game, tuple(cells), message)

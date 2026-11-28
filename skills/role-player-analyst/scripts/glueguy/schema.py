"""The box-score input model: canonical fields, header aliases and value types.

A box score is a list of games, and a game is a list of rows. Row types:

- player      the player being analysed (one per game)
- roster      a teammate (optional: give all of them or none)
- unassigned  the TEAM line of NCAA and FIBA box scores: team rebounds, team
              turnovers and, in NCAA, points credited to no player
- team        the team's totals
- opponent    the opponent's totals

The privacy-minimal input is one player row plus team and opponent totals.
The full format is documented in references/input-format.md.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from glueguy.checks import Cell

ROW_TYPES = ("player", "roster", "unassigned", "team", "opponent")
MEMBER_TYPES = ("player", "roster", "unassigned")  # rows that add up to the team totals
SINGLE_TYPES = ("player", "unassigned", "team", "opponent")  # at most one per game
ROW_TYPE_ALIASES = {
    "player": "player",
    "roster": "roster",
    "teammate": "roster",
    "unassigned": "unassigned",
    "team_line": "unassigned",
    "team": "team",
    "team_totals": "team",
    "opponent": "opponent",
    "opp": "opponent",
    "opponent_totals": "opponent",
}

COUNT_FIELDS = (
    "fgm", "fga", "fg3m", "fg3a", "fg2m", "fg2a", "ftm", "fta",
    "orb", "drb", "reb", "ast", "stl", "blk", "tov", "pf", "pts",
)  # fmt: skip
SIGNED_FIELDS = ("plus_minus",)
PCT_FIELDS = {
    "fg_pct": ("fgm", "fga"),
    "fg3_pct": ("fg3m", "fg3a"),
    "fg2_pct": ("fg2m", "fg2a"),
    "ft_pct": ("ftm", "fta"),
}
MADE_ATTEMPTED = (("fgm", "fga"), ("fg3m", "fg3a"), ("fg2m", "fg2a"), ("ftm", "fta"))
ROW_FIELDS = ("row_type", "name", "gp", "min")
GAME_FIELDS = ("game", "league", "overtimes", "date")
COMBINED_FIELDS = {
    "fg": ("fgm", "fga"),
    "fg3": ("fg3m", "fg3a"),
    "fg2": ("fg2m", "fg2a"),
    "ft": ("ftm", "fta"),
}

DISPLAY = {
    "fgm": "FGM", "fga": "FGA", "fg3m": "3PM", "fg3a": "3PA", "fg2m": "2PM", "fg2a": "2PA",
    "ftm": "FTM", "fta": "FTA", "orb": "ORB", "drb": "DRB", "reb": "REB", "ast": "AST",
    "stl": "STL", "blk": "BLK", "tov": "TOV", "pf": "PF", "pts": "PTS", "plus_minus": "+/-",
    "min": "MIN", "gp": "GP", "fg_pct": "FG%", "fg3_pct": "3P%", "fg2_pct": "2P%", "ft_pct": "FT%",
}  # fmt: skip

# Header spellings seen in common sources: the canonical name, nba_api / NBA.com,
# Basketball-Reference, NCAA StatCrew and FIBA LiveStats. Matching ignores case,
# spaces and punctuation ("FG3_PCT", "3P%" and "fg3 pct" are the same header).
_ALIASES = {
    "row_type": ["row_type", "type"],
    "game": ["game", "game_id", "match", "match_id"],
    "name": ["name", "player", "player_name"],
    "gp": ["gp", "g", "games", "games_played"],
    "min": ["min", "mins", "minutes", "mp"],
    "league": ["league"],
    "overtimes": ["overtimes", "ot", "ots"],
    "date": ["date", "game_date"],
    "fgm": ["fgm", "fg"],
    "fga": ["fga"],
    "fg3m": ["fg3m", "fg3", "3pm", "3p", "3fg", "3fgm", "3ptm", "tpm"],
    "fg3a": ["fg3a", "3pa", "3fga", "3pta", "tpa"],
    "fg2m": ["fg2m", "fg2", "2pm", "2p", "2fg", "2fgm", "2ptm"],
    "fg2a": ["fg2a", "2pa", "2fga", "2pta"],
    "ftm": ["ftm", "ft"],
    "fta": ["fta"],
    "orb": ["orb", "oreb", "or", "off_reb", "offensive_rebounds"],
    "drb": ["drb", "dreb", "dr", "def_reb", "defensive_rebounds"],
    "reb": ["reb", "trb", "tot", "tot_reb", "total_rebounds", "rebounds"],
    "ast": ["ast", "a", "as", "assists"],
    "stl": ["stl", "st", "steals"],
    "blk": ["blk", "bs", "blocks", "blocked_shots"],
    "tov": ["tov", "to", "turnovers"],
    "pf": ["pf", "fouls", "personal_fouls"],
    "pts": ["pts", "tp", "points"],
    "plus_minus": ["plus_minus", "+/-", "pm"],
    "fg_pct": ["fg_pct", "fg%"],
    "fg3_pct": ["fg3_pct", "3p%", "3fg%", "3pt%"],
    "fg2_pct": ["fg2_pct", "2p%", "2fg%"],
    "ft_pct": ["ft_pct", "ft%"],
}
_COMBINED_ALIASES = {
    "fg": ["fgm-a", "fgm-fga", "fg m/a", "fgm/fga"],
    "fg3": ["3pm-a", "3pm-3pa", "3p m/a", "3fg-fga", "3fgm-a", "fg3m-a", "3ptm-a"],
    "fg2": ["2pm-a", "2pm-2pa", "2p m/a", "2fg-fga", "2fgm-a", "fg2m-a"],
    "ft": ["ftm-a", "ftm-fta", "ft m/a", "ft-fta"],
}
MADE_TO_COMBINED = {made: key for key, (made, _) in COMBINED_FIELDS.items()}


def normalize_header(header: str) -> str:
    h = header.strip().lower()
    if h in ("+/-", "+-", "±"):
        return "plusminus"
    return re.sub(r"[^a-z0-9]", "", h.replace("%", "pct"))


def _build_lookup() -> dict[str, tuple[str, str]]:
    lookup: dict[str, tuple[str, str]] = {}
    for kind, table in (("field", _ALIASES), ("combined", _COMBINED_ALIASES)):
        for target, spellings in table.items():
            for spelling in spellings:
                key = normalize_header(spelling)
                if key in lookup and lookup[key] != (kind, target):
                    raise RuntimeError(f"header alias {spelling!r} is ambiguous")
                lookup[key] = (kind, target)
    return lookup


HEADER_LOOKUP = _build_lookup()


def resolve_header(header: str) -> tuple[str, str] | None:
    """('field', canonical) or ('combined', 'fg'|'fg3'|'fg2'|'ft'), or None if unknown."""
    return HEADER_LOOKUP.get(normalize_header(header))


# --- values -----------------------------------------------------------------------------

MISSING_TEXT = {"", "-", "--", "–", "—", "n/a", "na", "null", "none", "nan"}
_COMBINED_VALUE = re.compile(r"\s*(\d+)\s*[-/]\s*(\d+)\s*")


class ValueProblem(ValueError):
    """A value that cannot be read; the message says why and what would work."""


@dataclass(frozen=True)
class Minutes:
    """Minutes played as an interval, so the rounding of the source is respected.

    Box scores record minutes to the second or to the nearest minute (NCAA
    Statisticians' Manual, Sec. 9), so 31 means 30.5-31.5 and 31:12 means 31:11-31:13.
    """

    lo: float
    hi: float
    text: str
    dnp: bool = False

    @property
    def nominal(self) -> float:
        return (self.lo + self.hi) / 2


@dataclass(frozen=True)
class Percent:
    """A supplied percentage as a fraction, with the tolerance its written precision allows."""

    value: float
    tol: float
    text: str


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip().lower() in MISSING_TEXT


def _number_text(value: object, decimal_comma: bool) -> str:
    if isinstance(value, bool):
        raise ValueProblem("expected a number, got true/false")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if not isinstance(value, str):
        raise ValueProblem(f"expected a number, got {type(value).__name__}")
    text = value.strip()
    return text.replace(",", ".") if decimal_comma else text


def parse_count(value: object, *, decimal_comma: bool = False) -> int | None:
    """A whole number (signed, so plus-minus fits); None when the cell is empty."""
    if _is_missing(value):
        return None
    text = _number_text(value, decimal_comma)
    match = re.fullmatch(r"([+-]?)(\d+)(?:\.0+)?", text)
    if match:
        return int(match.group(1) + match.group(2))
    if re.fullmatch(r"[+-]?\d*\.\d+(?:e[+-]?\d+)?", text, flags=re.IGNORECASE):
        raise ValueProblem(
            f"{text} is not a whole number (per-game averages cannot be checked or pooled; "
            "give totals)"
        )
    raise ValueProblem(f"{text!r} is not a number")


def split_made_attempted(value: object) -> tuple[int, int] | None:
    """'5-11' or '5/11' -> (5, 11); None if the value is not in that form."""
    if not isinstance(value, str):
        return None
    match = _COMBINED_VALUE.fullmatch(value)
    return (int(match.group(1)), int(match.group(2))) if match else None


def _decimals(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


def parse_minutes(value: object, *, decimal_comma: bool = False) -> Minutes | None:
    if _is_missing(value):
        return None
    raw = value.strip() if isinstance(value, str) else repr(value)
    low = raw.lower()
    if low.startswith(("dnp", "dnd", "nwt", "did not")):
        return Minutes(0.0, 0.0, raw, dnp=True)
    text = _number_text(value, decimal_comma).lower()
    if match := re.fullmatch(r"(\d+)\+", text):  # "0+": played, but under 30 seconds
        n = int(match.group(1))
        return Minutes(n, n + 0.5, raw)
    if match := re.fullmatch(r"(\d+)-", text):  # "40-": at least 39:30, not the whole game
        n = int(match.group(1))
        return Minutes(max(0.0, n - 0.5), n, raw)
    seconds = None
    if match := re.fullmatch(r"(\d+):([0-5]\d)(?:\.\d+)?", text):
        seconds = 60 * int(match.group(1)) + int(match.group(2))
    elif (match := re.fullmatch(r"pt(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?", text)) and any(
        match.groups()
    ):  # ISO 8601, as NBA.com writes minutes: PT31M12.00S
        seconds = 60 * int(match.group(1) or 0) + float(match.group(2) or 0)
    if seconds is not None:
        return Minutes(max(0.0, (seconds - 1) / 60), (seconds + 1) / 60, raw)
    if re.fullmatch(r"\d+", text):
        n = int(text)
        return Minutes(max(0.0, n - 0.5), n + 0.5, raw)
    if re.fullmatch(r"\d*\.\d+", text):
        v, unit = float(text), 10.0 ** -_decimals(text)
        return Minutes(max(0.0, v - unit), v + unit, raw)
    raise ValueProblem(f"{raw!r} is not a minutes value (use 31, 31.5, 31:12, 0+ or DNP)")


def parse_percent(value: object, *, decimal_comma: bool = False) -> Percent | None:
    """45.5, 45.5%, 45 and .455 all mean 45.5 % (45 %); the tolerance is one unit
    in the last written digit, which covers both rounding and truncation."""
    if _is_missing(value):
        return None
    raw = value.strip() if isinstance(value, str) else str(value)
    text = _number_text(value, decimal_comma)
    has_sign = text.endswith("%")
    text = text.rstrip("%").strip()
    if not re.fullmatch(r"\d+(?:\.\d*)?|\.\d+", text):
        raise ValueProblem(f"{raw!r} is not a percentage")
    number, unit = float(text), 10.0 ** -_decimals(text)
    if has_sign or "." not in text or number > 1:
        return Percent(number / 100, unit / 100, raw)
    return Percent(number, unit, raw)


# --- model ------------------------------------------------------------------------------


@dataclass
class Row:
    row_type: str
    label: str
    source: str
    name: str | None = None
    counts: dict[str, int] = field(default_factory=dict)
    minutes: Minutes | None = None
    pcts: dict[str, Percent] = field(default_factory=dict)
    gp: int | None = None
    headers: dict[str, str] = field(default_factory=dict)
    derived: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def get(self, name: str) -> int | None:
        return self.counts.get(name)

    def has(self, *names: str) -> bool:
        return all(name in self.counts for name in names)

    def cells(self, *names: str) -> list[Cell]:
        """Cells for the named columns; a derived column points to the cells it came from."""
        out = []
        for name in names:
            for column in self.derived.get(name, (name,)):
                out.append(Cell(self.label, column, self.source, self.headers.get(column, "")))
        return out


@dataclass
class Game:
    id: str
    rows: list[Row] = field(default_factory=list)
    overtimes: int | None = None
    date: str | None = None

    def first(self, row_type: str) -> Row | None:
        return next((row for row in self.rows if row.row_type == row_type), None)

    @property
    def player(self) -> Row | None:
        return self.first("player")

    @property
    def team(self) -> Row | None:
        return self.first("team")

    @property
    def opponent(self) -> Row | None:
        return self.first("opponent")

    @property
    def unassigned(self) -> Row | None:
        return self.first("unassigned")

    @property
    def roster(self) -> list[Row]:
        return [row for row in self.rows if row.row_type == "roster"]

    @property
    def members(self) -> list[Row]:
        """The rows that add up to the team totals."""
        return [row for row in self.rows if row.row_type in MEMBER_TYPES]

    @property
    def full_box(self) -> bool:
        """True when teammates' rows are given, so column sums can be checked."""
        return any(row.row_type == "roster" for row in self.rows)


@dataclass
class BoxScore:
    games: list[Game]
    league: str | None = None
    provenance: dict | None = None
    extras: dict = field(default_factory=dict)  # declared_role, external, context, take

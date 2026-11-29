"""Pool a player's games: counts are summed, never averaged (SPEC F1).

A rate is computed once, from the pooled counts. Pooling works on three scopes,
so that a metric only uses games that have every row it needs:

- player    every game with a player row (DNP rows are left out)
- team      the games that also have team totals
- opponent  the games that also have opponent totals

The rest of the team is the team total minus the player and the TEAM line, game
by game, so it is available from privacy-minimal input.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from glueguy.leagues import League
from glueguy.schema import COUNT_FIELDS, SIGNED_FIELDS, BoxScore, Game, Minutes, Row
from glueguy.validate import PLAYERS_ON_COURT, game_gp, resolve_overtimes

POOLED_FIELDS = COUNT_FIELDS + SIGNED_FIELDS
SCOPES = ("player", "team", "opponent")


@dataclass
class Line:
    """Pooled counting statistics of one kind of row over the games of a scope."""

    label: str
    games: list[str]
    counts: dict[str, int] = field(default_factory=dict)
    minutes: float | None = None
    games_played: int = 0
    missing: dict[str, list[str]] = field(default_factory=dict)  # field -> games without it
    notes: list[str] = field(default_factory=list)

    def get(self, name: str) -> float | None:
        if name == "min":
            return self.minutes
        if name == "games":
            return float(self.games_played) if self.games_played else None
        value = self.counts.get(name)
        return None if value is None else float(value)

    def to_dict(self) -> dict:
        out: dict = {"games": self.games_played, "min": self.minutes, **self.counts}
        if self.missing:
            out["missing"] = self.missing
        if self.notes:
            out["notes"] = self.notes
        return out


@dataclass
class _Part:
    """One game's contribution to a line."""

    game: str
    counts: dict[str, int]
    minutes: float | None
    gp: int
    note: str | None = None


@dataclass
class Scope:
    name: str
    games: list[str]
    lines: dict[str, Line]  # "p" player, "t" team, "o" opponent, "r" rest of the team


@dataclass
class Pooled:
    scopes: dict[str, Scope]
    notes: list[str]


def row_counts(row: Row) -> dict[str, int]:
    """A row's counts, completed from the identities REB = ORB + DRB and 2P = FG - 3P."""
    counts = {name: value for name, value in row.counts.items() if name in POOLED_FIELDS}
    if "reb" not in counts and "orb" in counts and "drb" in counts:
        counts["reb"] = counts["orb"] + counts["drb"]
    for two, total, three in (("fg2m", "fgm", "fg3m"), ("fg2a", "fga", "fg3a")):
        if two not in counts and total in counts and three in counts:
            counts[two] = counts[total] - counts[three]
    return counts


def _nominal(minutes: Minutes | None) -> float | None:
    return None if minutes is None else minutes.nominal


def _pool(label: str, parts: list[_Part]) -> Line:
    line = Line(label, [part.game for part in parts], games_played=sum(p.gp for p in parts))
    present = set().union(*(part.counts for part in parts)) if parts else set()
    for name in POOLED_FIELDS:
        if name not in present:
            continue
        absent = [part.game for part in parts if name not in part.counts]
        if absent:
            line.missing[name] = absent
        else:
            line.counts[name] = sum(part.counts[name] for part in parts)
    minutes = [part.minutes for part in parts]
    if parts and all(m is not None for m in minutes):
        line.minutes = sum(minutes)
    elif any(m is not None for m in minutes):
        line.missing["min"] = [part.game for part in parts if part.minutes is None]
    line.notes = [part.note for part in parts if part.note]
    return line


def _totals_part(game: Game, row: Row, league: League | None) -> _Part:
    """Team or opponent totals; their minutes follow from the game length if not given."""
    minutes, note = _nominal(row.minutes), None
    if minutes is None and league is not None:
        overtimes, how, _ = resolve_overtimes(game, league)
        minutes = float(
            PLAYERS_ON_COURT * league.game_minutes(overtimes=overtimes, games=game_gp(game))
        )
        note = (
            f"game {game.id}: {row.label} minutes taken as {minutes:g}, from the game length "
            f"({overtimes} overtime(s), {how})"
        )
    return _Part(game.id, row_counts(row), minutes, game_gp(game), note)


def _rest_part(game: Game, player: _Part, team: _Part) -> _Part:
    """Teammates: team totals minus the player and minus the TEAM line."""
    team_line = row_counts(game.unassigned) if game.unassigned is not None else {}
    counts = {
        name: total - player.counts[name] - team_line.get(name, 0)
        for name, total in team.counts.items()
        if name in player.counts and name != "plus_minus"
    }
    minutes = None
    if team.minutes is not None and player.minutes is not None:
        minutes = team.minutes - player.minutes
    return _Part(game.id, counts, minutes, team.gp)


def pool_box(box: BoxScore, league: League | None) -> Pooled:
    notes: list[str] = []
    played: list[Game] = []
    for game in box.games:
        player = game.player
        if player is None:
            continue
        if player.minutes is not None and player.minutes.dnp:
            notes.append(f"game {game.id}: the player did not play (DNP); left out")
            continue
        played.append(game)
    with_team = [game for game in played if game.team is not None]
    with_opponent = [game for game in with_team if game.opponent is not None]
    for games, what in ((with_team, "team"), (with_opponent, "opponent")):
        if games and len(games) < len(played):
            notes.append(
                f"{what}-based metrics use {len(games)} of {len(played)} games; "
                f"the others have no {what} totals"
            )

    scopes: dict[str, Scope] = {}
    for name, games in (("player", played), ("team", with_team), ("opponent", with_opponent)):
        if not games:
            continue
        players = [
            _Part(g.id, row_counts(g.player), _nominal(g.player.minutes), g.player.gp or game_gp(g))
            for g in games
        ]
        lines = {"p": _pool("player", players)}
        if name in ("team", "opponent"):
            teams = [_totals_part(g, g.team, league) for g in games]
            lines["t"] = _pool("team", teams)
            rest = [_rest_part(g, p, t) for g, p, t in zip(games, players, teams, strict=True)]
            lines["r"] = _pool("rest of team", rest)
        if name == "opponent":
            lines["o"] = _pool("opponent", [_totals_part(g, g.opponent, league) for g in games])
        scopes[name] = Scope(name, [g.id for g in games], lines)
    return Pooled(scopes, notes)

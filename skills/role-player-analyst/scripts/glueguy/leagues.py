"""League presets: game length, overtime length, players on the court, foul limit.

The values live in data/leagues.toml, where each one cites the rule it comes from.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from functools import cache
from importlib import resources

VALUE_FIELDS = ("periods", "period_minutes", "overtime_minutes", "players_on_court", "foul_limit")


@dataclass(frozen=True)
class League:
    id: str
    label: str
    periods: int
    period_minutes: int
    overtime_minutes: int
    players_on_court: int
    foul_limit: int
    sources: dict[str, str] = field(compare=False)

    @property
    def regulation_minutes(self) -> int:
        return self.periods * self.period_minutes

    def game_minutes(self, overtimes: int = 0, games: int = 1) -> int:
        """Minutes of playing time in `games` games with `overtimes` overtime periods in total."""
        return games * self.regulation_minutes + overtimes * self.overtime_minutes


@cache
def all_leagues() -> dict[str, League]:
    text = resources.files("glueguy").joinpath("data/leagues.toml").read_text(encoding="utf-8")
    raw = tomllib.loads(text)
    leagues = {}
    for league_id, table in raw.items():
        values = {name: int(table[name]) for name in VALUE_FIELDS}
        leagues[league_id] = League(
            id=league_id, label=table["label"], sources=dict(table["sources"]), **values
        )
    return leagues


def normalize_league_id(text: str) -> str:
    return text.strip().lower().replace("-", "_").replace(" ", "_")


def get_league(league_id: str) -> League:
    """Return a preset by id (case-insensitive; '-' and '_' are interchangeable)."""
    leagues = all_leagues()
    key = normalize_league_id(league_id)
    if key not in leagues:
        known = ", ".join(sorted(leagues))
        raise KeyError(f"unknown league {league_id!r} (known presets: {known})")
    return leagues[key]

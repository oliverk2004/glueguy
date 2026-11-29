"""The metric registry: every number the analysis reports, with its formula and source.

Each MetricSpec declares the inputs it reads as tokens: "p.fga" is the player's
FGA, "t.fga" the team's and "o.fga" the opponent's; "min" is minutes and "games"
games played. The capability matrix follows from these declarations, and
evaluation refuses to read an undeclared input, so the matrix cannot drift.

Percentages are stored as fractions (0.457); rendering formats them later.
Sources are listed in docs/PROVENANCE.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from glueguy.aggregate import Line, Pooled
from glueguy.schema import DISPLAY

PCT, RATIO, PER40, PER100, PER_GAME, POSS = "pct", "ratio", "per40", "per100", "per_game", "poss"
GROUPS = {
    "shooting": "Shooting",
    "playmaking": "Ball handling",
    "per40": "Per 40 minutes",
    "rating": "Box-score ratings (per game)",
    "share": "Share of the team while on the court",
    "opponent": "Rebounding, defence and possessions",
    "per100": "Per 100 possessions",
}
SCOPE_OF_PREFIX = {"p": "player", "t": "team", "o": "opponent"}

Reader = Callable[[str], float]


@dataclass(frozen=True)
class MetricSpec:
    id: str
    label: str
    group: str
    unit: str
    decimals: int
    requires: tuple[str, ...]
    formula: str
    source: str
    fn: Callable[[Reader], float] = field(compare=False, repr=False)
    rest: bool = False  # also computed for the rest of the team
    binomial: tuple[str, str] | None = None  # (made, attempts): a Jeffreys interval (P3)
    points: str | None = None  # "ts" or "efg": a delta-method interval (P3)

    @property
    def scope(self) -> str:
        """The widest data the metric needs: player line, team totals or opponent totals."""
        prefixes = {token.split(".", 1)[0] for token in self.requires}
        return "opponent" if "o" in prefixes else "team" if "t" in prefixes else "player"


def token_label(token: str) -> str:
    """'t.fga' -> 'Tm FGA', 'o.drb' -> 'Opp DRB', 'p.games' -> 'G', 'r.pts' -> 'rest PTS'."""
    prefix, name = token.split(".", 1)
    base = "G" if name == "games" else DISPLAY.get(name, name.upper())
    return {"p": "", "t": "Tm ", "o": "Opp ", "r": "rest "}[prefix] + base


SPECS: list[MetricSpec] = []


def _add(*args, **kwargs) -> None:
    SPECS.append(MetricSpec(*args, **kwargs))


# --- shooting (player line) ---------------------------------------------------------------

_add("fg_pct", "Field-goal percentage", "shooting", PCT, 1, ("p.fgm", "p.fga"),
     "FGM / FGA", "NBA.com glossary: FG%",
     lambda v: v("p.fgm") / v("p.fga"), rest=True, binomial=("fgm", "fga"))  # fmt: skip
_add("fg2_pct", "Two-point percentage", "shooting", PCT, 1, ("p.fg2m", "p.fg2a"),
     "2PM / 2PA, with 2PM = FGM - 3PM and 2PA = FGA - 3PA", "NBA.com glossary: 2FG%",
     lambda v: v("p.fg2m") / v("p.fg2a"), rest=True, binomial=("fg2m", "fg2a"))  # fmt: skip
_add("fg3_pct", "Three-point percentage", "shooting", PCT, 1, ("p.fg3m", "p.fg3a"),
     "3PM / 3PA", "NBA.com glossary: 3P%",
     lambda v: v("p.fg3m") / v("p.fg3a"), rest=True, binomial=("fg3m", "fg3a"))  # fmt: skip
_add("ft_pct", "Free-throw percentage", "shooting", PCT, 1, ("p.ftm", "p.fta"),
     "FTM / FTA", "NBA.com glossary: FT%",
     lambda v: v("p.ftm") / v("p.fta"), rest=True, binomial=("ftm", "fta"))  # fmt: skip
_add("efg_pct", "Effective field-goal percentage", "shooting", PCT, 1,
     ("p.fgm", "p.fg3m", "p.fga"), "(FGM + 0.5 * 3PM) / FGA", "NBA.com glossary: eFG%",
     lambda v: (v("p.fgm") + 0.5 * v("p.fg3m")) / v("p.fga"), rest=True, points="efg")  # fmt: skip
_add("ts_pct", "True shooting percentage", "shooting", PCT, 1, ("p.pts", "p.fga", "p.fta"),
     "PTS / (2 * (FGA + 0.44 * FTA))", "NBA.com glossary: TS%",
     lambda v: v("p.pts") / (2 * (v("p.fga") + 0.44 * v("p.fta"))), rest=True,
     points="ts")  # fmt: skip
_add("fg3a_rate", "Three-point attempt rate (3PAr)", "shooting", PCT, 1, ("p.fg3a", "p.fga"),
     "3PA / FGA", "Definition: share of FGA from three, as NBA.com's FTA Rate (FTA / FGA)",
     lambda v: v("p.fg3a") / v("p.fga"), rest=True, binomial=("fg3a", "fga"))  # fmt: skip
_add("fta_rate", "Free-throw attempt rate (FTr)", "shooting", PCT, 1, ("p.fta", "p.fga"),
     "FTA / FGA", "NBA.com glossary: FTA Rate",
     lambda v: v("p.fta") / v("p.fga"), rest=True)  # fmt: skip

# --- ball handling (player line) ----------------------------------------------------------

_add("tov_pct", "Turnover percentage", "playmaking", PCT, 1, ("p.tov", "p.fga", "p.fta"),
     "TOV / (FGA + 0.44 * FTA + TOV)", "Basketball-Reference glossary: TOV%",
     lambda v: v("p.tov") / (v("p.fga") + 0.44 * v("p.fta") + v("p.tov")), rest=True)  # fmt: skip
_add("ast_tov", "Assists per turnover", "playmaking", RATIO, 2, ("p.ast", "p.tov"),
     "AST / TOV", "NBA.com glossary: AST/TO",
     lambda v: v("p.ast") / v("p.tov"), rest=True)  # fmt: skip

# --- per 40 minutes (player line) ---------------------------------------------------------

PER40_STATS = ("pts", "reb", "orb", "drb", "ast", "stl", "blk", "tov", "pf", "fga", "fg3a", "fta")


def _per40(stat: str) -> Callable[[Reader], float]:
    return lambda v: v(f"p.{stat}") * 40 / v("p.min")


for _stat in PER40_STATS:
    _add(f"{_stat}_per40", f"{DISPLAY[_stat]} per 40 minutes", "per40", PER40, 1,
         (f"p.{_stat}", "p.min"), f"{DISPLAY[_stat]} * 40 / MIN",
         "Rate per 40 minutes, built like Basketball-Reference's per-36 minutes",
         _per40(_stat), rest=True)  # fmt: skip

# --- box-score ratings (player line, per game) --------------------------------------------


def _game_score(v: Reader) -> float:
    total = (
        v("p.pts") + 0.4 * v("p.fgm") - 0.7 * v("p.fga") - 0.4 * (v("p.fta") - v("p.ftm"))
        + 0.7 * v("p.orb") + 0.3 * v("p.drb") + v("p.stl") + 0.7 * v("p.ast")
        + 0.7 * v("p.blk") - 0.4 * v("p.pf") - v("p.tov")
    )  # fmt: skip
    return total / v("p.games")


def _eff(v: Reader) -> float:
    plus = v("p.pts") + v("p.reb") + v("p.ast") + v("p.stl") + v("p.blk")
    minus = (v("p.fga") - v("p.fgm")) + (v("p.fta") - v("p.ftm")) + v("p.tov")
    return (plus - minus) / v("p.games")


_add("game_score", "Game Score", "rating", PER_GAME, 1,
     ("p.pts", "p.fgm", "p.fga", "p.fta", "p.ftm", "p.orb", "p.drb", "p.stl", "p.ast",
      "p.blk", "p.pf", "p.tov", "p.games"),
     "(PTS + 0.4 * FGM - 0.7 * FGA - 0.4 * (FTA - FTM) + 0.7 * ORB + 0.3 * DRB + STL "
     "+ 0.7 * AST + 0.7 * BLK - 0.4 * PF - TOV) / G",
     "Basketball-Reference glossary: GmSc (John Hollinger)", _game_score)  # fmt: skip
_add("eff", "Efficiency (EFF)", "rating", PER_GAME, 1,
     ("p.pts", "p.reb", "p.ast", "p.stl", "p.blk", "p.fga", "p.fgm", "p.fta", "p.ftm",
      "p.tov", "p.games"),
     "(PTS + REB + AST + STL + BLK - (FGA - FGM) - (FTA - FTM) - TOV) / G",
     "EFF as printed in NBA and FIBA box scores; secondary source: Wikipedia, "
     "'Efficiency (basketball)'", _eff)  # fmt: skip

# --- share of the team while on the court (+ team totals) -------------------------------


def _on_court(v: Reader) -> float:
    """The player's minutes as a fraction of one player-slot's minutes: MIN / (Tm MIN / 5)."""
    return v("p.min") / (v("t.min") / 5)


def _usg(v: Reader) -> float:
    used = v("p.fga") + 0.44 * v("p.fta") + v("p.tov")
    team_used = v("t.fga") + 0.44 * v("t.fta") + v("t.tov")
    return used / (_on_court(v) * team_used)


class Undefined(Exception):
    """A formula has no meaningful value for this input; the message says why."""


def _ast_pct(v: Reader) -> float:
    teammates_fgm = _on_court(v) * v("t.fgm") - v("p.fgm")
    if teammates_fgm <= 0:  # few minutes and many own field goals: the estimate breaks down
        raise Undefined(
            "undefined: the estimate of teammates' field goals while on the court is not positive"
        )
    return v("p.ast") / teammates_fgm


_add("usg_pct", "Usage percentage", "share", PCT, 1,
     ("p.fga", "p.fta", "p.tov", "p.min", "t.fga", "t.fta", "t.tov", "t.min"),
     "(FGA + 0.44 * FTA + TOV) * (Tm MIN / 5) / (MIN * (Tm FGA + 0.44 * Tm FTA + Tm TOV))",
     "Basketball-Reference glossary: USG%", _usg)  # fmt: skip
_add("ast_pct", "Assist percentage", "share", PCT, 1,
     ("p.ast", "p.fgm", "p.min", "t.fgm", "t.min"),
     "AST / ((MIN / (Tm MIN / 5)) * Tm FGM - FGM)",
     "Basketball-Reference glossary: AST%", _ast_pct)  # fmt: skip

SHARE_STATS = ("fga", "fg3a", "fta", "pts", "reb", "ast", "stl", "blk", "tov")


def _share(stat: str) -> Callable[[Reader], float]:
    return lambda v: v(f"p.{stat}") / (v(f"t.{stat}") * _on_court(v))


for _stat in SHARE_STATS:
    _add(f"{_stat}_share", f"Share of the team's {DISPLAY[_stat]} while on the court", "share",
         PCT, 1, (f"p.{_stat}", "p.min", f"t.{_stat}", "t.min"),
         f"{DISPLAY[_stat]} / (Tm {DISPLAY[_stat]} * MIN / (Tm MIN / 5))",
         "NBA.com glossary: on-court shares (%FGA, %PTS, %STL, ...), estimated from minutes "
         "as in Basketball-Reference's USG%", _share(_stat))  # fmt: skip

# --- rebounding, defence and possessions (+ opponent totals) ----------------------------

POSS_TOKENS = ("t.fga", "t.fta", "t.fgm", "t.orb", "t.drb", "t.tov",
               "o.fga", "o.fta", "o.fgm", "o.orb", "o.drb", "o.tov")  # fmt: skip


def _poss(v: Reader) -> float:
    def side(a: str, b: str) -> float:
        orb_share = v(f"{a}.orb") / (v(f"{a}.orb") + v(f"{b}.drb"))
        missed = v(f"{a}.fga") - v(f"{a}.fgm")
        return v(f"{a}.fga") + 0.4 * v(f"{a}.fta") - 1.07 * orb_share * missed + v(f"{a}.tov")

    return 0.5 * (side("t", "o") + side("o", "t"))


_add("poss", "Possessions (team)", "opponent", POSS, 1, POSS_TOKENS,
     "0.5 * ((Tm FGA + 0.4 * Tm FTA - 1.07 * (Tm ORB / (Tm ORB + Opp DRB)) * (Tm FGA - Tm FGM) "
     "+ Tm TOV) + (Opp FGA + 0.4 * Opp FTA - 1.07 * (Opp ORB / (Opp ORB + Tm DRB)) "
     "* (Opp FGA - Opp FGM) + Opp TOV))",
     "Basketball-Reference glossary: Poss; Kubatko et al. (2007)", _poss)  # fmt: skip
_add("orb_pct", "Offensive rebound percentage", "opponent", PCT, 1,
     ("p.orb", "p.min", "t.min", "t.orb", "o.drb"),
     "ORB * (Tm MIN / 5) / (MIN * (Tm ORB + Opp DRB))", "Basketball-Reference glossary: ORB%",
     lambda v: v("p.orb") / (_on_court(v) * (v("t.orb") + v("o.drb"))))  # fmt: skip
_add("drb_pct", "Defensive rebound percentage", "opponent", PCT, 1,
     ("p.drb", "p.min", "t.min", "t.drb", "o.orb"),
     "DRB * (Tm MIN / 5) / (MIN * (Tm DRB + Opp ORB))", "Basketball-Reference glossary: DRB%",
     lambda v: v("p.drb") / (_on_court(v) * (v("t.drb") + v("o.orb"))))  # fmt: skip
_add("stl_pct", "Steal percentage", "opponent", PCT, 1, ("p.stl", "p.min", "t.min", *POSS_TOKENS),
     "STL * (Tm MIN / 5) / (MIN * Poss)",
     "Basketball-Reference glossary: STL% (the two-team estimate gives Opp Poss = Poss)",
     lambda v: v("p.stl") / (_on_court(v) * _poss(v)))  # fmt: skip
_add("blk_pct", "Block percentage", "opponent", PCT, 1,
     ("p.blk", "p.min", "t.min", "o.fga", "o.fg3a"),
     "BLK * (Tm MIN / 5) / (MIN * (Opp FGA - Opp 3PA))", "Basketball-Reference glossary: BLK%",
     lambda v: v("p.blk") / (_on_court(v) * (v("o.fga") - v("o.fg3a"))))  # fmt: skip

PER100_STATS = ("pts", "reb", "ast", "stl", "blk", "tov", "fga", "fg3a", "fta")


def _per100(stat: str) -> Callable[[Reader], float]:
    return lambda v: v(f"p.{stat}") * 100 / (_poss(v) * _on_court(v))


for _stat in PER100_STATS:
    _add(f"{_stat}_per100", f"{DISPLAY[_stat]} per 100 possessions", "per100", PER100, 1,
         (f"p.{_stat}", "p.min", "t.min", *POSS_TOKENS),
         f"{DISPLAY[_stat]} * 100 / (Poss * MIN / (Tm MIN / 5))",
         "Built from Basketball-Reference's Poss and minute scaling (as in its STL%)",
         _per100(_stat))  # fmt: skip

METRICS: dict[str, MetricSpec] = {spec.id: spec for spec in SPECS}


# --- evaluation ---------------------------------------------------------------------------


@dataclass
class Result:
    value: float | None
    inputs: dict[str, float]
    games: list[str]
    reason: str | None = None  # why there is no value


@dataclass
class MetricOutput:
    spec: MetricSpec
    player: Result
    rest: Result | None = None


class _Missing(Exception):
    def __init__(self, token: str) -> None:
        super().__init__(token)
        self.token = token


def _why_missing(token: str, lines: dict[str, Line]) -> str:
    prefix, name = token.split(".", 1)
    line = lines.get(prefix)
    if line is None:
        return f"needs {SCOPE_OF_PREFIX.get(prefix, prefix)} totals"
    if name in line.missing:
        return f"{token_label(token)} missing in game(s) {', '.join(line.missing[name])}"
    if prefix == "t" and name == "min":
        return "needs team minutes: give team MIN or the league"
    return f"needs {token_label(token)}"


def evaluate(spec: MetricSpec, lines: dict[str, Line]) -> Result:
    """Compute one metric from pooled lines, recording the inputs it read."""
    used: dict[str, float] = {}

    def read(token: str) -> float:
        if token not in spec.requires:
            raise RuntimeError(f"{spec.id} reads {token} but does not declare it")
        prefix, name = token.split(".", 1)
        line = lines.get(prefix)
        value = line.get(name) if line is not None else None
        if value is None:
            raise _Missing(token)
        used[token] = value
        return value

    games = lines["p"].games if "p" in lines else []
    try:
        value = float(spec.fn(read))
    except _Missing as missing:
        return Result(None, used, games, _why_missing(missing.token, lines))
    except ZeroDivisionError:
        return Result(None, used, games, "undefined: a denominator is 0")
    except Undefined as undefined:
        return Result(None, used, games, str(undefined))
    return Result(value, used, games)


SCOPE_MISSING = {
    "player": "no player row to pool",
    "team": "needs team totals",
    "opponent": "needs team and opponent totals",
}


def compute(pooled: Pooled) -> dict[str, MetricOutput]:
    """Every registered metric: a value with its inputs, or the reason it is unavailable."""
    out = {}
    for spec in SPECS:
        scope = pooled.scopes.get(spec.scope)
        if scope is None:
            out[spec.id] = MetricOutput(spec, Result(None, {}, [], SCOPE_MISSING[spec.scope]))
            continue
        result = MetricOutput(spec, evaluate(spec, scope.lines))
        team = pooled.scopes.get("team")
        if spec.rest and team is not None:
            result.rest = evaluate(spec, {**team.lines, "p": team.lines["r"]})
        out[spec.id] = result
    return out

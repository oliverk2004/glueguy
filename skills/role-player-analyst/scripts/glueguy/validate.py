"""Check a box score against basketball's accounting identities before any analysis.

Each identity has a check ID (checks.py) and a source (docs/PROVENANCE.md). An
inconsistent input stops the analysis; the report names every failing check and
the cells involved, and lists the checks that could not run and why.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from glueguy.checks import ERROR, WARNING, Cell, Finding, make_finding
from glueguy.leagues import League, get_league, normalize_league_id
from glueguy.parse import load_path, parse_text
from glueguy.schema import (
    COUNT_FIELDS,
    DISPLAY,
    MADE_ATTEMPTED,
    PCT_FIELDS,
    BoxScore,
    Game,
    Minutes,
    Row,
)

EPS = 1e-6
# Five players per team on the court: the same in every preset (data/leagues.toml).
PLAYERS_ON_COURT = 5


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    run: Counter = field(default_factory=Counter)
    skipped: dict[str, list[str]] = field(default_factory=dict)
    league: str | None = None
    games: int = 0

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == WARNING]

    @property
    def valid(self) -> bool:
        return not self.errors

    def finding_keys(self) -> set:
        return {f.key() for f in self.findings}

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "league": self.league,
            "games": self.games,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "findings": [f.to_dict() for f in self.findings],
            "notes": list(self.notes),
            "checks": {"run": dict(sorted(self.run.items())), "skipped": dict(self.skipped)},
        }


def _fmt_minutes(value: float) -> str:
    seconds = round(value * 60)
    return f"{seconds // 60}:{seconds % 60:02d}"


def game_gp(game: Game) -> int:
    """Games covered by a game entry: 1, or the team's games played for season totals."""
    for row in (game.team, game.opponent):
        if row is not None and row.gp:
            return row.gp
    return max((row.gp for row in game.rows if row.gp), default=1)


def _sum_minutes(rows: list[Row]) -> Minutes | None:
    if not rows or any(row.minutes is None for row in rows):
        return None
    lo = sum(row.minutes.lo for row in rows)
    hi = sum(row.minutes.hi for row in rows)
    return Minutes(lo, hi, f"{_fmt_minutes((lo + hi) / 2)} summed over the player rows")


def resolve_overtimes(game: Game, league: League | None) -> tuple[int, str, str | None]:
    """Overtime periods in a game: given, inferred exactly from team minutes, or assumed 0.

    Returns (overtimes, how, note); `how` is given, inferred, assumed or unknown (no
    league), and `note` explains an inferred overtime (D-013).
    """
    if game.overtimes is not None:
        return game.overtimes, "given", None
    if league is None:
        return 0, "unknown", None
    gp = game_gp(game)
    candidates = [row.minutes for row in (game.team, game.opponent) if row and row.minutes]
    if not candidates and game.full_box:
        summed = _sum_minutes([r for r in game.members if r.row_type != "unassigned"])
        if summed:
            candidates.append(summed)
    for minutes in candidates:
        for k in range(0, 10 * gp + 1):
            total = PLAYERS_ON_COURT * league.game_minutes(overtimes=k, games=gp)
            if total > minutes.hi + EPS:
                break
            if total >= minutes.lo - EPS:
                note = None
                if k:
                    note = (
                        f"game {game.id}: overtimes not given; {k} inferred from the "
                        f"team minutes ({minutes.text})"
                    )
                return k, "inferred", note
    return 0, "assumed", None


class _Checker:
    def __init__(self, league: League | None, report: Report) -> None:
        self.league = league
        self.report = report

    # -- bookkeeping -----------------------------------------------------------------------

    def ran(self, check: str) -> None:
        self.report.run[check] += 1

    def skip(self, check: str, reason: str) -> None:
        reasons = self.report.skipped.setdefault(check, [])
        if reason not in reasons:
            reasons.append(reason)

    def fail(self, check: str, game: Game, cells: list[Cell], message: str) -> None:
        self.report.findings.append(make_finding(check, game.id, cells, message))

    # -- overtime --------------------------------------------------------------------------

    def overtimes(self, game: Game) -> tuple[int, str]:
        overtimes, how, note = resolve_overtimes(game, self.league)
        if note:
            self.report.notes.append(note)
        return overtimes, how

    # -- checks ----------------------------------------------------------------------------

    def check_game(self, game: Game) -> None:
        overtimes, how = self.overtimes(game)
        for row in game.rows:
            self.row_checks(game, row, overtimes, how)
        self.col_checks(game, overtimes, how)
        self.cross_checks(game)

    def row_checks(self, game: Game, row: Row, overtimes: int, how: str) -> None:
        name_of = DISPLAY.get
        for name in COUNT_FIELDS:
            value = row.get(name)
            if value is None or name in row.derived:
                continue
            self.ran("row.nonnegative")
            if value < 0:
                self.fail(
                    "row.nonnegative",
                    game,
                    row.cells(name),
                    f"{row.label}: {name_of(name)} is {value}; counts cannot be negative",
                )

        for made, attempted in MADE_ATTEMPTED:
            if row.has(made, attempted):
                self.ran("row.made_le_attempts")
                if row.get(made) > row.get(attempted):
                    self.fail(
                        "row.made_le_attempts",
                        game,
                        row.cells(made, attempted),
                        f"{row.label}: {name_of(made)} {row.get(made)} > "
                        f"{name_of(attempted)} {row.get(attempted)}",
                    )

        for part, whole in (("fg3m", "fgm"), ("fg3a", "fga")):
            if row.has(part, whole):
                self.ran("row.fg3_le_fg")
                if row.get(part) > row.get(whole):
                    self.fail(
                        "row.fg3_le_fg",
                        game,
                        row.cells(part, whole),
                        f"{row.label}: {name_of(part)} {row.get(part)} > "
                        f"{name_of(whole)} {row.get(whole)} (threes are field goals too)",
                    )

        for total, two, three in (("fgm", "fg2m", "fg3m"), ("fga", "fg2a", "fg3a")):
            if row.has(total, two, three) and total not in row.derived:
                self.ran("row.fg_split")
                if row.get(total) != row.get(two) + row.get(three):
                    self.fail(
                        "row.fg_split",
                        game,
                        row.cells(total, two, three),
                        f"{row.label}: {name_of(total)} {row.get(total)} != {name_of(two)} "
                        f"{row.get(two)} + {name_of(three)} {row.get(three)}",
                    )

        self._points(game, row)

        if row.has("reb", "orb", "drb"):
            self.ran("row.reb")
            if row.get("reb") != row.get("orb") + row.get("drb"):
                self.fail(
                    "row.reb",
                    game,
                    row.cells("reb", "orb", "drb"),
                    f"{row.label}: REB {row.get('reb')} != ORB {row.get('orb')} + "
                    f"DRB {row.get('drb')} = {row.get('orb') + row.get('drb')}",
                )

        self._percentages(game, row)

        if row.row_type in ("team", "opponent") and row.has("ast", "fgm"):
            self.ran("row.ast_le_fgm")
            if row.get("ast") > row.get("fgm"):
                self.fail(
                    "row.ast_le_fgm",
                    game,
                    row.cells("ast", "fgm"),
                    f"{row.label}: AST {row.get('ast')} > FGM {row.get('fgm')}; "
                    "at most one assist is credited per field goal",
                )

        if row.row_type in ("player", "roster"):
            self._minutes_and_fouls(game, row, overtimes, how)

    def _points(self, game: Game, row: Row) -> None:
        if row.row_type == "unassigned":
            self.skip("row.pts", "TEAM line: it may hold points credited to no player")
            return
        if not row.has("pts", "fgm", "fg3m", "ftm"):
            if row.has("pts"):
                self.skip("row.pts", f"{row.label}: FGM, 3PM or FTM missing")
            return
        awarded, extra = 0, []
        team_line = game.unassigned
        if row.row_type == "team" and team_line is not None and team_line.has("pts"):
            awarded, extra = team_line.get("pts"), team_line.cells("pts")
        fgm, fg3m, ftm = row.get("fgm"), row.get("fg3m"), row.get("ftm")
        expected = 2 * fgm + fg3m + ftm + awarded
        self.ran("row.pts")
        if row.get("pts") != expected:
            sum_text = f"2*{fgm} + {fg3m} + {ftm}" + (f" + {awarded} (TEAM)" if extra else "")
            hint = ""
            if row.row_type in ("team", "opponent") and not extra:
                hint = (
                    "; in NCAA a field goal scored in the wrong basket is credited to TEAM, "
                    "not a player: add those points on the TEAM (unassigned) row"
                )
            self.fail(
                "row.pts",
                game,
                row.cells("pts", "fgm", "fg3m", "ftm") + extra,
                f"{row.label}: PTS {row.get('pts')} != {sum_text} = {expected}{hint}",
            )

    def _percentages(self, game: Game, row: Row) -> None:
        for pct_name, (made, attempted) in PCT_FIELDS.items():
            pct = row.pcts.get(pct_name)
            if pct is None:
                continue
            if not row.has(made, attempted):
                self.skip("row.pct", f"{DISPLAY[pct_name]} given without makes and attempts")
                continue
            self.ran("row.pct")
            m, a = row.get(made), row.get(attempted)
            cells = row.cells(pct_name, made, attempted)
            if a == 0:
                if pct.value > pct.tol + EPS:
                    self.fail(
                        "row.pct",
                        game,
                        cells,
                        f"{row.label}: {DISPLAY[pct_name]} is {pct.text} but "
                        f"{DISPLAY[attempted]} is 0",
                    )
            elif abs(m / a - pct.value) > pct.tol + EPS:
                self.fail(
                    "row.pct",
                    game,
                    cells,
                    f"{row.label}: {DISPLAY[pct_name]} is {pct.text} but {DISPLAY[made]}/"
                    f"{DISPLAY[attempted]} = {m}/{a} = {100 * m / a:.1f} %",
                )

    def _minutes_and_fouls(self, game: Game, row: Row, overtimes: int, how: str) -> None:
        if self.league is None:
            if row.minutes is not None:
                self.skip("row.min_le_game", "league not set")
            if row.has("pf"):
                self.skip("row.pf_le_limit", "league not set")
            return
        gp = row.gp or game_gp(game)
        if row.minutes is not None:
            limit = self.league.game_minutes(overtimes=overtimes, games=gp)
            self.ran("row.min_le_game")
            if row.minutes.lo > limit + EPS:
                hint = "; if the game went to overtime, set overtimes" if how == "assumed" else ""
                self.fail(
                    "row.min_le_game",
                    game,
                    row.cells("min"),
                    f"{row.label}: MIN {row.minutes.text} is more than the "
                    f"{limit} minutes played ({gp} game(s), {overtimes} overtime(s)){hint}",
                )
        if row.has("pf"):
            limit = self.league.foul_limit * gp
            self.ran("row.pf_le_limit")
            if row.get("pf") > limit:
                self.fail(
                    "row.pf_le_limit",
                    game,
                    row.cells("pf"),
                    f"{row.label}: PF {row.get('pf')} is above the {self.league.label} foul-out "
                    f"limit of {self.league.foul_limit} per game",
                )

    def col_checks(self, game: Game, overtimes: int, how: str) -> None:
        team = game.team
        col_ids = ("col.sum", "col.part_le_whole", "col.minutes", "col.plus_minus")
        if team is None:
            for check in (*col_ids, "col.ast_le_teammate_fgm"):
                self.skip(check, "no team totals row")
            return
        members = game.members
        if game.full_box:
            self._column_sums(game, team, members)
            self.skip("col.part_le_whole", "teammates' rows given: column sums are checked instead")
        else:
            self.skip("col.sum", "no teammates' rows (privacy-minimal input)")
            self._part_le_whole(game, team, members)
        self._team_minutes(game, team, members, overtimes, how)
        self._plus_minus(game, team, members)
        if team.has("fgm"):
            for row in members:
                if row.row_type != "unassigned" and row.has("ast", "fgm"):
                    self.ran("col.ast_le_teammate_fgm")
                    teammates = team.get("fgm") - row.get("fgm")
                    if row.get("ast") > teammates:
                        self.fail(
                            "col.ast_le_teammate_fgm",
                            game,
                            row.cells("ast", "fgm") + team.cells("fgm"),
                            f"{row.label}: AST {row.get('ast')} > teammates' FGM "
                            f"{team.get('fgm')} - {row.get('fgm')} = {teammates}",
                        )

    def _column_sums(self, game: Game, team: Row, members: list[Row]) -> None:
        for name in COUNT_FIELDS:
            if not team.has(name):
                continue
            values, missing = [], False
            for row in members:
                value = row.get(name)
                if value is None and row.row_type == "unassigned":
                    value = 0  # the TEAM line lists only the columns it uses
                if value is None:
                    missing = True
                    break
                values.append(value)
            if missing:
                self.skip("col.sum", f"{DISPLAY[name]} missing in some player rows")
                continue
            self.ran("col.sum")
            total = sum(values)
            if total != team.get(name):
                hint = (
                    "; if some teammates are left out on purpose, leave all of them out"
                    if total < team.get(name)
                    else ""
                )
                self.fail(
                    "col.sum",
                    game,
                    team.cells(name),
                    f"{DISPLAY[name]}: the player rows add up to {total}, but the team total "
                    f"is {team.get(name)} (difference {total - team.get(name):+d}){hint}",
                )
        players = [row for row in members if row.row_type != "unassigned"]
        summed = _sum_minutes(players)
        if team.minutes is not None and summed is not None:
            self.ran("col.sum")
            if summed.hi < team.minutes.lo - EPS or summed.lo > team.minutes.hi + EPS:
                self.fail(
                    "col.sum",
                    game,
                    team.cells("min"),
                    f"MIN: the player rows add up to {summed.text.split()[0]}, but the team "
                    f"total is {team.minutes.text}",
                )

    def _part_le_whole(self, game: Game, team: Row, members: list[Row]) -> None:
        for row in members:
            for name in COUNT_FIELDS:
                if row.has(name) and team.has(name):
                    self.ran("col.part_le_whole")
                    if row.get(name) > team.get(name):
                        self.fail(
                            "col.part_le_whole",
                            game,
                            row.cells(name) + team.cells(name),
                            f"{row.label}: {DISPLAY[name]} {row.get(name)} > team total "
                            f"{team.get(name)}",
                        )
            if row.minutes is not None and team.minutes is not None:
                self.ran("col.part_le_whole")
                if row.minutes.lo > team.minutes.hi + EPS:
                    self.fail(
                        "col.part_le_whole",
                        game,
                        row.cells("min") + team.cells("min"),
                        f"{row.label}: MIN {row.minutes.text} > team total {team.minutes.text}",
                    )

    def _team_minutes(
        self, game: Game, team: Row, members: list[Row], overtimes: int, how: str
    ) -> None:
        if self.league is None:
            self.skip("col.minutes", "league not set")
            return
        gp = game_gp(game)
        expected = PLAYERS_ON_COURT * self.league.game_minutes(overtimes=overtimes, games=gp)
        hint = "; if the game went to overtime, set overtimes" if how == "assumed" else ""
        targets: list[tuple[Minutes, list[Cell], str]] = []
        for row in (team, game.opponent):
            if row is not None and row.minutes is not None:
                targets.append((row.minutes, row.cells("min"), row.label))
        if team.minutes is None and game.full_box:
            summed = _sum_minutes([r for r in members if r.row_type != "unassigned"])
            if summed is not None:
                targets.append((summed, [Cell("rows", "min")], "player rows"))
        if not targets:
            self.skip("col.minutes", "no team minutes")
        for minutes, cells, label in targets:
            self.ran("col.minutes")
            if not minutes.lo - EPS <= expected <= minutes.hi + EPS:
                self.fail(
                    "col.minutes",
                    game,
                    cells,
                    f"{label}: MIN {minutes.text} != {PLAYERS_ON_COURT} players x "
                    f"{expected // PLAYERS_ON_COURT} minutes = {expected} ({gp} game(s), "
                    f"{overtimes} overtime(s)){hint}",
                )

    def _plus_minus(self, game: Game, team: Row, members: list[Row]) -> None:
        opponent = game.opponent
        players = [row for row in members if row.row_type != "unassigned"]
        if not game.full_box:
            self.skip("col.plus_minus", "needs every player's +/- (no teammates' rows)")
            return
        if opponent is None or not team.has("pts") or not opponent.has("pts"):
            self.skip("col.plus_minus", "needs team and opponent points")
            return
        if not all(row.has("plus_minus") for row in players):
            self.skip("col.plus_minus", "+/- missing for some players")
            return
        self.ran("col.plus_minus")
        total = sum(row.get("plus_minus") for row in players)
        margin = team.get("pts") - opponent.get("pts")
        if total != PLAYERS_ON_COURT * margin:
            self.fail(
                "col.plus_minus",
                game,
                [Cell("rows", "plus_minus"), *team.cells("pts"), *opponent.cells("pts")],
                f"the players' +/- add up to {total:+d}, but {PLAYERS_ON_COURT} x the margin "
                f"({team.get('pts')} - {opponent.get('pts')}) = {PLAYERS_ON_COURT * margin:+d}",
            )

    def cross_checks(self, game: Game) -> None:
        team, opponent = game.team, game.opponent
        if team is None or opponent is None:
            for check in (
                "cross.stl_le_opp_tov",
                "cross.blk_le_opp_missed_fga",
                "cross.reb_le_misses",
            ):
                self.skip(check, "needs both team and opponent totals")
            return
        for a, b in ((team, opponent), (opponent, team)):
            if a.has("stl") and b.has("tov"):
                self.ran("cross.stl_le_opp_tov")
                if a.get("stl") > b.get("tov"):
                    self.fail(
                        "cross.stl_le_opp_tov",
                        game,
                        a.cells("stl") + b.cells("tov"),
                        f"{a.label} STL {a.get('stl')} > {b.label} TOV {b.get('tov')}; "
                        "every steal is an opponent turnover",
                    )
            if a.has("blk") and b.has("fga", "fgm"):
                self.ran("cross.blk_le_opp_missed_fga")
                missed = b.get("fga") - b.get("fgm")
                if a.get("blk") > missed:
                    self.fail(
                        "cross.blk_le_opp_missed_fga",
                        game,
                        a.cells("blk") + b.cells("fga", "fgm"),
                        f"{a.label} BLK {a.get('blk')} > {b.label} missed FGA {missed}; "
                        "every blocked shot is a missed field-goal attempt",
                    )
            if a.has("orb", "fga", "fgm", "fta", "ftm") and b.has("drb"):
                self.ran("cross.reb_le_misses")
                misses = (a.get("fga") - a.get("fgm")) + (a.get("fta") - a.get("ftm"))
                rebounds = a.get("orb") + b.get("drb")
                if rebounds > misses:
                    self.fail(
                        "cross.reb_le_misses",
                        game,
                        a.cells("orb") + b.cells("drb") + a.cells("fga", "fgm", "fta", "ftm"),
                        f"{a.label} ORB {a.get('orb')} + {b.label} DRB {b.get('drb')} = "
                        f"{rebounds} > {a.label} missed shots {misses}; every rebound "
                        "follows a missed shot",
                    )


def resolve_league(
    box: BoxScore | None, league_arg: str | None
) -> tuple[League | None, list[Finding]]:
    """The league from the file or the caller; they must agree, and it must be a preset."""
    findings: list[Finding] = []
    given = box.league if box else None
    if given and league_arg and normalize_league_id(given) != normalize_league_id(league_arg):
        findings.append(
            make_finding(
                "schema.league",
                "",
                [Cell("input", "league")],
                f"the file says league {given!r} but {league_arg!r} was requested",
            )
        )
    chosen = given or league_arg
    if not chosen:
        return None, findings
    try:
        return get_league(chosen), findings
    except KeyError as exc:
        findings.append(make_finding("schema.league", "", [Cell("input", "league")], exc.args[0]))
        return None, findings


def validate_box(
    box: BoxScore, league_arg: str | None = None, parse_findings: list[Finding] | None = None
) -> Report:
    report = Report(findings=list(parse_findings or []), games=len(box.games))
    league, league_findings = resolve_league(box, league_arg)
    report.findings.extend(league_findings)
    report.league = league.id if league else None
    if league is None:
        report.notes.append("league not set: the minutes and foul checks are skipped")
    checker = _Checker(league, report)
    for game in box.games:
        checker.check_game(game)
    return report


def validate_text(text: str, kind: str | None = None, league: str | None = None) -> Report:
    box, findings = parse_text(text, kind)
    if box is None:
        return Report(findings=findings)
    return validate_box(box, league, findings)


def load_and_validate(
    path: str | Path, league: str | None = None
) -> tuple[BoxScore | None, Report]:
    """Read and validate a file; the box score is None if it could not be parsed at all.
    Raises OSError if the file cannot be read."""
    box, findings = load_path(path)
    if box is None:
        return None, Report(findings=findings)
    return box, validate_box(box, league, findings)


def validate_path(path: str | Path, league: str | None = None) -> Report:
    """Validate a file. Raises OSError if it cannot be read."""
    return load_and_validate(path, league)[1]

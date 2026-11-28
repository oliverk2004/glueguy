"""Read a box score from JSON (the canonical form) or CSV into the model in schema.py.

Reading does not stop at the first problem. Every problem becomes a schema.*
finding that names the row and column, and the rest of the input is still read,
so the user sees all problems at once.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from glueguy.checks import Cell, Finding, make_finding
from glueguy.schema import (
    COMBINED_FIELDS,
    COUNT_FIELDS,
    DISPLAY,
    GAME_FIELDS,
    MADE_TO_COMBINED,
    PCT_FIELDS,
    ROW_TYPE_ALIASES,
    ROW_TYPES,
    SIGNED_FIELDS,
    SINGLE_TYPES,
    BoxScore,
    Game,
    Row,
    ValueProblem,
    parse_count,
    parse_minutes,
    parse_percent,
    resolve_header,
    split_made_attempted,
)

FORMAT_ID = "glueguy/boxscore-v1"
JSON_TOP_KEYS = {"_provenance", "format", "league", "games"}
JSON_EXTRA_KEYS = {"declared_role", "external", "context", "take"}
JSON_GAME_KEYS = {"game", "id", "date", "overtimes", "rows"}
PROVENANCE_LINE = re.compile(
    r"^#\s*source:\s*(?P<source>[A-Za-z-]+)\s*(?:;\s*ref:\s*(?P<ref>.*\S))?\s*$", re.IGNORECASE
)
META_LINE = re.compile(r"^#\s*(?P<key>[A-Za-z_]+)\s*:\s*(?P<value>.*?)\s*$")


@dataclass
class _RawRow:
    """One row as read, before it is placed in a game."""

    row: Row
    game_fields: dict[str, tuple[str, str]] = field(default_factory=dict)  # name -> (header, value)


class _Reader:
    def __init__(self) -> None:
        self.findings: list[Finding] = []

    def add(self, check: str, game: str, cells: list[Cell], message: str) -> None:
        self.findings.append(make_finding(check, game, cells, message))

    # -- rows ------------------------------------------------------------------------------

    def read_row(
        self, items: list[tuple[str, object]], source: str, game_hint: str, decimal_comma: bool
    ) -> _RawRow | None:
        """Turn (header, value) pairs into a Row; report every problem on the way."""
        targets: list[tuple[str, str, str, object]] = []  # (kind, target, header, value)
        row_type_raw = None
        for header, value in items:
            resolved = resolve_header(str(header))
            if resolved is None:
                if not _blank(value):
                    targets.append(("unknown", str(header), str(header), value))
                continue
            kind, target = resolved
            if kind == "field" and target == "row_type":
                row_type_raw = value
                continue
            targets.append((kind, target, str(header), value))

        row_type = ROW_TYPE_ALIASES.get(str(row_type_raw).strip().lower()) if row_type_raw else None
        if row_type is None:
            shown = "missing" if _blank(row_type_raw) else repr(str(row_type_raw).strip())
            self.add(
                "schema.row_type",
                game_hint,
                [Cell("unknown", "row_type", source, "row_type")],
                f"row type is {shown}; use one of {', '.join(ROW_TYPES)}",
            )
            return None

        row = Row(row_type=row_type, label=row_type, source=source)
        raw = _RawRow(row)

        for kind, target, header, value in targets:
            if kind == "unknown":
                self.add(
                    "schema.unknown_field",
                    game_hint,
                    [Cell(row.label, target, source, header)],
                    f"column {header!r} is not a known statistic and is ignored",
                )
                continue
            if kind == "field" and target in MADE_TO_COMBINED:
                pair = split_made_attempted(value)
                if pair is not None:  # "FG" holding "5-11"
                    kind, target = "combined", MADE_TO_COMBINED[target]
            if kind == "combined":
                made, attempted = COMBINED_FIELDS[target]
                if _blank(value):
                    continue
                pair = split_made_attempted(value)
                if pair is None:
                    self.add(
                        "schema.value",
                        game_hint,
                        [Cell(row.label, made, source, header)],
                        f"{header} = {value!r} is not in made-attempted form such as 5-11",
                    )
                    continue
                if self._claim(row, made, header, game_hint) and self._claim(
                    row, attempted, header, game_hint
                ):
                    row.counts[made], row.counts[attempted] = pair
                continue
            self._read_field(row, raw, target, header, value, source, game_hint, decimal_comma)

        for total, (two, three) in (("fgm", ("fg2m", "fg3m")), ("fga", ("fg2a", "fg3a"))):
            if total not in row.counts and row.has(two, three):  # FIBA lists 2P and 3P only
                row.counts[total] = row.counts[two] + row.counts[three]
                row.derived[total] = (two, three)
        return raw

    def _claim(self, row: Row, name: str, header: str, game_hint: str) -> bool:
        """Record which header sets a field; a second header for the same field is an error."""
        if name in row.headers:
            self.add(
                "schema.column",
                game_hint,
                [Cell(row.label, name, row.source, header)],
                f"{DISPLAY.get(name, name)} is given twice ({row.headers[name]!r} and "
                f"{header!r}); the first one is used",
            )
            return False
        row.headers[name] = header
        return True

    def _read_field(
        self,
        row: Row,
        raw: _RawRow,
        name: str,
        header: str,
        value: object,
        source: str,
        game_hint: str,
        decimal_comma: bool,
    ) -> None:
        if name in GAME_FIELDS:
            if not _blank(value):
                raw.game_fields[name] = (header, str(value).strip())
            return
        if not self._claim(row, name, header, game_hint):
            return
        try:
            if name == "name":
                text = "" if _blank(value) else str(value).strip()
                row.name = text or None
            elif name == "min":
                row.minutes = parse_minutes(value, decimal_comma=decimal_comma)
            elif name in PCT_FIELDS:
                pct = parse_percent(value, decimal_comma=decimal_comma)
                if pct is not None:
                    row.pcts[name] = pct
            elif name == "gp":
                gp = parse_count(value, decimal_comma=decimal_comma)
                if gp is not None and gp < 1:
                    raise ValueProblem(f"games played must be at least 1, got {gp}")
                row.gp = gp
            elif name in COUNT_FIELDS or name in SIGNED_FIELDS:
                number = parse_count(value, decimal_comma=decimal_comma)
                if number is not None:
                    row.counts[name] = number
        except ValueProblem as problem:
            self.add(
                "schema.value",
                game_hint,
                [Cell(row.label, name, source, header)],
                f"{DISPLAY.get(name, header)}: {problem}",
            )

    # -- games -----------------------------------------------------------------------------

    def assemble(
        self, grouped: list[tuple[str, list[_RawRow], dict[str, tuple[str, str]]]]
    ) -> list[Game]:
        """Build games from rows; check game-level fields, duplicate rows and labels."""
        games = []
        for game_id, raws, preset in grouped:
            game = Game(id=game_id)
            fields: dict[str, tuple[str, str, str]] = {
                k: (h, v, "game") for k, (h, v) in preset.items()
            }
            for raw in raws:
                for name, (header, value) in raw.game_fields.items():
                    if name in ("game", "league"):
                        continue  # grouping and the league are handled by the caller
                    if name in fields and _norm(fields[name][1]) != _norm(value):
                        first_header, first_value, where = fields[name]
                        self.add(
                            "schema.game_field",
                            game_id,
                            [Cell(raw.row.label, name, raw.row.source, header)],
                            f"{name} is {value!r} here but {first_value!r} in {where}; "
                            "a game-level field must agree within the game",
                        )
                    else:
                        fields.setdefault(name, (header, value, raw.row.source))
            if "overtimes" in fields:
                header, value, where = fields["overtimes"]
                try:
                    overtimes = parse_count(value)
                    if overtimes is not None and overtimes < 0:
                        raise ValueProblem(f"overtimes cannot be negative, got {overtimes}")
                    game.overtimes = overtimes
                except ValueProblem as problem:
                    self.add(
                        "schema.value",
                        game_id,
                        [Cell("game", "overtimes", where, header)],
                        f"overtimes: {problem}",
                    )
            if "date" in fields:
                game.date = fields["date"][1]

            seen: dict[str, Row] = {}
            roster_count = 0
            for raw in raws:
                row = raw.row
                if row.row_type in SINGLE_TYPES:
                    if row.row_type in seen:
                        self.add(
                            "schema.duplicate_row",
                            game_id,
                            [Cell(row.row_type, "row_type", row.source, "row_type")],
                            f"a second {row.row_type} row in game {game_id} (the first one, "
                            f"at {seen[row.row_type].source}, is used)",
                        )
                        continue
                    seen[row.row_type] = row
                else:
                    roster_count += 1
                    row.label = f"roster:{row.name}" if row.name else f"roster:#{roster_count}"
                game.rows.append(row)
            _dedupe_labels(game)
            games.append(game)
        return games

    def finish(self, games: list[Game]) -> None:
        players = [(game, game.player) for game in games]
        if not any(player for _, player in players):
            self.add("schema.no_player", "", [], "no player row: mark the analysed player's row")
            return
        names = {}
        for game, player in players:
            if player is None:
                self.add(
                    "schema.missing_player_row",
                    game.id,
                    [],
                    f"game {game.id} has no player row; it is left out of the player's totals",
                )
            elif player.name:
                names.setdefault(player.name.strip().casefold(), (game, player))
        if len(names) > 1:
            listed = ", ".join(repr(p.name) for _, p in names.values())
            for game, player in list(names.values())[1:]:
                self.add(
                    "schema.player_name",
                    game.id,
                    [Cell("player", "name", player.source, player.headers.get("name", "name"))],
                    f"the player rows name different players ({listed})",
                )


def _blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _norm(value: str) -> str:
    return value.strip().lower()


def _dedupe_labels(game: Game) -> None:
    counts: dict[str, int] = {}
    for row in game.rows:
        counts[row.label] = counts.get(row.label, 0) + 1
        if counts[row.label] > 1:
            row.label = f"{row.label}#{counts[row.label]}"


def _league_value(reader: _Reader, values: list[tuple[str, str, str]]) -> str | None:
    """One league for the whole input; report conflicting values."""
    first = None
    for value, source, header in values:
        if first is None:
            first = (value, source)
        elif _norm(value) != _norm(first[0]):
            reader.add(
                "schema.league",
                "",
                [Cell("input", "league", source, header)],
                f"league is {value!r} here but {first[0]!r} at {first[1]}",
            )
    return first[0] if first else None


# --- JSON ---------------------------------------------------------------------------------


def parse_json_text(text: str) -> tuple[BoxScore | None, list[Finding]]:
    reader = _Reader()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        reader.add(
            "schema.format",
            "",
            [],
            f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})",
        )
        return None, reader.findings
    if not isinstance(data, dict) or not isinstance(data.get("games"), list):
        reader.add("schema.format", "", [], "expected a JSON object with a 'games' list")
        return None, reader.findings
    if "format" in data and data["format"] != FORMAT_ID:
        reader.add(
            "schema.format",
            "",
            [],
            f"format is {data['format']!r}; this reader supports {FORMAT_ID}",
        )
        return None, reader.findings
    for key in data:
        if key not in JSON_TOP_KEYS | JSON_EXTRA_KEYS:
            reader.add(
                "schema.unknown_field",
                "",
                [Cell("input", key, "top level", key)],
                f"field {key!r} is not known and is ignored",
            )

    leagues: list[tuple[str, str, str]] = []
    if isinstance(data.get("league"), str) and data["league"].strip():
        leagues.append((data["league"].strip(), "top level", "league"))

    grouped = []
    used_ids: set[str] = set()
    for gi, game_obj in enumerate(data["games"]):
        where = f"games[{gi}]"
        if not isinstance(game_obj, dict) or not isinstance(game_obj.get("rows"), list):
            reader.add("schema.format", "", [], f"{where} must be an object with a 'rows' list")
            continue
        game_id = str(game_obj.get("game", game_obj.get("id", gi + 1))).strip() or str(gi + 1)
        if game_id in used_ids:
            reader.add(
                "schema.game_field",
                game_id,
                [Cell("game", "game", where, "game")],
                f"game id {game_id!r} is used twice; this one is renamed",
            )
            game_id = f"{game_id} ({gi + 1})"
        used_ids.add(game_id)
        for key in game_obj:
            if key not in JSON_GAME_KEYS:
                reader.add(
                    "schema.unknown_field",
                    game_id,
                    [Cell("game", key, where, key)],
                    f"game field {key!r} is not known and is ignored",
                )
        preset = {
            name: (name, str(game_obj[name]))
            for name in ("overtimes", "date")
            if name in game_obj and game_obj[name] is not None
        }
        raws = []
        for ri, row_obj in enumerate(game_obj["rows"]):
            source = f"{where}.rows[{ri}]"
            if not isinstance(row_obj, dict):
                reader.add("schema.format", game_id, [], f"{source} must be an object")
                continue
            raw = reader.read_row(list(row_obj.items()), source, game_id, decimal_comma=False)
            if raw is None:
                continue
            if "league" in raw.game_fields:
                header, value = raw.game_fields["league"]
                leagues.append((value, source, header))
            raws.append(raw)
        grouped.append((game_id, raws, preset))

    games = reader.assemble(grouped)
    reader.finish(games)
    provenance = data.get("_provenance") if isinstance(data.get("_provenance"), dict) else None
    extras = {key: data[key] for key in JSON_EXTRA_KEYS if key in data}
    box = BoxScore(games, _league_value(reader, leagues), provenance, extras)
    return box, reader.findings


# --- CSV ----------------------------------------------------------------------------------


def parse_csv_text(text: str) -> tuple[BoxScore | None, list[Finding]]:
    reader = _Reader()
    lines = text.splitlines()
    provenance = None
    leagues: list[tuple[str, str, str]] = []
    start = 0
    while start < len(lines) and (
        not lines[start].strip() or lines[start].lstrip().startswith("#")
    ):
        line = lines[start].strip()
        if match := PROVENANCE_LINE.match(line):
            provenance = {"source": match.group("source").lower()}
            if match.group("ref"):
                provenance["ref"] = match.group("ref")
        elif (match := META_LINE.match(line)) and match.group("key").lower() == "league":
            leagues.append((match.group("value"), f"line {start + 1}", "# league"))
        start += 1
    if start >= len(lines):
        reader.add("schema.format", "", [], "no header row: the CSV has no data")
        return None, reader.findings

    header_line = lines[start]
    delimiter = max((",", ";", "\t"), key=header_line.count)
    decimal_comma = delimiter != ","  # semicolon CSVs come with decimal commas
    records = csv.reader(lines[start:], delimiter=delimiter)
    header = [h.strip() for h in next(records)]
    if not any(resolve_header(h) == ("field", "row_type") for h in header):
        reader.add(
            "schema.format",
            "",
            [],
            "the CSV needs a row_type column (player, roster, unassigned, team, opponent)",
        )
        return None, reader.findings

    order: list[str] = []
    by_game: dict[str, list[_RawRow]] = {}
    for record in records:
        line_no = start + records.line_num
        if not any(cell.strip() for cell in record):
            continue
        if len(record) > len(header):
            reader.add(
                "schema.format",
                "",
                [],
                f"line {line_no} has {len(record)} cells but the header has {len(header)}",
            )
            continue
        cells = record + [""] * (len(header) - len(record))
        game_id = "1"
        for h, value in zip(header, cells, strict=True):
            if resolve_header(h) == ("field", "game") and value.strip():
                game_id = value.strip()
        raw = reader.read_row(
            list(zip(header, cells, strict=True)), f"line {line_no}", game_id, decimal_comma
        )
        if raw is None:
            continue
        if "league" in raw.game_fields:
            h, value = raw.game_fields["league"]
            leagues.append((value, f"line {line_no}", h))
        if game_id not in by_game:
            order.append(game_id)
            by_game[game_id] = []
        by_game[game_id].append(raw)

    games = reader.assemble([(game_id, by_game[game_id], {}) for game_id in order])
    reader.finish(games)
    return BoxScore(games, _league_value(reader, leagues), provenance), reader.findings


# --- files --------------------------------------------------------------------------------


def parse_text(text: str, kind: str | None = None) -> tuple[BoxScore | None, list[Finding]]:
    """Parse JSON or CSV text; `kind` is 'json' or 'csv', or None to sniff."""
    text = text.lstrip("﻿")
    if kind is None:
        kind = "json" if text.lstrip().startswith(("{", "[")) else "csv"
    return parse_json_text(text) if kind == "json" else parse_csv_text(text)


def load_path(path: str | Path) -> tuple[BoxScore | None, list[Finding]]:
    """Read a .json or .csv file (other extensions are sniffed). Raises OSError if unreadable."""
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    suffix = p.suffix.lower()
    kind = "json" if suffix == ".json" else "csv" if suffix in (".csv", ".tsv", ".txt") else None
    return parse_text(text, kind)

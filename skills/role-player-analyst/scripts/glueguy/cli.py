"""Command line for the skill.

    python analyze.py validate <file> [--league L] [--json]
    python analyze.py analyze  <file> [--league L] [-o analysis.json] [--accept]
    python analyze.py explain  [<metric> [<file>]] [--league L]
    python analyze.py render   <analysis.json> [<draft.md>] [--lang en|fi]

Exit codes:
    0  the input is consistent (warnings allowed): analysis may follow
    2  the input is inconsistent: show the findings and ask the user; do not analyse
       (`analyze --accept` analyses anyway, and the analysis records that it did);
       for `render`: the draft has lint errors
    1  the file could not be read, or the command was wrong
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from glueguy import __version__
from glueguy.checks import CHECKS
from glueguy.metrics import METRICS
from glueguy.render import render as render_draft
from glueguy.report import build_analysis, explain_text, list_text
from glueguy.validate import Report, load_and_validate
from glueguy.wording import LANGUAGES

EXIT_OK, EXIT_UNREADABLE, EXIT_INVALID = 0, 1, 2


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # argparse would exit 2, which means "invalid input"
        self.print_usage(sys.stderr)
        self.exit(EXIT_UNREADABLE, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="analyze.py", description="glueguy: a verifiable box-score analyst.")
    parser.add_argument("--version", action="version", version=f"glueguy {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    league_help = "nba, ncaa_m, ncaa_w or fiba, if the file does not say"

    validate = commands.add_parser(
        "validate", help="check a box score against the accounting identities"
    )
    validate.add_argument("file", help="a .json or .csv box score")
    validate.add_argument("--league", help=league_help)
    validate.add_argument("--json", action="store_true", help="print the report as JSON")

    analyze = commands.add_parser("analyze", help="validate, then compute every metric")
    analyze.add_argument("file", help="a .json or .csv box score")
    analyze.add_argument("--league", help=league_help)
    analyze.add_argument("-o", "--output", type=Path, help="write analysis.json here")
    analyze.add_argument(
        "--accept", action="store_true", help="analyse even if validation fails (recorded)"
    )
    analyze.add_argument(
        "--role", help="declared role: creator, spacer, connector, interior, defensive_specialist"
    )
    analyze.add_argument("--take", help="a claim about the player to check, in quotes")
    analyze.add_argument(
        "--external",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="a rating from elsewhere, e.g. ortg=131 (interpreted, never recomputed)",
    )

    explain = commands.add_parser("explain", help="show a metric's formula, inputs and source")
    explain.add_argument("metric", nargs="?", help="a metric id; leave out to list them")
    explain.add_argument("file", nargs="?", help="a box score to show the inputs used")
    explain.add_argument("--league", help=league_help)

    render = commands.add_parser(
        "render", help="lint a draft, then fill its placeholders and footnotes"
    )
    render.add_argument("analysis", help="analysis.json written by `analyze`")
    render.add_argument("draft", nargs="?", help="the draft (default: standard input)")
    render.add_argument("--lang", choices=LANGUAGES, default="en", help="language of the text")
    render.add_argument("--json", action="store_true", help="print lint errors as JSON")
    return parser


def render_text(report: Report, path: str) -> str:
    lines = [f"glueguy validate: {path}"]
    lines.append(f"league: {report.league or 'not set'} | games: {report.games}")
    for finding in report.findings:
        where = ", ".join(cell.describe() for cell in finding.cells)
        game = f"game {finding.game}" if finding.game else "input"
        lines.append(f"{finding.severity.upper():8}{finding.check:28}{game}: {where}".rstrip(": "))
        lines.append(f"{'':8}{finding.message}")
    for note in report.notes:
        lines.append(f"note: {note}")
    run = sum(1 for check in CHECKS if report.run.get(check))
    skipped = "; ".join(f"{check} ({', '.join(why)})" for check, why in report.skipped.items())
    lines.append(
        f"checks run: {run} of {len(CHECKS)}" + (f"; skipped: {skipped}" if skipped else "")
    )
    errors, warnings = len(report.errors), len(report.warnings)
    if report.valid:
        lines.append(f"result: VALID ({warnings} warning(s)); every check that could run passed")
    else:
        lines.append(
            f"result: INVALID ({errors} error(s), {warnings} warning(s)); fix the input before "
            "analysing it"
        )
    return "\n".join(lines)


def _load(path: str, league: str | None):
    """(box, report), or None after printing why the file cannot be read."""
    try:
        return load_and_validate(path, league)
    except (OSError, UnicodeDecodeError) as exc:
        reason = getattr(exc, "strerror", None) or str(exc)
        print(f"analyze.py: cannot read {path}: {reason}", file=sys.stderr)
        return None


def _validate(args: argparse.Namespace) -> int:
    loaded = _load(args.file, args.league)
    if loaded is None:
        return EXIT_UNREADABLE
    report = loaded[1]
    print(json.dumps(report.to_dict(), indent=2) if args.json else render_text(report, args.file))
    return EXIT_OK if report.valid else EXIT_INVALID


def _parse_external(items: list[str]) -> dict[str, float]:
    out = {}
    for item in items:
        name, sep, value = item.partition("=")
        try:
            out[name.strip().lower()] = float(value)
        except ValueError:
            raise ValueError(f"--external needs NAME=NUMBER, got {item!r}") from None
        if not sep or not name.strip():
            raise ValueError(f"--external needs NAME=NUMBER, got {item!r}")
    return out


def _analyze(args: argparse.Namespace) -> int:
    loaded = _load(args.file, args.league)
    if loaded is None:
        return EXIT_UNREADABLE
    box, report = loaded
    if box is None or (not report.valid and not args.accept):
        print(render_text(report, args.file), file=sys.stderr)
        return EXIT_INVALID
    try:
        external = _parse_external(args.external)
    except ValueError as exc:
        print(f"analyze.py: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    analysis = build_analysis(
        box,
        report,
        args.file,
        accepted=args.accept,
        role=args.role,
        take=args.take,
        external=external,
    )
    text = json.dumps(analysis, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return EXIT_OK


def _render(args: argparse.Namespace) -> int:
    try:
        analysis = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
        if args.draft:
            draft = Path(args.draft).read_text(encoding="utf-8")
        else:
            draft = sys.stdin.buffer.read().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"analyze.py: cannot read the analysis or the draft: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    text, errors = render_draft(draft, analysis, args.lang)
    if errors:
        if args.json:
            print(json.dumps([error.to_dict() for error in errors], indent=2))
        else:
            for error in errors:
                where = f"line {error.line}, col {error.column}" if error.line else "draft"
                print(f"LINT {error.kind:20} {where}: {error.text}  {error.message}")
            print(f"render: {len(errors)} lint error(s); fix the draft and render again")
        return EXIT_INVALID
    sys.stdout.write(text)
    return EXIT_OK


def _explain(args: argparse.Namespace) -> int:
    if args.metric is None:
        print(list_text())
        return EXIT_OK
    if args.metric not in METRICS:
        print(
            f"analyze.py: unknown metric {args.metric!r}; run `explain` to list them",
            file=sys.stderr,
        )
        return EXIT_UNREADABLE
    if args.file is None:
        print(explain_text(args.metric))
        return EXIT_OK
    loaded = _load(args.file, args.league)
    if loaded is None:
        return EXIT_UNREADABLE
    box, report = loaded
    if box is None or not report.valid:
        print(render_text(report, args.file), file=sys.stderr)
        return EXIT_INVALID
    print(explain_text(args.metric, box, report))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # UTF-8 everywhere, also into a Windows pipe
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args(argv)
    handlers = {
        "validate": _validate,
        "analyze": _analyze,
        "explain": _explain,
        "render": _render,
    }
    return handlers[args.command](args)

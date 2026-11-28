"""Command line for the skill: `python analyze.py validate <file> [--league L] [--json]`.

Exit codes:
    0  the input is consistent (warnings allowed): analysis may follow
    2  the input is inconsistent: show the findings and ask the user; do not analyse
    1  the file could not be read, or the command was wrong
"""

from __future__ import annotations

import argparse
import json
import sys

from glueguy import __version__
from glueguy.checks import CHECKS
from glueguy.validate import Report, validate_path

EXIT_OK, EXIT_UNREADABLE, EXIT_INVALID = 0, 1, 2


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # argparse would exit 2, which means "invalid input"
        self.print_usage(sys.stderr)
        self.exit(EXIT_UNREADABLE, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="analyze.py", description="glueguy: a verifiable box-score analyst.")
    parser.add_argument("--version", action="version", version=f"glueguy {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    validate = commands.add_parser(
        "validate", help="check a box score against the accounting identities"
    )
    validate.add_argument("file", help="a .json or .csv box score")
    validate.add_argument("--league", help="nba, ncaa_m, ncaa_w or fiba, if the file does not say")
    validate.add_argument("--json", action="store_true", help="print the report as JSON")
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


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a cp1252 console must not crash on a header
        sys.stdout.reconfigure(errors="backslashreplace")
    args = build_parser().parse_args(argv)
    if args.command == "validate":
        try:
            report = validate_path(args.file, args.league)
        except (OSError, UnicodeDecodeError) as exc:
            reason = getattr(exc, "strerror", None) or str(exc)
            print(f"analyze.py: cannot read {args.file}: {reason}", file=sys.stderr)
            return EXIT_UNREADABLE
        if args.json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            print(render_text(report, args.file))
        return EXIT_OK if report.valid else EXIT_INVALID
    return EXIT_UNREADABLE  # pragma: no cover - argparse requires a command

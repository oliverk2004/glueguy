"""Tests for tools/check_provenance.py (data files must declare their source)."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "check_provenance", ROOT / "tools" / "check_provenance.py"
)
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("anywhere/table.csv", True),
        ("fixtures/game.json", True),
        ("tests/data/lines.jsonl", True),
        ("research/out/summary.json", True),
        ("skills/role-player-analyst/assets/examples/game.json", True),
        ("skills/role-player-analyst/evals/case-a/files/box.json", True),
        ("skills/role-player-analyst/scripts/glueguy/data/rules.json", False),
        (".claude-plugin/plugin.json", False),
        ("docs/notes.md", False),
    ],
)
def test_is_data_file(path, expected):
    assert cp.is_data_file(path) is expected


@pytest.mark.parametrize(
    "header",
    [
        "# source: synthetic",
        "#source:synthetic",
        "# source: public-record; ref: NBA.com box score, 2025-01-01, Team A vs Team B",
    ],
)
def test_valid_csv_headers_pass(header):
    assert cp.check_text("x.csv", f"{header}\nrow_type,pts\nplayer,10\n") is None


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("row_type,pts\nplayer,10\n", "first line"),
        ("# source: scraped\nrow_type,pts\n", "unknown source"),
        ("# source: public-record\nrow_type,pts\n", "requires a non-empty ref"),
        ("", "empty file"),
    ],
)
def test_invalid_csv_headers_fail(text, fragment):
    problem = cp.check_text("x.csv", text)
    assert problem is not None
    assert fragment in problem


def test_json_provenance():
    good = {"_provenance": {"source": "synthetic"}, "games": []}
    assert cp.check_text("fixtures/g.json", json.dumps(good)) is None
    assert "missing" in cp.check_text("fixtures/g.json", json.dumps({"games": []}))
    bad_ref = {"_provenance": {"source": "public-record"}}
    assert "requires" in cp.check_text("fixtures/g.json", json.dumps(bad_ref))
    assert "invalid JSON" in cp.check_text("fixtures/g.json", "{not json")


def test_jsonl_provenance_on_first_line():
    first = json.dumps({"_provenance": {"source": "synthetic"}})
    assert cp.check_text("fixtures/g.jsonl", f"{first}\n{{}}\n") is None
    assert cp.check_text("fixtures/g.jsonl", "{}\n") is not None


def test_run_reports_only_data_files():
    contents = {"a.csv": "no header\n", "docs/readme.md": "anything"}
    failures = cp.run(list(contents), contents.__getitem__)
    assert len(failures) == 1
    assert failures[0].startswith("a.csv:")

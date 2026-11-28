"""The validate command: output, JSON report and exit codes (0 valid, 2 invalid, 1 unreadable)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from glueguy.cli import EXIT_INVALID, EXIT_OK, EXIT_UNREADABLE, main

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent / "data"
ANALYZE = ROOT / "skills" / "role-player-analyst" / "scripts" / "analyze.py"


@pytest.fixture()
def typo_csv(tmp_path: Path) -> Path:
    text = (DATA / "nba_api_style.csv").read_text(encoding="utf-8")
    path = tmp_path / "typo.csv"
    path.write_text(text.replace("Player A,24:30,4,9", "Player A,24:30,4,3"), encoding="utf-8")
    return path


def test_valid_file(capsys):
    assert main(["validate", str(DATA / "nba_api_style.csv")]) == EXIT_OK
    out = capsys.readouterr().out
    assert "league: nba | games: 1" in out
    assert "result: VALID" in out
    assert "col.sum (no teammates' rows (privacy-minimal input))" in out


def test_invalid_file_names_check_row_and_line(typo_csv, capsys):
    assert main(["validate", str(typo_csv)]) == EXIT_INVALID
    out = capsys.readouterr().out
    assert "ERROR   row.made_le_attempts" in out
    assert "player.FGM (line 4), player.FGA (line 4)" in out
    assert "result: INVALID" in out


def test_json_report(typo_csv, capsys):
    assert main(["validate", str(typo_csv), "--json"]) == EXIT_INVALID
    report = json.loads(capsys.readouterr().out)
    assert report["valid"] is False
    checks = {f["check"] for f in report["findings"]}
    assert "row.made_le_attempts" in checks
    cell = report["findings"][0]["cells"][0]
    assert cell["source"] == "line 4"


def test_league_conflict_is_invalid_input(capsys):
    assert main(["validate", str(DATA / "nba_api_style.csv"), "--league", "fiba"]) == EXIT_INVALID
    assert "schema.league" in capsys.readouterr().out


def test_unreadable_file_and_usage_errors_exit_1(tmp_path, capsys):
    assert main(["validate", str(tmp_path / "missing.csv")]) == EXIT_UNREADABLE
    assert "cannot read" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == EXIT_UNREADABLE
    with pytest.raises(SystemExit) as exc:
        main(["validate"])
    assert exc.value.code == EXIT_UNREADABLE


def test_analyze_script_runs_from_any_directory(typo_csv, tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", str(ANALYZE), "validate", str(typo_csv)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == EXIT_INVALID
    assert "row.made_le_attempts" in result.stdout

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


# --- analyze and explain ------------------------------------------------------------------


def test_analyze_writes_every_metric(tmp_path, capsys):
    out = tmp_path / "analysis.json"
    assert main(["analyze", str(DATA / "nba_api_style.csv"), "-o", str(out)]) == EXIT_OK
    analysis = json.loads(out.read_text(encoding="utf-8"))
    assert analysis["format"] == "glueguy/analysis-v0"
    assert analysis["validation"]["valid"] is True
    assert analysis["unavailable"] == {}
    ts = analysis["metrics"]["ts_pct"]
    assert ts["value"] == pytest.approx(11 / 19.76)
    assert ts["inputs"] == {"p.pts": 11, "p.fga": 9, "p.fta": 2}
    assert ts["rest"]["inputs"] == {"r.pts": 96, "r.fga": 77, "r.fta": 17}
    assert analysis["totals"]["rest"]["pts"] == 96


def test_analyze_refuses_invalid_input(typo_csv, capsys):
    assert main(["analyze", str(typo_csv)]) == EXIT_INVALID
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "row.made_le_attempts" in captured.err


def test_analyze_accept_records_that_the_input_was_invalid(typo_csv, capsys):
    assert main(["analyze", str(typo_csv), "--accept"]) == EXIT_OK
    analysis = json.loads(capsys.readouterr().out)
    assert analysis["validation"]["accepted_invalid_input"] is True
    assert analysis["validation"]["errors"] > 0


def test_analyze_lists_unavailable_metrics_with_reasons(tmp_path, capsys):
    path = tmp_path / "player-only.csv"
    path.write_text("row_type,min,fgm,fga,pts\nplayer,20,3,7,6\n", encoding="utf-8")
    assert main(["analyze", str(path), "--league", "fiba"]) == EXIT_OK
    analysis = json.loads(capsys.readouterr().out)
    assert analysis["metrics"]["fg_pct"]["value"] == pytest.approx(3 / 7)
    assert analysis["unavailable"]["usg_pct"] == "needs team totals"


def test_explain(capsys):
    assert main(["explain"]) == EXIT_OK
    listed = capsys.readouterr().out
    assert "ts_pct" in listed and "blk_per100" in listed
    assert main(["explain", "ts_pct"]) == EXIT_OK
    assert "PTS / (2 * (FGA + 0.44 * FTA))" in capsys.readouterr().out
    assert main(["explain", "ts_pct", str(DATA / "nba_api_style.csv")]) == EXIT_OK
    out = capsys.readouterr().out
    assert "player inputs (1 game(s)): PTS = 11, FGA = 9, FTA = 2" in out
    assert "player value: 0.5567 (55.7 %)" in out
    assert main(["explain", "no_such_metric"]) == EXIT_UNREADABLE


def test_analyze_with_role_take_and_external(capsys):
    args = ["analyze", str(DATA / "nba_api_style.csv"), "--role", "spacer",
            "--take", "Bad defender, only a 40% shooter", "--external", "ortg=131"]  # fmt: skip
    assert main(args) == EXIT_OK
    analysis = json.loads(capsys.readouterr().out)
    fired = {flag["rule"] for flag in analysis["flags"]}
    assert {"small_sample_rate", "steals_blocks_as_defense", "rating_name_collision"} <= fired
    assert analysis["role"]["role"] == "spacer"
    assert analysis["take"]["allowed_verdicts"] == [
        "can't tell from a box score",
        "misleading frame",
    ]
    assert 0 < len(analysis["elicit"]) <= 3
    assert analysis["external"] == {"ortg": 131.0}
    assert (
        main(["analyze", str(DATA / "nba_api_style.csv"), "--external", "ortg"]) == EXIT_UNREADABLE
    )


def test_render_command(tmp_path, capsys):
    analysis = tmp_path / "analysis.json"
    assert main(["analyze", str(DATA / "nba_api_style.csv"), "-o", str(analysis)]) == EXIT_OK
    bad, good = tmp_path / "bad.md", tmp_path / "good.md"
    bad.write_text("He made 2 of 5 threes.\n", encoding="utf-8")
    good.write_text("3P% {fg3_pct}, {fg3_pct.wep} [F:small_sample_rate].\n", encoding="utf-8")
    assert main(["render", str(analysis), str(bad)]) == EXIT_INVALID
    out = capsys.readouterr().out
    assert "LINT digit" in out and "LINT missing_high_rule" in out
    assert main(["render", str(analysis), str(good), "--lang", "fi"]) == EXIT_OK
    assert "3P% 40,0 %, yhtä todennäköistä kuin epätodennäköistä [1]." in capsys.readouterr().out
    assert main(["render", str(tmp_path / "missing.json"), str(good)]) == EXIT_UNREADABLE

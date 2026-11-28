"""tools/make_synthetic.py: clean box scores validate clean, and every injected error
yields exactly the expected check IDs and cells (the P1 done-criterion)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from glueguy.checks import CHECKS
from glueguy.validate import validate_text

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look the module up while the class is built
    spec.loader.exec_module(module)
    return module


ms = _load("make_synthetic", ROOT / "tools" / "make_synthetic.py")
cp = _load("check_provenance", ROOT / "tools" / "check_provenance.py")

LEAGUES = ["nba", "ncaa_m", "ncaa_w", "fiba"]
OPTION_SETS = [
    {},
    {"pcts": True},
    {"pcts": True, "pct_style": "fraction"},
    {"split": True},
    {"split": True, "drop_fg_totals": True, "pcts": True},
    {"team_line": False},
    {"overtimes": 2},
]


def text_of(box: dict, fmt: str) -> str:
    return ms.to_csv(box) if fmt == "csv" else ms.to_json(box)


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(0, 10**6),
    league=st.sampled_from(LEAGUES),
    mode=st.sampled_from(ms.MODES),
    games=st.integers(1, 3),
    options=st.sampled_from(OPTION_SETS),
    fmt=st.sampled_from(["json", "csv"]),
)
def test_clean_boxes_validate_clean(seed, league, mode, games, options, fmt):
    box = ms.make_box(seed, league, games, mode, **options)
    report = validate_text(text_of(box, fmt), fmt)
    assert report.findings == [], [f.message for f in report.findings]
    assert report.games == games


@pytest.mark.parametrize("name", sorted(ms.SCENARIOS))
@pytest.mark.parametrize("league", LEAGUES)
@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_injected_error_yields_exactly_the_expected_findings(name, league, seed, fmt):
    box, expected = ms.scenario_box(name, seed, league)
    report = validate_text(text_of(box, fmt), fmt)
    assert report.finding_keys() == expected


def test_every_identity_has_an_isolating_scenario():
    """Each row/col/cross check can be triggered alone, as the only finding."""
    identity_checks = {c for c in CHECKS if c.split(".")[0] in ("row", "col", "cross")}
    for check in identity_checks:
        assert check in ms.SCENARIOS, f"no scenario for {check}"
        _, expected = ms.scenario_box(check)
        assert {found for found, _, _ in expected} == {check}
        assert len(expected) == 1


def test_a_typo_is_seen_by_both_its_row_and_its_column():
    _, expected = ms.scenario_box("typo.pts")
    by_check = {check: cells for check, _, cells in expected}
    assert set(by_check) == {"row.pts", "col.sum"}
    rows = {row for row, _ in by_check["row.pts"]}
    columns = {column for _, column in by_check["col.sum"]}
    assert rows == {"player"} and columns == {"pts"}  # together they point at player.pts


def test_privacy_minimal_boxes_have_no_teammates():
    box = ms.make_box(5, "fiba", 2, "minimal")
    for game in box["games"]:
        assert sorted(row["row_type"] for row in game["rows"]) == ["opponent", "player", "team"]
    report = validate_text(ms.to_json(box), "json")
    assert report.valid and "col.sum" in report.skipped


def test_generator_is_deterministic():
    assert ms.make_box(42, "nba", 2) == ms.make_box(42, "nba", 2)
    assert ms.make_box(42, "nba", 2) != ms.make_box(43, "nba", 2)


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_output_declares_its_provenance(fmt):
    path = "fixtures/synthetic." + fmt
    assert cp.check_text(path, text_of(ms.make_box(1, "ncaa_w"), fmt)) is None


def test_cli_writes_files_and_lists_scenarios(tmp_path, capsys):
    out = tmp_path / "box.csv"
    assert ms.main(["--seed", "3", "--league", "fiba", "--mode", "minimal", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("# source: synthetic\n# league: fiba\n")
    assert validate_text(out.read_text(encoding="utf-8"), "csv").findings == []

    trap = tmp_path / "trap.json"
    assert ms.main(["--inject", "row.reb", "-o", str(trap)]) == 0
    expected = json.loads(capsys.readouterr().err)["expected_findings"]
    assert [e["check"] for e in expected] == ["row.reb"]
    assert {f.check for f in validate_text(trap.read_text(encoding="utf-8"), "json").findings} == {
        "row.reb"
    }

    assert ms.main(["--list-scenarios"]) == 0
    listed = capsys.readouterr().out
    assert all(name in listed for name in ms.SCENARIOS)

"""Property tests for the metrics on synthetic box scores (tools/make_synthetic.py).

- Doubling: pooling a game with a copy of itself changes no rate (only possessions double).
- Bounds: shooting percentages stay in their ranges.
- Structural anchors: weighted by minutes, a team's USG% and every on-court share
  average exactly 20 %, and ORB% / DRB% average the team's rate divided by 5.
- The rest of the team is exactly the sum of the teammates' rows.
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from glueguy.aggregate import pool_box
from glueguy.leagues import get_league
from glueguy.metrics import METRICS, SHARE_STATS, compute
from glueguy.parse import parse_json_text

ROOT = Path(__file__).resolve().parents[1]
if "make_synthetic" in sys.modules:
    ms = sys.modules["make_synthetic"]
else:
    _spec = importlib.util.spec_from_file_location(
        "make_synthetic", ROOT / "tools" / "make_synthetic.py"
    )
    ms = importlib.util.module_from_spec(_spec)
    sys.modules["make_synthetic"] = ms
    _spec.loader.exec_module(ms)

LEAGUES = ["nba", "ncaa_m", "ncaa_w", "fiba"]
seeds = st.integers(0, 10**6)
leagues = st.sampled_from(LEAGUES)


def metrics_of(box: dict) -> dict:
    parsed, findings = parse_json_text(json.dumps(box))
    assert not [f for f in findings if f.severity == "error"]
    return compute(pool_box(parsed, get_league(box["league"])))


def values(box: dict) -> dict[str, float | None]:
    return {key: out.player.value for key, out in metrics_of(box).items()}


@settings(max_examples=40, deadline=None)
@given(seed=seeds, league=leagues, mode=st.sampled_from(["full", "minimal"]))
def test_doubling_changes_no_rate(seed, league, mode):
    single = ms.make_box(seed, league, 1, mode)
    double = copy.deepcopy(single)
    twin = copy.deepcopy(single["games"][0])
    twin["game"] = "2"
    double["games"].append(twin)
    one, two = values(single), values(double)
    for key, value in one.items():
        if value is None:
            assert two[key] is None, key
        elif key == "poss":
            assert two[key] == pytest.approx(2 * value)
        else:
            assert two[key] == pytest.approx(value, rel=1e-9, abs=1e-12), key


@settings(max_examples=60, deadline=None)
@given(seed=seeds, league=leagues, games=st.integers(1, 3))
def test_bounds(seed, league, games):
    found = values(ms.make_box(seed, league, games, "minimal"))
    for key in ("fg_pct", "fg2_pct", "fg3_pct", "ft_pct", "fg3a_rate", "tov_pct"):
        if found[key] is not None:
            assert 0 <= found[key] <= 1, key
    if found["efg_pct"] is not None:
        assert 0 <= found["efg_pct"] <= 1.5
    if found["ts_pct"] is not None:  # an and-one three: 4 points on 1 + 0.44 attempts
        assert 0 <= found["ts_pct"] <= 4 / 2.88
    nonnegative_units = ("per40", "per100", "pct")  # ratings (per game) can be negative
    for key, value in found.items():
        if value is not None and METRICS[key].unit in nonnegative_units:
            assert value >= 0, key


def each_player_as_featured(box: dict):
    """Yield (variant box, row) with each player row of game 1 marked as the player."""
    rows = box["games"][0]["rows"]
    members = [i for i, row in enumerate(rows) if row["row_type"] in ("player", "roster")]
    for i in members:
        variant = copy.deepcopy(box)
        for j in members:
            variant["games"][0]["rows"][j]["row_type"] = "player" if j == i else "roster"
        yield variant, rows[i]


def minutes(text: str) -> float:
    m, s = text.split(":")
    return int(m) + int(s) / 60


@settings(max_examples=25, deadline=None)
@given(seed=seeds, league=leagues)
def test_minutes_weighted_shares_average_twenty_percent(seed, league):
    box = ms.make_box(seed, league, 1, "full", team_line=False)
    rows = box["games"][0]["rows"]
    team = next(r for r in rows if r["row_type"] == "team")
    opponent = next(r for r in rows if r["row_type"] == "opponent")
    slot = minutes(team["min"]) / 5
    keys = ["usg_pct", "orb_pct", "drb_pct"] + [f"{s}_share" for s in SHARE_STATS]
    weighted = dict.fromkeys(keys, 0.0)
    weights = 0.0
    for variant, row in each_player_as_featured(box):
        on_court = minutes(row["min"]) / slot
        found = values(variant)
        weights += on_court
        for key in keys:
            if found[key] is not None:
                weighted[key] += on_court * found[key]
    assert weights == pytest.approx(5)
    assert weighted["usg_pct"] / weights == pytest.approx(0.2)
    for stat in SHARE_STATS:
        if team[stat]:
            assert weighted[f"{stat}_share"] / weights == pytest.approx(0.2), stat
    team_orb = team["orb"] / (team["orb"] + opponent["drb"])
    team_drb = team["drb"] / (team["drb"] + opponent["orb"])
    assert weighted["orb_pct"] / weights == pytest.approx(team_orb / 5)
    assert weighted["drb_pct"] / weights == pytest.approx(team_drb / 5)


@settings(max_examples=40, deadline=None)
@given(seed=seeds, league=leagues, team_line=st.booleans())
def test_rest_of_team_is_the_sum_of_teammates(seed, league, team_line):
    box = ms.make_box(seed, league, 1, "full", team_line=team_line)
    parsed, _ = parse_json_text(json.dumps(box))
    rest = pool_box(parsed, get_league(league)).scopes["team"].lines["r"]
    roster = [r for r in box["games"][0]["rows"] if r["row_type"] == "roster"]
    derived = {"fg2m": ("fgm", "fg3m"), "fg2a": ("fga", "fg3a")}  # 2P = FG - 3P
    for name, value in rest.counts.items():
        if name in roster[0]:
            expected = sum(r[name] for r in roster)
        else:
            total, three = derived[name]
            expected = sum(r[total] - r[three] for r in roster)
        assert value == expected, name
    assert rest.minutes == pytest.approx(sum(minutes(r["min"]) for r in roster))

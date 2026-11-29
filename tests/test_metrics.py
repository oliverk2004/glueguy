"""Every metric, computed by hand on tests/data/nba_api_style.csv, plus pooling and
availability. Expected values are written as plain arithmetic on the fixture's
numbers, independent of glueguy's formulas; each formula's source is in
docs/PROVENANCE.md and in the registry.

The fixture (privacy-minimal, one NBA game):
    Player A  MIN 24:30  FGM 4 FGA 9 3PM 2 3PA 5 FTM 1 FTA 2 ORB 1 DRB 3 REB 4
              AST 2 STL 1 BLK 0 TOV 1 PF 2 PTS 11
    Team A    MIN 240  FGM 40 FGA 86 3PM 12 3PA 33 FTM 15 FTA 19 ORB 9 DRB 34 REB 43
              AST 25 STL 7 BLK 4 TOV 12 PF 18 PTS 107
    Team B    FGM 38 FGA 88 3PM 10 3PA 30 FTM 16 FTA 21 ORB 11 DRB 35 TOV 13
"""

from pathlib import Path

import pytest

from glueguy.aggregate import pool_box
from glueguy.leagues import get_league
from glueguy.metrics import GROUPS, METRICS, PER40_STATS, PER100_STATS, SHARE_STATS, compute
from glueguy.parse import load_path, parse_csv_text
from glueguy.schema import COUNT_FIELDS

DATA = Path(__file__).parent / "data"

# Player, team and opponent numbers from the fixture.
P = dict(min=24.5, fgm=4, fga=9, fg3m=2, fg3a=5, ftm=1, fta=2, orb=1, drb=3, reb=4, ast=2,
         stl=1, blk=0, tov=1, pf=2, pts=11)  # fmt: skip
T = dict(min=240, fgm=40, fga=86, fg3m=12, fg3a=33, ftm=15, fta=19, orb=9, drb=34, reb=43,
         ast=25, stl=7, blk=4, tov=12, pf=18, pts=107)  # fmt: skip
ON = 24.5 / (240 / 5)  # the player's share of one player-slot's minutes
# Possessions, Basketball-Reference's two-team estimate, worked by hand:
# team side 86 + 7.6 - 1.07 * (9 / 44) * 46 + 12 = 95.532273
# opp. side 88 + 8.4 - 1.07 * (11 / 45) * 50 + 13 = 96.322222
POSS = 0.5 * (95.532272727 + 96.322222222)

HAND = {
    "fg_pct": 4 / 9,
    "fg2_pct": 2 / 4,  # (4 - 2) / (9 - 5)
    "fg3_pct": 2 / 5,
    "ft_pct": 1 / 2,
    "efg_pct": 5 / 9,  # (4 + 0.5 * 2) / 9
    "ts_pct": 11 / 19.76,  # 11 / (2 * (9 + 0.44 * 2))
    "fg3a_rate": 5 / 9,
    "fta_rate": 2 / 9,
    "tov_pct": 1 / 10.88,  # 1 / (9 + 0.44 * 2 + 1)
    "ast_tov": 2.0,
    # Game Score: 11 + 1.6 - 6.3 - 0.4 + 0.7 + 0.9 + 1 + 1.4 + 0 - 0.8 - 1
    "game_score": 8.1,
    "eff": 11.0,  # 11 + 4 + 2 + 1 + 0 - 5 - 1 - 1
    "usg_pct": 10.88 / (ON * 106.36),  # (9 + 0.88 + 1) / (ON * (86 + 8.36 + 12))
    "ast_pct": 2 / (ON * 40 - 4),  # 2 / (20.416667 - 4)
    "poss": POSS,
    "orb_pct": 1 / (ON * 44),  # ORB / (ON * (Tm ORB 9 + Opp DRB 35))
    "drb_pct": 3 / (ON * 45),  # DRB / (ON * (Tm DRB 34 + Opp ORB 11))
    "stl_pct": 1 / (ON * POSS),
    "blk_pct": 0.0,  # 0 / (ON * (88 - 30))
}
HAND.update({f"{s}_per40": P[s] * 40 / 24.5 for s in PER40_STATS})
HAND.update({f"{s}_share": P[s] / (T[s] * ON) for s in SHARE_STATS})
HAND.update({f"{s}_per100": P[s] * 100 / (POSS * ON) for s in PER100_STATS})


def nba_metrics():
    box, _ = load_path(DATA / "nba_api_style.csv")
    return compute(pool_box(box, get_league("nba")))


def test_every_metric_has_a_hand_computed_value():
    assert set(HAND) == set(METRICS)


@pytest.mark.parametrize("metric_id", sorted(HAND))
def test_metric_matches_hand_computation(metric_id):
    result = nba_metrics()[metric_id].player
    assert result.reason is None
    assert result.value == pytest.approx(HAND[metric_id], rel=1e-9, abs=1e-12)


def test_hand_values_spot_checks():
    """A few results written out to the digit, as a reader would check them."""
    out = nba_metrics()
    assert round(out["ts_pct"].player.value, 4) == 0.5567
    assert round(out["usg_pct"].player.value, 4) == 0.2004
    assert round(out["poss"].player.value, 2) == 95.93
    assert out["game_score"].player.value == pytest.approx(8.1)


def test_inputs_are_recorded():
    result = nba_metrics()["ts_pct"].player
    assert result.inputs == {"p.pts": 11, "p.fga": 9, "p.fta": 2}
    assert result.games == ["1"]


def test_rest_of_team_is_team_minus_player():
    out = nba_metrics()
    # Teammates: PTS 107 - 11 = 96, FGA 86 - 9 = 77, FTA 19 - 2 = 17, MIN 240 - 24.5 = 215.5
    assert out["ts_pct"].rest.value == pytest.approx(96 / (2 * (77 + 0.44 * 17)))
    assert out["fg3_pct"].rest.value == pytest.approx(10 / 28)
    assert out["pts_per40"].rest.value == pytest.approx(96 * 40 / 215.5)
    assert out["usg_pct"].rest is None  # team shares have no rest-of-team value


def test_fiba_split_columns():
    box, _ = load_path(DATA / "fiba_semicolon.csv")
    out = compute(pool_box(box, get_league("fiba")))
    assert out["fg_pct"].player.value == pytest.approx(3 / 7)  # 2PM-A 2-4, 3PM-A 1-3
    assert out["fg2_pct"].player.value == pytest.approx(2 / 4)
    assert out["ts_pct"].player.value == pytest.approx(9 / (2 * (7 + 0.44 * 2)))


def test_rest_of_team_leaves_out_the_team_line():
    box, _ = load_path(DATA / "statcrew_full_box.csv")
    rest = pool_box(box, get_league("ncaa_m")).scopes["team"].lines["r"]
    roster = [row for row in box.games[0].roster]
    for name in ("orb", "drb", "tov", "pts", "fga"):
        assert rest.counts[name] == sum(row.counts[name] for row in roster), name


# --- pooling ------------------------------------------------------------------------------

TWO_GAMES = """row_type,game,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,1,10,1,1,1,1,0,0,0,1,1,0,0,0,0,1,3
player,2,30,2,10,2,10,2,4,1,2,3,1,1,0,2,2,8
"""


def test_pooled_rates_are_not_averaged_rates():
    box, _ = parse_csv_text(TWO_GAMES)
    out = compute(pool_box(box, get_league("nba")))
    pooled = out["fg3_pct"].player.value
    averaged = (1 / 1 + 2 / 10) / 2
    assert pooled == pytest.approx(3 / 11)  # 3 makes in 11 attempts
    assert averaged == pytest.approx(0.6)
    assert pooled != pytest.approx(averaged)
    # TS% the same way: pooled 11 / (2 * (11 + 0.44 * 4)), not the mean of 1.5 and 0.33
    assert out["ts_pct"].player.value == pytest.approx(11 / (2 * (11 + 0.44 * 4)))


def test_linear_ratings_are_per_game_means():
    box, _ = parse_csv_text(TWO_GAMES)
    out = compute(pool_box(box, get_league("nba")))
    # Game 1: 3 + 0.4 - 0.7 + 0 + 0 + 0.3 + 0 + 0 + 0 - 0.4 - 0 = 2.6
    # Game 2: 8 + 0.8 - 7 - 0.8 + 0.7 + 0.6 + 1 + 0.7 + 0 - 0.8 - 2 = 1.2
    assert out["game_score"].player.value == pytest.approx((2.6 + 1.2) / 2)
    assert out["game_score"].player.inputs["p.games"] == 2


# --- availability -------------------------------------------------------------------------


def reasons(text, league="nba"):
    box, findings = parse_csv_text(text)
    out = compute(pool_box(box, get_league(league) if league else None))
    return {key: value.player.reason for key, value in out.items()}


def test_player_line_only():
    found = reasons("row_type,min,fgm,fga,pts\nplayer,20,3,7,6\n")
    assert found["fg_pct"] is None
    assert found["usg_pct"] == "needs team totals"
    assert found["blk_pct"] == "needs team and opponent totals"
    assert found["ts_pct"] == "needs FTA"


def test_missing_in_one_game_is_named():
    text = "row_type,game,fgm,fga,fta,pts\nplayer,1,3,7,2,8\nplayer,2,2,5,,4\n"
    assert reasons(text)["ts_pct"] == "FTA missing in game(s) 2"


def test_undefined_values_say_so():
    found = reasons("row_type,min,fgm,fga,fg3m,fg3a,pts\nplayer,5,0,0,0,0,0\n")
    assert found["fg_pct"] == "undefined: a denominator is 0"


def test_assist_percentage_is_undefined_when_its_estimate_breaks_down():
    # 4 minutes of a FIBA game: MIN / (Tm MIN / 5) = 4 / 40 = 0.1, and 0.1 * Tm FGM 10 - FGM 3
    # = -2 teammates' field goals while on the court, so there is no meaningful AST%.
    text = "row_type,min,fgm,ast\nplayer,4,3,1\nteam,200,10,6\n"
    found = reasons(text, league="fiba")
    assert found["ast_pct"] == (
        "undefined: the estimate of teammates' field goals while on the court is not positive"
    )


def test_team_minutes_come_from_the_league_when_not_given():
    text = "row_type,min,fga,fta,tov\nplayer,24,9,2,1\nteam,,86,19,12\n"
    assert (
        reasons(text, league=None)["usg_pct"] == "needs team minutes: give team MIN or the league"
    )
    box, _ = parse_csv_text(text)
    pooled = pool_box(box, get_league("nba"))
    assert pooled.scopes["team"].lines["t"].minutes == 240
    assert "from the game length" in pooled.scopes["team"].lines["t"].notes[0]
    assert compute(pooled)["usg_pct"].player.value == pytest.approx(10.88 / (0.5 * 106.36))


def test_dnp_games_are_left_out():
    text = "row_type,game,min,pts\nplayer,1,DNP,\nplayer,2,20,10\n"
    box, _ = parse_csv_text(text)
    pooled = pool_box(box, get_league("nba"))
    assert pooled.scopes["player"].games == ["2"]
    assert pooled.notes == ["game 1: the player did not play (DNP); left out"]


# --- the registry itself ------------------------------------------------------------------


def test_registry_entries_are_complete():
    fields = set(COUNT_FIELDS) | {"min", "games"}
    for spec in METRICS.values():
        assert spec.group in GROUPS
        assert spec.formula and spec.source and spec.label
        for token in spec.requires:
            prefix, name = token.split(".", 1)
            assert prefix in ("p", "t", "o") and name in fields, (spec.id, token)


def test_declared_inputs_are_exactly_the_inputs_read():
    """The capability matrix comes from `requires`; reading anything else raises."""
    for metric_id, output in nba_metrics().items():
        assert set(output.player.inputs) == set(METRICS[metric_id].requires), metric_id

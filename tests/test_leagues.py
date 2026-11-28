"""League presets: every value is cited, and game lengths follow from the rules."""

import pytest

from glueguy.leagues import VALUE_FIELDS, all_leagues, get_league


def test_four_presets():
    assert set(all_leagues()) == {"nba", "ncaa_m", "ncaa_w", "fiba"}


@pytest.mark.parametrize("league_id", sorted(all_leagues()))
def test_every_value_has_a_source(league_id):
    league = all_leagues()[league_id]
    assert league.sources.get("document", "").strip(), "the source document is missing"
    for name in VALUE_FIELDS:
        assert league.sources.get(name, "").strip(), f"{league_id}.{name} has no source"


@pytest.mark.parametrize(
    ("league_id", "regulation", "with_two_overtimes"),
    [("nba", 48, 58), ("ncaa_m", 40, 50), ("ncaa_w", 40, 50), ("fiba", 40, 50)],
)
def test_game_minutes(league_id, regulation, with_two_overtimes):
    league = get_league(league_id)
    assert league.regulation_minutes == regulation
    assert league.game_minutes() == regulation
    assert league.game_minutes(overtimes=2) == with_two_overtimes
    # A span of games: 3 games, one of which had a single overtime.
    assert league.game_minutes(overtimes=1, games=3) == 3 * regulation + 5


def test_values_match_the_rulebooks():
    assert get_league("nba").foul_limit == 6
    for league_id in ("ncaa_m", "ncaa_w", "fiba"):
        assert get_league(league_id).foul_limit == 5
    assert {league.players_on_court for league in all_leagues().values()} == {5}


def test_lookup_is_forgiving_about_case_and_separators():
    assert get_league("NCAA-M").id == "ncaa_m"
    assert get_league(" Fiba ").id == "fiba"


def test_unknown_league_lists_the_presets():
    with pytest.raises(KeyError, match="known presets: fiba, nba, ncaa_m, ncaa_w"):
        get_league("euroleague")

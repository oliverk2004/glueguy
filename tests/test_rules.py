"""Rules, roles, takes and context questions: meta-tests on the data files, and a firing and
a quiet case for every rule (the P4 done-criterion)."""

import pytest

from glueguy.metrics import METRICS
from glueguy.rules import (
    VERDICTS,
    Context,
    _check,
    all_roles,
    all_rules,
    elicit,
    evaluate_role,
    evaluate_rules,
    evaluate_take,
    take_topics,
)

KINDS = {
    "interval_wider_than", "minutes_per_game_below", "external_with_low_usage",
    "composite_cited", "topic_or_role", "plus_minus_few_games", "averaged_percentages",
    "topic", "external_named",
}  # fmt: skip


def ctx(**overrides) -> Context:
    base = dict(metrics={}, minutes=200.0, games=8, external={}, take=None, role=None,
                supplied_percentages={})  # fmt: skip
    base.update(overrides)
    return Context(**base)


def interval(lo, hi):
    return {"value": (lo + hi) / 2, "interval": {"lo": lo, "hi": hi, "level": 0.8}}


# (firing context, quiet context) for every rule.
FIXTURES = {
    "small_sample_rate": (
        ctx(metrics={"fg3_pct": interval(0.17, 0.67)}),  # 2/5
        ctx(metrics={"fg3_pct": interval(0.34, 0.41)}),  # a season of threes
    ),
    "small_minutes_extrapolation": (
        ctx(metrics={"pts_per40": {"value": 21.0}}, minutes=15.0, games=3),
        ctx(metrics={"pts_per40": {"value": 21.0}}, minutes=90.0, games=3),
    ),
    "ortg_low_usage": (
        ctx(metrics={"usg_pct": {"value": 0.11}}, external={"ortg": 131}),
        ctx(metrics={"usg_pct": {"value": 0.24}}, external={"ortg": 131}),
    ),
    "composite_volume_bias": (
        ctx(external={"per": 9.5}),
        ctx(take="He hits his open threes."),
    ),
    "steals_blocks_as_defense": (
        ctx(take="Bad defender: two steals all month."),
        ctx(take="He hits his open threes."),
    ),
    "plus_minus_noise": (
        ctx(take="He was +15, so he helped the team.", games=2),
        ctx(take="He was +15, so he helped the team.", games=40),
    ),
    "average_of_percentages": (
        ctx(metrics={"fg3_pct": {"value": 3 / 11}}, supplied_percentages={"fg3_pct": [1.0, 0.2]}),
        ctx(metrics={"fg3_pct": {"value": 0.30}}, supplied_percentages={"fg3_pct": [0.3, 0.3]}),
    ),
    "linear_role_scaling": (
        ctx(take="Give him a bigger role and he scores 20."),
        ctx(take="He scores efficiently."),
    ),
    "rating_name_collision": (
        ctx(external={"ortg": 131}),
        ctx(external={"usage": 18}),
    ),
}


def test_every_rule_has_a_firing_and_a_quiet_case():
    assert set(FIXTURES) == set(all_rules())
    assert len(all_rules()) == 9


@pytest.mark.parametrize("rule_id", sorted(FIXTURES))
def test_rule_fires_and_stays_quiet(rule_id):
    rule = all_rules()[rule_id]
    fires, quiet = FIXTURES[rule_id]
    assert _check(rule, fires) is not None
    assert _check(rule, quiet) is None


@pytest.mark.parametrize("rule_id", sorted(all_rules()))
def test_rule_data_is_complete(rule_id):
    rule = all_rules()[rule_id]
    assert rule["sources"] and all(s.strip() for s in rule["sources"])
    assert rule["severity"] in ("high", "medium", "low")
    assert rule["condition"]["kind"] in KINDS
    assert rule["interpretation"].strip()
    assert rule["status"] in ("draft", "approved")
    for metric in rule["metrics"]:
        assert metric in METRICS, metric


@pytest.mark.parametrize("role_id", sorted(all_roles()))
def test_role_data_is_complete(role_id):
    role = all_roles()[role_id]
    assert role["signals"] and role["film_checks"] and role["visibility"]
    for signal in role["signals"]:
        assert signal["metric"] in METRICS
        assert signal["expect"] in ("high", "low") and signal["against"] in ("rest", "anchor")
        assert signal["meaning"].strip()
    assert {v["level"] for v in role["visibility"]} <= {"high", "partial", "none"}


def test_five_roles():
    assert set(all_roles()) == {
        "creator",
        "spacer",
        "connector",
        "interior",
        "defensive_specialist",
    }


# --- topics ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bad defender, two steals all month", ["defense"]),
        ("Huono puolustaja", ["defense"]),
        ("He is a 40 percent shooter", ["shooting"]),  # "percent" must not match "per"
        ("His PER is 9", ["rating"]),
        ("Kolmosheitto on hyvä", ["shooting"]),
        ("Hänen keskiarvonsa on 45 %", ["average"]),
        ("Isommassa roolissa hän tekisi 20 pistettä", ["extrapolation"]),
        ("", []),
    ],
)
def test_take_topics(text, expected):
    assert take_topics(text) == expected


# --- roles -----------------------------------------------------------------------------------


def role_signals(metrics, minutes=200.0):
    result = evaluate_role(ctx(role="spacer", metrics=metrics, minutes=minutes))
    return {s["metric"]: s["status"] for s in result["signals"]}


def test_signals_use_probability_against_the_rest():
    found = role_signals(
        {"fg3_pct": {"value": 0.42, "vs_rest": {"prob_above": 0.9, "reference": 0.35}}}
    )
    assert found["fg3_pct"] == "consistent"
    found = role_signals(
        {"fg3_pct": {"value": 0.30, "vs_rest": {"prob_above": 0.1, "reference": 0.35}}}
    )
    assert found["fg3_pct"] == "inconsistent"
    found = role_signals(
        {"fg3_pct": {"value": 0.36, "vs_rest": {"prob_above": 0.5, "reference": 0.35}}}
    )
    assert found["fg3_pct"] == "can't tell"


def test_share_signals_use_the_twenty_percent_anchor():
    assert role_signals({"fg3a_share": {"value": 0.30}})["fg3a_share"] == "consistent"
    assert role_signals({"fg3a_share": {"value": 0.10}})["fg3a_share"] == "inconsistent"
    assert role_signals({"fg3a_share": {"value": 0.21}})["fg3a_share"] == "can't tell"
    assert role_signals({"fg3a_share": {"value": 0.30}}, minutes=20)["fg3a_share"] == "can't tell"


def test_missing_metrics_can_not_tell_and_unknown_roles_say_so():
    assert role_signals({})["fg3_pct"] == "can't tell"
    assert "unknown role" in evaluate_role(ctx(role="point_forward"))["error"]


# --- takes and questions --------------------------------------------------------------------


def test_take_verdicts():
    defense = evaluate_take(ctx(take="Bad defender: two steals all month."), [])
    assert defense["allowed_verdicts"] == ["can't tell from a box score", "misleading frame"]
    small = [{"rule": "small_sample_rate"}]
    shooting = evaluate_take(ctx(take="He is a great shooter."), small)
    assert "supported" not in shooting["allowed_verdicts"]
    plain = evaluate_take(ctx(take="He scores efficiently."), [])
    assert plain["allowed_verdicts"] == list(VERDICTS)
    assert evaluate_take(ctx(), []) is None


def test_elicit_asks_at_most_three_high_severity_first():
    context = ctx(
        metrics={"fg3_pct": interval(0.17, 0.67), "usg_pct": {"value": 0.11}},
        external={"ortg": 131},
        take="Bad defender, he was +15 in two games",
        games=2,
        role="spacer",
    )
    flags = evaluate_rules(context)
    assert [f["severity"] for f in flags] == sorted(
        (f["severity"] for f in flags), key=["high", "medium", "low"].index
    )
    questions = elicit(flags, evaluate_role(context))
    assert len(questions) == 3
    assert questions[0] == all_rules()[flags[0]["rule"]]["questions"][0]


@pytest.mark.parametrize(
    ("text", "found"),
    [("He was +15 tonight", True), ("a -7 night", True), ("went 3-5 from the line", False)],
)
def test_plus_minus_numbers(text, found):
    assert ("plus_minus" in take_topics(text)) is found


def line_of(made: int, attempts: int, metric: str = "fg3_pct") -> dict:
    """A binomial metric as analysis.json holds it: value, Jeffreys interval and inputs."""
    from glueguy.uncertainty import jeffreys_interval

    found = jeffreys_interval(made, attempts)
    made_name, attempts_name = METRICS[metric].binomial
    return {
        "value": made / attempts,
        "interval": {"lo": found.lo, "hi": found.hi, "level": found.level},
        "inputs": {f"p.{made_name}": float(made), f"p.{attempts_name}": float(attempts)},
    }


@pytest.mark.parametrize("made, attempts", [(6, 6), (8, 8), (10, 10), (0, 6), (0, 12), (38, 39)])
def test_small_sample_rate_holds_at_the_edges(made, attempts):
    """A perfect or empty line has a narrow interval only because the rate sits at the edge
    (D-033): 6/6 used to pass as a settled shooter."""
    rule = all_rules()["small_sample_rate"]
    fired = _check(rule, ctx(metrics={"fg3_pct": line_of(made, attempts)}))
    assert fired is not None and fired[0] == ["fg3_pct"]
    assert f"on {attempts} attempts" in fired[1]


@pytest.mark.parametrize(
    "made, attempts, metric",
    [(160, 180, "ft_pct"), (40, 40, "fg3_pct"), (150, 400, "fg3_pct"), (0, 60, "fg3a_rate")],
)
def test_small_sample_rate_quiet_on_enough_attempts(made, attempts, metric):
    rule = all_rules()["small_sample_rate"]
    assert _check(rule, ctx(metrics={metric: line_of(made, attempts, metric)})) is None


def test_the_attempt_floor_follows_from_the_width():
    """The rule's only number is the width; the attempts it implies are computed (D-033)."""
    from glueguy.uncertainty import jeffreys_interval

    width = all_rules()["small_sample_rate"]["condition"]["width"]
    floor = next(n for n in range(1, 200) if jeffreys_interval(n / 2, n).hi
                 - jeffreys_interval(n / 2, n).lo <= width)  # fmt: skip
    assert floor == 40

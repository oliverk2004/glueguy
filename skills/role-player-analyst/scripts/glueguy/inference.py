"""Computed uncertainty for the metrics that have a sampling model (SPEC F4).

- interval: an 80 % interval around the player's value. Shooting percentages are binomial
  (Jeffreys); TS% and eFG% are sums of points over attempts (delta method).
- vs_rest: the rest of the team as a fixed reference (D-021): the probability that the
  player's true value is above it, that probability in words, and for single rates the
  attempts at the current rate before the claim is and stays likely.

The comparison uses the games that have team totals, the same games as the reference.
"""

from __future__ import annotations

from glueguy.aggregate import Line, Pooled
from glueguy.metrics import MetricOutput, MetricSpec, evaluate
from glueguy.uncertainty import (
    attempts_to_confidence,
    delta_interval,
    jeffreys_interval,
    points_se,
    prob_above,
    prob_above_normal,
)
from glueguy.wording import wording

# Attempt types (made, attempts, points each) and the denominator of each points metric.
POINT_MODELS = {
    "ts": (
        (("fg2m", "fg2a", 2.0), ("fg3m", "fg3a", 3.0), ("ftm", "fta", 1.0)),
        lambda line: 2 * (line.get("fga") + 0.44 * line.get("fta")),
    ),
    "efg": ((("fg2m", "fg2a", 1.0), ("fg3m", "fg3a", 1.5)), lambda line: line.get("fga")),
}


def _counts(line: Line, spec: MetricSpec) -> tuple[int, int] | None:
    """(made, attempts), or None when there is no sample or the counts are impossible
    (which only an input accepted despite failing validation can produce)."""
    made, attempts = (line.get(name) for name in spec.binomial)
    if made is None or attempts is None or attempts <= 0 or not 0 <= made <= attempts:
        return None
    return int(made), int(attempts)


def _points_se(line: Line, spec: MetricSpec) -> float | None:
    parts, denominator = POINT_MODELS[spec.points]
    values = [(line.get(m), line.get(a), v) for m, a, v in parts]
    needed = [line.get("fga"), line.get("fta") if spec.points == "ts" else 0.0]
    if any(m is None or a is None for m, a, _ in values) or None in needed:
        return None
    if any(not 0 <= m <= a for m, a, _ in values):  # impossible counts (accepted input)
        return None
    bottom = denominator(line)
    return points_se(values, bottom) if bottom > 0 else None


def _vs_rest(probability: float, reference: float, games: int) -> dict:
    return {
        "reference": reference,
        "games": games,
        "prob_above": probability,
        "wep": wording(probability),
        "wep_below": wording(1.0 - probability),
    }


def uncertainty(output: MetricOutput, pooled: Pooled) -> dict:
    """The interval and the comparison with the rest of the team, for one metric."""
    spec = output.spec
    if spec.binomial is None and spec.points is None:
        return {}
    out: dict = {}
    player = pooled.scopes.get("player")
    if output.player.value is not None and player is not None:
        line = player.lines["p"]
        if spec.binomial is not None:
            counts = _counts(line, spec)
            if counts is not None:
                out["interval"] = jeffreys_interval(*counts).to_dict()
        else:
            se = _points_se(line, spec)
            if se is not None:
                out["interval"] = delta_interval(output.player.value, se).to_dict()

    team = pooled.scopes.get("team")
    rest = output.rest
    if team is None or rest is None or rest.value is None:
        return out
    line, games = team.lines["p"], len(team.games)
    if spec.binomial is not None:
        counts = _counts(line, spec)
        if counts is not None:
            out["vs_rest"] = _vs_rest(prob_above(*counts, rest.value), rest.value, games)
            out["vs_rest"]["more"] = attempts_to_confidence(*counts, rest.value).to_dict()
    else:
        value = evaluate(spec, team.lines).value
        se = _points_se(line, spec)
        if value is not None and se is not None:
            probability = prob_above_normal(value, se, rest.value)
            out["vs_rest"] = _vs_rest(probability, rest.value, games)
    return out

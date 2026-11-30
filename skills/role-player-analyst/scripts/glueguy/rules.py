"""Rules, declared roles, takes and context questions (SPEC F5).

Rules and roles are data (data/rules.toml, data/roles.toml). Conditions are structured:
each has a `kind` handled below, so nothing in the data is evaluated as code. Everything
this module reports comes from computed values; the texts are the maintainer's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from glueguy.datafile import load
from glueguy.metrics import METRICS
from glueguy.uncertainty import jeffreys_interval

VERDICTS = ("supported", "not supported", "can't tell from a box score", "misleading frame")
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
ANCHOR = 0.20  # a player's structural share of the team while on the court (D-019)
BAND = 0.15  # relative margin before a signal counts as consistent or inconsistent (D-025)
MIN_MINUTES = 40.0  # below this, share signals can't tell (D-025)
LIKELY, UNLIKELY = 2 / 3, 1 / 3
MAX_QUESTIONS = 3


@cache
def all_rules() -> dict[str, dict]:
    return {key: value for key, value in load("rules").items() if key != "topics"}


@cache
def topics() -> dict[str, list[str]]:
    return load("rules")["topics"]


@cache
def all_roles() -> dict[str, dict]:
    return load("roles")


def _pattern(keyword: str) -> re.Pattern:
    word = re.escape(keyword.rstrip("*").lower())
    tail = r"\w*" if keyword.endswith("*") else r"(?!\w)"
    return re.compile(rf"(?<!\w){word}{tail}")


def take_topics(text: str | None) -> list[str]:
    """The topics a free-text claim is about, from the keyword lists."""
    if not text:
        return []
    low = text.lower()
    return [
        topic
        for topic, keywords in topics().items()
        if any(_pattern(keyword).search(low) for keyword in keywords)
    ]


@dataclass
class Context:
    """What the rules look at: computed metrics and the user's declarations."""

    metrics: dict  # analysis.json metrics
    minutes: float | None
    games: int
    external: dict[str, float]
    take: str | None
    role: str | None
    supplied_percentages: dict[str, list[float]]  # metric -> the per-game values supplied

    @property
    def topics(self) -> list[str]:
        return take_topics(self.take)


def _external_hits(ctx: Context, names: list[str]) -> list[str]:
    wanted = {name.lower() for name in names}
    return [key for key in ctx.external if key.lower().replace("-", "_") in wanted]


def _pct(value: float) -> str:
    return f"{100 * value:.1f} %"


def _attempts(metric: str, entry: dict) -> float | None:
    """The attempts behind a binomial rate, read from the metric's inputs."""
    spec = METRICS.get(metric)
    if spec is None or spec.binomial is None:
        return None
    return entry.get("inputs", {}).get(f"p.{spec.binomial[1]}")


def _typical_width(attempts: float) -> float:
    """The 80 % interval's width for a rate of one half on these attempts: the widest it gets.

    At 0 % or 100 % the interval narrows because the rate sits at the edge, not because
    the sample is large, so a perfect 6/6 would otherwise pass as settled (D-033).
    """
    found = jeffreys_interval(attempts / 2, attempts)
    return found.hi - found.lo


def _check(rule: dict, ctx: Context) -> tuple[list[str], str] | None:
    """(metrics concerned, computed reason) if the rule fires, else None."""
    cond = rule["condition"]
    kind = cond["kind"]
    topic_hit = [t for t in cond.get("topics", []) if t in ctx.topics]
    if kind == "interval_wider_than":
        wide = []
        for metric in rule["metrics"]:
            entry = ctx.metrics.get(metric, {})
            interval = entry.get("interval")
            if not interval:
                continue
            attempts = _attempts(metric, entry)
            width = interval["hi"] - interval["lo"]
            if attempts:
                width = max(width, _typical_width(attempts))
            if width > cond["width"]:
                span = f"{_pct(interval['lo'])} to {_pct(interval['hi'])}"
                if attempts:
                    span += f" on {attempts:g} attempts"
                wide.append((metric, span))
        if wide:
            text = "; ".join(f"{m}: 80 % interval {s}" for m, s in wide)
            return [m for m, _ in wide], text
        return None
    if kind == "minutes_per_game_below":
        present = [m for m in rule["metrics"] if ctx.metrics.get(m, {}).get("value") is not None]
        if present and ctx.minutes is not None and ctx.games:
            per_game = ctx.minutes / ctx.games
            if per_game < cond["minutes"]:
                return present, f"{per_game:.1f} minutes per game over {ctx.games} game(s)"
        return None
    if kind == "external_with_low_usage":
        hits = _external_hits(ctx, cond["external"])
        if not hits:
            return None
        usage = ctx.metrics.get("usg_pct", {}).get("value")
        if usage is None:
            return ["usg_pct"], f"{hits[0]} given, usage unknown"
        if usage < cond["usage_below"]:
            return ["usg_pct"], f"{hits[0]} given with a usage of {_pct(usage)}"
        return None
    if kind == "composite_cited":
        hits = _external_hits(ctx, cond["external"])
        if hits or topic_hit:
            cited = hits or [f"the take mentions {topic_hit[0]}"]
            return rule["metrics"], ", ".join(cited)
        return None
    if kind == "topic_or_role":
        if topic_hit or ctx.role in cond.get("roles", []):
            why = f"the take is about {topic_hit[0]}" if topic_hit else f"declared role {ctx.role}"
            return rule["metrics"], why
        return None
    if kind == "plus_minus_few_games":
        asked = topic_hit or _external_hits(ctx, ["plus_minus", "+/-"])
        if asked and ctx.games < cond["games_below"]:
            return [], f"plus-minus over {ctx.games} game(s)"
        return None
    if kind == "averaged_percentages":
        for metric in rule["metrics"]:
            supplied = ctx.supplied_percentages.get(metric, [])
            pooled = ctx.metrics.get(metric, {}).get("value")
            if len(supplied) >= 2 and pooled is not None:
                mean = sum(supplied) / len(supplied)
                if abs(mean - pooled) >= cond["gap"]:
                    text = f"{metric}: mean of game values {_pct(mean)}, pooled {_pct(pooled)}"
                    return [metric], text
        if topic_hit:
            return rule["metrics"], "the take mentions an average"
        return None
    if kind == "topic":
        return (rule["metrics"], f"the take mentions {topic_hit[0]}") if topic_hit else None
    if kind == "external_named":
        hits = _external_hits(ctx, cond["external"])
        return ([], f"{', '.join(hits)} given") if hits else None
    raise ValueError(f"unknown condition kind {kind!r}")  # a data error, caught by tests


def evaluate_rules(ctx: Context) -> list[dict]:
    flags = []
    for rule_id, rule in all_rules().items():
        found = _check(rule, ctx)
        if found is None:
            continue
        metrics, reason = found
        flags.append(
            {
                "rule": rule_id,
                "severity": rule["severity"],
                "metrics": metrics,
                "reason": reason,
                "interpretation": rule["interpretation"],
                "film_checks": rule["film_checks"],
                "questions": rule["questions"],
                "sources": rule["sources"],
                "status": rule["status"],
            }
        )
    flags.sort(key=lambda f: SEVERITY_ORDER[f["severity"]])
    return flags


# --- declared roles -----------------------------------------------------------------------


def _signal(signal: dict, ctx: Context) -> dict:
    metric = ctx.metrics.get(signal["metric"])
    out = {**signal, "status": "can't tell", "value": None, "reference": None}
    if metric is None or metric.get("value") is None:
        out["evidence"] = "not computed from this input"
        return out
    value = metric["value"]
    out["value"] = value
    high = signal["expect"] == "high"
    probability = metric.get("vs_rest", {}).get("prob_above")
    if signal["against"] == "rest" and probability is not None:
        out["reference"] = metric["vs_rest"]["reference"]
        claim = probability if high else 1 - probability
        out["status"] = (
            "consistent"
            if claim >= LIKELY
            else "inconsistent"
            if claim <= UNLIKELY
            else "can't tell"
        )
        out["evidence"] = f"P({'above' if high else 'below'} the rest of the team) = {claim:.2f}"
        return out
    reference = ANCHOR if signal["against"] == "anchor" else metric.get("rest", {}).get("value")
    out["reference"] = reference
    if reference is None or reference == 0:
        out["evidence"] = "no reference value"
        return out
    if ctx.minutes is None or ctx.minutes < MIN_MINUTES:
        out["evidence"] = f"under {MIN_MINUTES:g} minutes"
        return out
    ratio = value / reference
    above, below = ratio >= 1 + BAND, ratio <= 1 - BAND
    if (above and high) or (below and not high):
        out["status"] = "consistent"
    elif (below and high) or (above and not high):
        out["status"] = "inconsistent"
    out["evidence"] = f"{ratio:.2f} times the reference"
    return out


def evaluate_role(ctx: Context) -> dict | None:
    if not ctx.role:
        return None
    role = all_roles().get(ctx.role)
    if role is None:
        return {"role": ctx.role, "error": f"unknown role; known: {', '.join(all_roles())}"}
    return {
        "role": ctx.role,
        "label": role["label"],
        "status": role["status"],
        "signals": [_signal(signal, ctx) for signal in role["signals"]],
        "visibility": role["visibility"],
        "film_checks": role["film_checks"],
    }


# --- take and context questions -------------------------------------------------------------


def evaluate_take(ctx: Context, flags: list[dict]) -> dict | None:
    """The topics of the take and the verdicts the evidence allows (D-026)."""
    if not ctx.take:
        return None
    found = ctx.topics
    fired = {flag["rule"] for flag in flags}
    allowed, why = list(VERDICTS), []
    if "defense" in found or "plus_minus" in found:
        allowed = ["can't tell from a box score", "misleading frame"]
        why.append("the box score does not see most of what the take is about")
    elif "small_sample_rate" in fired and {"shooting", "efficiency"} & set(found):
        allowed = ["can't tell from a box score", "misleading frame"]
        why.append("the shooting sample is too small to support or refute the take")
    if {"average_of_percentages", "rating_name_collision"} & fired:
        why.append("the take may rest on a misread number: consider a misleading frame")
    return {"text": ctx.take, "topics": found, "allowed_verdicts": allowed, "why": why}


def elicit(flags: list[dict], role: dict | None) -> list[str]:
    """Up to three context questions, high-severity rules first, then the role's."""
    questions: list[str] = []
    sources = [flag["questions"] for flag in flags]
    if role and "error" not in role:
        sources.append(all_roles()[role["role"]].get("questions", []))
    for batch in sources:
        for question in batch:
            if question not in questions:
                questions.append(question)
    return questions[:MAX_QUESTIONS]

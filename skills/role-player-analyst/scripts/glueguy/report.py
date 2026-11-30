"""The analysis document (analysis.json) and the `explain` text.

P2 fills in the validation summary, the pooled totals and the metrics; P3 adds 80 %
intervals and the comparison with the rest of the team. Later phases add rules and roles
(P4) and the receipt (P5). Every number in the document is computed here; the narrative
will only refer to them.
"""

from __future__ import annotations

import hashlib
import json

from glueguy import __version__
from glueguy.aggregate import pool_box
from glueguy.inference import uncertainty
from glueguy.leagues import get_league
from glueguy.metrics import GROUPS, METRICS, PCT, MetricOutput, Result, compute, token_label
from glueguy.rules import Context, elicit, evaluate_role, evaluate_rules, evaluate_take
from glueguy.schema import BoxScore
from glueguy.validate import Report

ANALYSIS_FORMAT = "glueguy/analysis-v0"
SCOPE_TEXT = {
    "player": "the player's line",
    "team": "the player's line, team totals and minutes",
    "opponent": "the player's line, team and opponent totals and minutes",
}
UNIT_TEXT = {
    "pct": "a fraction (0.457 = 45.7 %)",
    "ratio": "a ratio",
    "per40": "per 40 minutes",
    "per100": "per 100 team possessions while on the court",
    "per_game": "per game",
    "poss": "possessions",
}


def _result_dict(result: Result, rest: bool = False) -> dict:
    inputs = result.inputs
    if rest:  # the rest-of-team line stands where the player's line is in the formula
        inputs = {("r." + k[2:] if k.startswith("p.") else k): v for k, v in inputs.items()}
    out: dict = {"value": result.value, "inputs": inputs, "games": len(result.games)}
    if result.reason:
        out["reason"] = result.reason
    return out


def _metric_dict(output: MetricOutput) -> dict:
    spec = output.spec
    entry = {"label": spec.label, "unit": spec.unit, "decimals": spec.decimals}
    entry.update(_result_dict(output.player))
    if output.rest is not None:
        entry["rest"] = _result_dict(output.rest, rest=True)
    return entry


def _declarations(box: BoxScore, role, take, external) -> tuple:
    """The user's role, take and external ratings: command line first, then the input file."""
    extras = box.extras
    role = role or extras.get("declared_role")
    take = take or extras.get("take")
    merged = {}
    if isinstance(extras.get("external"), dict):
        merged.update({k: v for k, v in extras["external"].items() if isinstance(v, (int, float))})
    merged.update(external or {})
    return role, take, merged


def canonical_input(box: BoxScore, league, role, take, external) -> dict:
    """Everything the analysis depends on, in a form that does not depend on the file format:
    the same box score as CSV or JSON gives the same receipt."""
    games = []
    for game in box.games:
        rows = []
        for row in game.rows:
            fields = {"row_type": row.row_type, "name": row.name, "gp": row.gp}
            fields["min"] = row.minutes.text if row.minutes else None
            fields.update({k: v for k, v in row.counts.items() if k not in row.derived})
            fields.update({k: pct.text for k, pct in row.pcts.items()})
            rows.append({k: v for k, v in fields.items() if v is not None})
        games.append(
            {"game": game.id, "overtimes": game.overtimes, "date": game.date, "rows": rows}
        )
    return {
        "league": league,
        "games": games,
        "declared_role": role,
        "take": take,
        "external": dict(sorted(external.items())),
    }


def input_sha256(canonical: dict) -> str:
    text = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _supplied_percentages(box: BoxScore) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for game in box.games:
        if game.player is not None:
            for name, pct in game.player.pcts.items():
                out.setdefault(name, []).append(pct.value)
    return out


def build_analysis(
    box: BoxScore,
    report: Report,
    source: str,
    *,
    accepted: bool = False,
    role: str | None = None,
    take: str | None = None,
    external: dict[str, float] | None = None,
) -> dict:
    league = get_league(report.league) if report.league else None
    pooled = pool_box(box, league)
    metrics, unavailable = {}, {}
    for metric_id, output in compute(pooled).items():
        reason = output.player.reason or ""
        if output.player.value is None and not reason.startswith("undefined"):
            unavailable[metric_id] = reason
        else:
            metrics[metric_id] = _metric_dict(output)
            metrics[metric_id].update(uncertainty(output, pooled))
    totals = {}
    lines = {"player": ("player", "p"), "team": ("team", "t"), "rest": ("team", "r")}
    lines["opponent"] = ("opponent", "o")
    for name, (scope, key) in lines.items():
        if scope in pooled.scopes:
            totals[name] = pooled.scopes[scope].lines[key].to_dict()
    names = [game.player.name for game in box.games if game.player and game.player.name]
    role, take, external = _declarations(box, role, take, external)
    player_line = pooled.scopes["player"].lines["p"] if "player" in pooled.scopes else None
    ctx = Context(
        metrics=metrics,
        minutes=player_line.minutes if player_line else None,
        games=player_line.games_played if player_line else 0,
        external=external,
        take=take,
        role=role,
        supplied_percentages=_supplied_percentages(box),
    )
    flags = evaluate_rules(ctx)
    role_result = evaluate_role(ctx)
    return {
        "format": ANALYSIS_FORMAT,
        "glueguy": __version__,
        "input": {
            "file": source,
            "league": report.league,
            "games": report.games,
            "player": names[0] if names else None,
        },
        "validation": {
            "valid": report.valid,
            "accepted_invalid_input": accepted and not report.valid,
            "errors": len(report.errors),
            "warnings": len(report.warnings),
            "findings": [finding.to_dict() for finding in report.findings],
            "notes": list(report.notes),
        },
        "pooling": {
            "games": {name: scope.games for name, scope in pooled.scopes.items()},
            "notes": pooled.notes,
        },
        "totals": totals,
        "metrics": metrics,
        "unavailable": unavailable,
        "external": external,
        "flags": flags,
        "role": role_result,
        "take": evaluate_take(ctx, flags),
        "elicit": elicit(flags, role_result),
        "receipt": {
            "glueguy": __version__,
            "analysis_format": ANALYSIS_FORMAT,
            "input_sha256": input_sha256(canonical_input(box, report.league, role, take, external)),
        },
    }


# --- explain ------------------------------------------------------------------------------


def format_value(value: float, unit: str, decimals: int) -> str:
    if unit == PCT:
        return f"{value:.4f} ({100 * value:.{decimals}f} %)"
    return f"{value:.{decimals + 2}f}"


def describe_needs(requires: tuple[str, ...]) -> str:
    parts = []
    for prefix, who in (("p", "player"), ("t", "team"), ("o", "opponent")):
        names = [token_label(t).split(" ", 1)[-1] for t in requires if t.startswith(prefix + ".")]
        if names:
            parts.append(f"{who} {', '.join(dict.fromkeys(names))}")
    return "; ".join(parts)


def _inputs_text(result: Result, rest: bool = False) -> str:
    shown = []
    for token, value in result.inputs.items():
        label = token_label(("r." + token[2:]) if rest and token.startswith("p.") else token)
        shown.append(f"{label} = {value:g}")
    return ", ".join(shown)


def explain_text(metric_id: str, box: BoxScore | None = None, report: Report | None = None) -> str:
    spec = METRICS[metric_id]
    lines = [
        f"{spec.id}: {spec.label} ({GROUPS[spec.group]})",
        f"formula: {spec.formula}",
        f"needs:   {describe_needs(spec.requires)}",
        f"data:    {SCOPE_TEXT[spec.scope]}",
        f"unit:    {UNIT_TEXT[spec.unit]}",
        f"source:  {spec.source}",
    ]
    if box is None or report is None:
        return "\n".join(lines)
    league = get_league(report.league) if report.league else None
    pooled = pool_box(box, league)
    output = compute(pooled)[metric_id]
    for result, rest in ((output.player, False), (output.rest, True)):
        if result is None:
            continue
        who = "rest of team" if rest else "player"
        games = f"{len(result.games)} game(s)"
        if result.value is None:
            lines.append(f"{who}: no value ({result.reason})")
            continue
        lines.append(f"{who} inputs ({games}): {_inputs_text(result, rest)}")
        lines.append(f"{who} value: {format_value(result.value, spec.unit, spec.decimals)}")
    lines.extend(_uncertainty_lines(spec.unit, spec.decimals, uncertainty(output, pooled)))
    return "\n".join(lines)


def _uncertainty_lines(unit: str, decimals: int, found: dict) -> list[str]:
    lines = []
    if "interval" in found:
        interval = found["interval"]
        low = format_value(interval["lo"], unit, decimals)
        high = format_value(interval["hi"], unit, decimals)
        level = round(100 * interval["level"])
        lines.append(f"{level} % interval ({interval['method']}): {low} to {high}")
    if "vs_rest" in found:
        vs = found["vs_rest"]
        reference = format_value(vs["reference"], unit, decimals)
        lines.append(
            f"vs rest of team ({reference}): P(above) = {vs['prob_above']:.3f}, {vs['wep']}"
        )
        more = vs.get("more")
        if more and more["attempts"] is not None:
            rate = format_value(more["rate"], unit, decimals)
            lines.append(
                f"attempts at the current rate ({rate}) before it is and stays likely "
                f"{more['direction']}: {more['attempts']}"
            )
        elif more:
            lines.append(f"attempts to confidence: none ({more['reason']})")
    return lines


def list_text() -> str:
    lines = []
    for group, title in GROUPS.items():
        lines.append(f"{title}:")
        for spec in METRICS.values():
            if spec.group == group:
                lines.append(f"  {spec.id:16} {spec.label}")
    return "\n".join(lines)

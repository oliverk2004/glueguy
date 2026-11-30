"""Render a draft: lint it, fill its placeholders from analysis.json, turn its rule citations
into numbered footnotes and add a receipt (SPEC F6, D-005).

The model writes the narrative with placeholders such as {fg3_pct} or {fg3_pct.wep} and
cites rules as [F:rule_id]. The linter rejects any number the model typed itself, so a
wrong number cannot be written in the first place. The placeholder syntax and the lint
classes are documented in references/narrative-contract.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from glueguy.metrics import METRICS
from glueguy.rules import all_rules
from glueguy.uncertainty import LEVEL
from glueguy.wording import in_language

PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)?)\}")
CITATION = re.compile(r"\[F:([A-Za-z0-9_]+)\]")
QUOTE = re.compile(r"\"([^\"\n]+)\"|“([^”\n]+)”|”([^”\n]+)”")
# Digits that are not statistics: ISO dates, jersey numbers, list markers and the names of
# statistics and units (3P%, 2PA, 3-point, per 40). Everything else must be a placeholder.
ALLOWED_DIGITS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"#\d+\b"),
    re.compile(r"^\s*\d+[.)]\s", re.MULTILINE),
    re.compile(r"(?<![\w.])[23](?:P|PT|FG)(?:M|A|%|Ar)?(?![\w.])", re.IGNORECASE),
    re.compile(r"(?<![\w.])[23]-(?:point|pointer|pointers|pt|pisteen|pisteen\w*)\b", re.IGNORECASE),
    re.compile(r"\bper[- ](?:36|40|48|100)\b", re.IGNORECASE),
    re.compile(r"\band-1\b", re.IGNORECASE),
]
# Words of certainty the narrative may not use while a small-sample flag is active.
CERTAINTY = re.compile(
    r"\b(?:clearly|certain|certainly|definitely|undoubtedly|unquestionably|proves?|proven|"
    r"elite|surely|without (?:a )?doubt|no doubt|selvästi|varma\w*|kiistatta|"
    r"todista\w*|eliitti\w*|ehdottomasti)\b",
    re.IGNORECASE,
)
SMALL_SAMPLE_RULES = ("small_sample_rate", "small_minutes_extrapolation")
CERTAIN_BANDS = ("almost certain", "almost certainly not")
TOTALS = ("player", "team", "rest", "opponent")
METRIC_ATTRS = ("value", "lo", "hi", "interval", "level", "rest", "prob", "wep", "wep_below",
                "more", "games")  # fmt: skip
LINT_CLASSES = (
    "digit",
    "unknown_placeholder",
    "unavailable_metric",
    "rule_not_fired",
    "missing_high_rule",
    "certainty_word",
)


@dataclass(frozen=True)
class LintError:
    kind: str
    line: int  # 1-based; 0 for the draft as a whole
    column: int
    text: str
    message: str

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "line": self.line,
            "column": self.column,
            "text": self.text,
            "message": self.message,
        }


class _Problem(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


# --- formatting ---------------------------------------------------------------------------


def _number(value: float, decimals: int, lang: str) -> str:
    text = f"{value:.{decimals}f}"
    return text.replace(".", ",") if lang == "fi" else text


def format_metric(value: float, unit: str, decimals: int, lang: str = "en") -> str:
    if unit == "pct":
        return f"{_number(100 * value, decimals, lang)} %"
    return _number(value, decimals, lang)


def _metric(key: str, attr: str, analysis: dict, lang: str) -> str:
    if key in analysis.get("unavailable", {}):
        raise _Problem(
            "unavailable_metric", f"{key} is unavailable: {analysis['unavailable'][key]}"
        )
    entry = analysis.get("metrics", {}).get(key)
    if entry is None:
        raise _Problem("unavailable_metric", f"{key} was not computed")
    unit, decimals = entry["unit"], entry["decimals"]
    interval, vs = entry.get("interval"), entry.get("vs_rest")
    if attr not in METRIC_ATTRS:
        raise _Problem("unknown_placeholder", f"{key} has no attribute {attr!r}")
    if attr == "value":
        if entry["value"] is None:
            raise _Problem("unavailable_metric", f"{key} is undefined: {entry.get('reason')}")
        return format_metric(entry["value"], unit, decimals, lang)
    if attr == "games":
        return str(entry["games"])
    if attr in ("lo", "hi", "interval", "level"):
        if interval is None:
            raise _Problem("unavailable_metric", f"{key} has no interval")
        if attr == "level":
            return f"{round(100 * interval['level'])} %"
        if attr == "interval":
            lo = format_metric(interval["lo"], unit, decimals, lang).removesuffix(" %")
            return f"{lo}–{format_metric(interval['hi'], unit, decimals, lang)}"
        return format_metric(interval[attr], unit, decimals, lang)
    if attr == "rest":
        rest = entry.get("rest") or {}
        if rest.get("value") is None:
            raise _Problem("unavailable_metric", f"{key} has no rest-of-team value")
        return format_metric(rest["value"], unit, decimals, lang)
    if vs is None:
        raise _Problem("unavailable_metric", f"{key} has no comparison with the rest of the team")
    if attr == "prob":
        return _number(vs["prob_above"], 2, lang)
    if attr in ("wep", "wep_below"):
        return in_language(vs[attr], lang)
    more = vs.get("more")
    if not more or more.get("attempts") is None:
        why = (more or {}).get("reason", "only single rates have attempts to confidence")
        raise _Problem("unavailable_metric", f"{key}.more: {why}")
    return str(more["attempts"])


def resolve(placeholder: str, analysis: dict, lang: str = "en") -> str:
    """The text a placeholder stands for; raises _Problem if it cannot be filled."""
    head, _, attr = placeholder.partition(".")
    if head in METRICS:
        return _metric(head, attr or "value", analysis, lang)
    if head in TOTALS:
        line = analysis.get("totals", {}).get(head)
        if line is None:
            raise _Problem("unavailable_metric", f"no {head} totals in this analysis")
        if attr not in line or attr in ("missing", "notes") or line[attr] is None:
            kind = (
                "unavailable_metric" if attr in METRICS or attr == "min" else "unknown_placeholder"
            )
            raise _Problem(kind, f"{head} totals have no {attr!r}")
        value = line[attr]
        return _number(value, 1, lang) if attr == "min" else str(int(value))
    if head == "input" and attr in ("player", "league", "games"):
        value = analysis["input"].get(attr)
        if value is None:
            raise _Problem("unavailable_metric", f"input.{attr} is not known")
        return str(value)
    if head == "external" and attr:
        if attr not in analysis.get("external", {}):
            raise _Problem("unavailable_metric", f"no external value {attr!r} was given")
        return _number(analysis["external"][attr], 1, lang).removesuffix(",0").removesuffix(".0")
    raise _Problem("unknown_placeholder", f"{{{placeholder}}} is not a known placeholder")


# --- lint ---------------------------------------------------------------------------------


def _fired(analysis: dict) -> dict[str, dict]:
    return {flag["rule"]: flag for flag in analysis.get("flags", [])}


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            chars[i] = " "
    return "".join(chars)


def _quoted_from_user(line: str, take: str) -> list[tuple[int, int]]:
    """Quoted passages that the user actually wrote (they may contain numbers)."""
    spans = []
    for match in QUOTE.finditer(line):
        inner = next(group for group in match.groups() if group is not None)
        if take and inner.strip().lower() in take.lower():
            spans.append(match.span())
    return spans


def _sounds_settled(attr: str, analysis: dict, metric: str) -> bool:
    """Whether a computed word or number would present a flagged sample as settled: an
    "almost certain" band, a probability in those bands, or no more attempts needed. The flat
    prior believes tiny samples (D-023), so these come out on 5/6 and 6/6 (D-030, D-033)."""
    vs = analysis["metrics"][metric].get("vs_rest") or {}
    if attr in ("wep", "wep_below"):
        return vs.get(attr) in CERTAIN_BANDS
    if attr == "prob":
        return vs.get("wep") in CERTAIN_BANDS
    if attr == "more":
        return (vs.get("more") or {}).get("attempts") == 0
    return False


def lint(draft: str, analysis: dict, lang: str = "en") -> list[LintError]:
    errors: list[LintError] = []
    fired = _fired(analysis)
    take = (analysis.get("take") or {}).get("text") or ""
    small = [rule for rule in SMALL_SAMPLE_RULES if rule in fired]
    flagged_metrics = {m for rule in small for m in fired[rule]["metrics"]}
    active = ", ".join(small)
    cited = set()
    for number, line in enumerate(draft.splitlines(), start=1):

        def add(kind: str, match: re.Match, message: str, line_no: int = number) -> None:
            errors.append(LintError(kind, line_no, match.start() + 1, match.group(0), message))

        spans = []
        for match in PLACEHOLDER.finditer(line):
            spans.append(match.span())
            key = match.group(1)
            try:
                words = resolve(key, analysis, lang)
            except _Problem as problem:
                add(problem.kind, match, str(problem))
                continue
            head, _, attr = key.partition(".")
            if small and head in flagged_metrics and _sounds_settled(attr, analysis, head):
                message = f"{{{key}}} says {words!r} while {active} is active: give the interval"
                add("certainty_word", match, message)
        for match in CITATION.finditer(line):
            spans.append(match.span())
            rule = match.group(1)
            cited.add(rule)
            if rule not in fired:
                known = "did not fire" if rule in all_rules() else "is not a known rule"
                add("rule_not_fired", match, f"[F:{rule}] cites a rule that {known}")
        spans += _quoted_from_user(line, take)
        for pattern in ALLOWED_DIGITS:
            spans += [m.span() for m in pattern.finditer(line)]
        masked = _mask(line, spans)
        for match in re.finditer(r"\d[\d.,:/%]*", masked):
            add("digit", match, "a number typed into the narrative: use a placeholder")
        if small:
            for match in CERTAINTY.finditer(masked):
                add("certainty_word", match, f"a word of certainty while {active} is active")
    for rule, flag in fired.items():
        if flag["severity"] == "high" and rule not in cited:
            message = f"the high-severity rule {rule} fired ({flag['reason']}): cite it"
            errors.append(LintError("missing_high_rule", 0, 0, f"[F:{rule}]", message))
    return errors


# --- render -------------------------------------------------------------------------------

RECEIPT = {
    "en": "Numbers computed by glueguy {version} from input SHA-256 {digest}; "
    "intervals are {level}.",
    "fi": "Luvut laski glueguy {version} syötteestä, jonka SHA-256 on {digest}; "
    "välit ovat {level}.",
}
NOTES_TITLE = {"en": "Notes", "fi": "Huomautukset"}


def render(draft: str, analysis: dict, lang: str = "en") -> tuple[str | None, list[LintError]]:
    """(rendered text, []) or (None, lint errors)."""
    errors = lint(draft, analysis, lang)
    if errors:
        return None, errors
    fired = _fired(analysis)
    order: list[str] = []

    def footnote(match: re.Match) -> str:
        rule = match.group(1)
        if rule not in order:
            order.append(rule)
        return f"[{order.index(rule) + 1}]"

    text = CITATION.sub(footnote, draft)
    text = PLACEHOLDER.sub(lambda m: resolve(m.group(1), analysis, lang), text)
    lines = [text.rstrip(), "", "---"]
    if order:
        lines += [f"**{NOTES_TITLE[lang]}**", ""]
        for i, rule in enumerate(order, start=1):
            flag = fired[rule]
            sources = "; ".join(flag["sources"])
            lines.append(f"[{i}] `{rule}`: {flag['reason']}. Sources: {sources}.")
        lines.append("")
    receipt = analysis["receipt"]
    lines.append(
        "_"
        + RECEIPT[lang].format(
            version=receipt["glueguy"],
            digest=receipt["input_sha256"][:16],
            level=f"{round(100 * LEVEL)} %",
        )
        + "_"
    )
    return "\n".join(lines) + "\n", []

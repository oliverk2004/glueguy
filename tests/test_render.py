"""Render and lint (SPEC F6): every lint class is caught, clean drafts render, placeholders
format the computed values, footnotes are numbered, and the receipt names the input."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from glueguy.parse import load_path, parse_text
from glueguy.render import LINT_CLASSES, lint, render, resolve
from glueguy.report import build_analysis
from glueguy.validate import validate_box

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent / "data"
TAKE = "He is only a 40% shooter"

if "make_synthetic" in sys.modules:
    ms = sys.modules["make_synthetic"]
else:
    _spec = importlib.util.spec_from_file_location(
        "make_synthetic", ROOT / "tools" / "make_synthetic.py"
    )
    ms = importlib.util.module_from_spec(_spec)
    sys.modules["make_synthetic"] = ms
    _spec.loader.exec_module(ms)


def analysis_of(path=DATA / "nba_api_style.csv", **declarations):
    box, findings = load_path(path)
    return build_analysis(box, validate_box(box, None, findings), str(path), **declarations)


ANALYSIS = analysis_of(take=TAKE)  # small_sample_rate fires (high) on this one-game line
CITE = " [F:small_sample_rate]"


def kinds(draft, analysis=ANALYSIS, lang="en"):
    return sorted({error.kind for error in lint(draft, analysis, lang)})


# --- every lint class -------------------------------------------------------------------------

BAD = {
    "digit": "He made 2 of 5 threes." + CITE,
    "unknown_placeholder": "His {shooting_vibes} were good." + CITE,
    "unavailable_metric": "His {fg3_pct.more} is fine, and {usg_pct.wep} too." + CITE,
    "rule_not_fired": "A note [F:ortg_low_usage]." + CITE,
    "missing_high_rule": "He made {player.fg3m} of {player.fg3a} threes.",
    "certainty_word": "He is clearly a shooter." + CITE,
}


def test_every_lint_class_has_a_case():
    assert set(BAD) == set(LINT_CLASSES)


@pytest.mark.parametrize("kind", sorted(BAD))
def test_lint_catches(kind):
    assert kind in kinds(BAD[kind])


def test_unavailable_versus_unknown():
    player_only = analysis_of_text("row_type,min,fgm,fga,pts\nplayer,20,3,7,6\n")
    # (3/7 also fires small_sample_rate, so the drafts cite it.)
    assert kinds("Usage {usg_pct}." + CITE, player_only) == ["unavailable_metric"]
    assert kinds("{fg_pct.nonsense}" + CITE, player_only) == ["unknown_placeholder"]


def analysis_of_text(text, **declarations):
    box, findings = parse_text(text)
    return build_analysis(box, validate_box(box, "nba", findings), "inline", **declarations)


# --- what the linter lets through ------------------------------------------------------------

CLEAN = [
    "He made {player.fg3m} of {player.fg3a} threes, {fg3_pct} ({fg3_pct.level} interval "
    "{fg3_pct.interval})." + CITE,
    'On "only a 40% shooter": the box score cannot tell yet.' + CITE,  # quoting the user
    "His 3P% and 3PA rate, per 40 minutes, in the 3-point game on 2026-11-14." + CITE,
    "1. #14 takes corner threes.\n2. He relocates." + CITE,
    "It is {fg3_pct.wep} that he is above {fg3_pct.rest}." + CITE,
]


@pytest.mark.parametrize("draft", CLEAN)
def test_clean_drafts_pass(draft):
    assert kinds(draft) == []


def test_quotes_must_be_the_users_own_words():
    assert kinds('He said "40 % from three".' + CITE) == ["digit"]


def test_certainty_through_a_placeholder_is_caught():
    # 5/6 from three against teammates at 35.7 %: the flat prior says "almost certain" (D-023).
    text = (
        "row_type,min,fgm,fga,fg3m,fg3a,ftm,fta,pts\n"
        "player,20,5,6,5,6,0,0,15\n"
        "team,200,30,70,15,44,10,14,85\n"
    )
    analysis = analysis_of_text(text)
    assert analysis["metrics"]["fg3_pct"]["vs_rest"]["wep"] == "almost certain"
    draft = "It is {fg3_pct.wep} that he shoots better." + CITE
    assert "certainty_word" in kinds(draft, analysis)


PERFECT = (  # 6/6 from three: flagged since D-033, though its interval is only 19 points wide
    "row_type,min,fgm,fga,fg3m,fg3a,ftm,fta,pts\n"
    "player,20,6,6,6,6,0,0,18\n"
    "team,240,30,70,15,44,10,14,85\n"
)


@pytest.mark.parametrize("attr", ["wep", "prob", "more"])
def test_a_flagged_sample_cannot_sound_settled_in_numbers_either(attr):
    """6/6 gives prob 1.00 and 0 more attempts under the flat prior (D-023); with the flag
    active, those numbers oversell it as much as "almost certain" does (D-033)."""
    analysis = analysis_of_text(PERFECT)
    assert analysis["validation"]["valid"]
    vs = analysis["metrics"]["fg3_pct"]["vs_rest"]
    assert vs["wep"] == "almost certain" and vs["more"]["attempts"] == 0
    draft = "Above the rest: {fg3_pct." + attr + "}." + CITE
    assert "certainty_word" in kinds(draft, analysis)


def test_strong_evidence_may_sound_settled():
    """The overhedge control: 160/180 free throws is not flagged, so prob and wep stand."""
    text = (
        "row_type,gp,min,fgm,fga,fg3m,fg3a,ftm,fta,pts\n"
        "player,20,600,90,200,20,60,160,180,360\n"
        "team,20,4800,800,1700,240,700,350,480,2190\n"
    )
    analysis = analysis_of_text(text)
    assert analysis["validation"]["valid"]
    assert analysis["metrics"]["ft_pct"]["vs_rest"]["wep"] == "almost certain"
    draft = "He is {ft_pct.wep} better at the line, {ft_pct.prob}." + CITE
    assert "certainty_word" not in kinds(draft, analysis)


def test_finnish_certainty_words():
    assert "certainty_word" in kinds("Hän on selvästi eliittiheittäjä." + CITE)


# --- rendering ---------------------------------------------------------------------------------


def test_render_fills_numbers_footnotes_and_receipt():
    draft = "A [F:small_sample_rate] B {fg3_pct} C [F:small_sample_rate] D {player.fg3m}."
    text, errors = render(draft, ANALYSIS)
    assert errors == []
    assert "A [1] B 40.0 % C [1] D 2." in text
    assert "[1] `small_sample_rate`:" in text and "Brown, Cai & DasGupta" in text
    assert ANALYSIS["receipt"]["input_sha256"][:16] in text


def test_render_refuses_a_draft_with_errors():
    text, errors = render("He made 2 of 5.", ANALYSIS)
    assert text is None and errors


@pytest.mark.parametrize(
    ("placeholder", "en", "fi"),
    [
        ("fg3_pct", "40.0 %", "40,0 %"),
        ("fg3_pct.interval", "17.5–67.3 %", "17,5–67,3 %"),
        ("fg3_pct.level", "80 %", "80 %"),
        ("fg3_pct.wep", "about as likely as not", "yhtä todennäköistä kuin epätodennäköistä"),
        ("ts_pct", "55.7 %", "55,7 %"),
        ("player.min", "24.5", "24,5"),
        ("player.pts", "11", "11"),
        ("input.player", "Player A", "Player A"),
    ],
)
def test_placeholder_formats(placeholder, en, fi):
    assert resolve(placeholder, ANALYSIS, "en") == en
    assert resolve(placeholder, ANALYSIS, "fi") == fi


def test_external_values_are_echoed():
    analysis = analysis_of(external={"ortg": 131.0})
    assert resolve("external.ortg", analysis) == "131"


def test_receipt_is_the_same_for_csv_and_json():
    box = ms.make_box(4, "fiba", 2, "minimal")
    digests = set()
    for kind, text in (("csv", ms.to_csv(box)), ("json", ms.to_json(box))):
        parsed, findings = parse_text(text, kind)
        analysis = build_analysis(parsed, validate_box(parsed, None, findings), kind)
        digests.add(analysis["receipt"]["input_sha256"])
    assert len(digests) == 1


def test_receipt_changes_with_the_take():
    a = analysis_of()["receipt"]["input_sha256"]
    b = analysis_of(take="different claim")["receipt"]["input_sha256"]
    assert a != b
    assert json.dumps(analysis_of()["receipt"])  # serialisable

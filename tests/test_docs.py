"""Docs and code must not drift: every check and metric is sourced and documented,
the documented examples validate, and the generated references are fresh."""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from glueguy.checks import CHECKS
from glueguy.metrics import METRICS
from glueguy.validate import validate_path, validate_text

ROOT = Path(__file__).resolve().parents[1]
PROVENANCE = (ROOT / "docs" / "PROVENANCE.md").read_text(encoding="utf-8")
SKILL = ROOT / "skills" / "role-player-analyst"
INPUT_FORMAT = (SKILL / "references" / "input-format.md").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location(
    "gen_references", ROOT / "tools" / "gen_references.py"
)
gen_references = importlib.util.module_from_spec(_spec)
sys.modules["gen_references"] = gen_references
_spec.loader.exec_module(gen_references)


def test_metrics_reference_is_fresh():
    committed = (SKILL / "references" / "metrics.md").read_text(encoding="utf-8")
    assert committed == gen_references.render(), "run: python tools/gen_references.py"


@pytest.mark.parametrize("metric_id", sorted(METRICS))
def test_every_metric_has_a_source(metric_id):
    family = re.sub(r"^[a-z0-9]+_(per40|per100|share)$", r"*_\1", metric_id)
    assert f"`{metric_id}`" in PROVENANCE or f"`{family}`" in PROVENANCE, metric_id


@pytest.mark.parametrize("check", sorted(CHECKS))
def test_every_check_has_a_source(check):
    scope = check.split(".")[0]
    assert f"`{check}`" in PROVENANCE or (scope == "schema" and "`schema.*`" in PROVENANCE)


@pytest.mark.parametrize("check", sorted(CHECKS))
def test_every_check_is_documented_with_its_severity(check):
    match = re.search(rf"^\| `{re.escape(check)}` \| (\w+) \|", INPUT_FORMAT, flags=re.MULTILINE)
    assert match, f"{check} is missing from references/input-format.md"
    assert match.group(1) == CHECKS[check].severity


def test_documented_examples_validate():
    blocks = re.findall(r"```(json)?\n(.*?)```", INPUT_FORMAT, flags=re.DOTALL)
    examples = [(kind or "csv", body) for kind, body in blocks if "row_type" in body]
    assert len(examples) == 2
    for kind, body in examples:
        report = validate_text(body, kind)
        assert report.findings == [], [f.message for f in report.findings]


def test_input_template_is_valid():
    report = validate_path(SKILL / "assets" / "input-template.csv", league="nba")
    assert report.findings == []


def test_rules_reference_is_fresh():
    committed = (SKILL / "references" / "rules.md").read_text(encoding="utf-8")
    assert committed == gen_references.render_rules(), "run: python tools/gen_references.py"


def test_every_rule_and_role_is_in_provenance():
    from glueguy.rules import all_roles, all_rules

    for name in [*all_rules(), *all_roles()]:
        assert f"`{name}`" in PROVENANCE, name

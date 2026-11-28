"""Docs and code must not drift: every check is sourced and documented, and the
documented examples validate."""

import re
from pathlib import Path

import pytest

from glueguy.checks import CHECKS
from glueguy.validate import validate_path, validate_text

ROOT = Path(__file__).resolve().parents[1]
PROVENANCE = (ROOT / "docs" / "PROVENANCE.md").read_text(encoding="utf-8")
SKILL = ROOT / "skills" / "role-player-analyst"
INPUT_FORMAT = (SKILL / "references" / "input-format.md").read_text(encoding="utf-8")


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

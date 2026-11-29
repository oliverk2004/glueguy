"""The skill as shipped: SKILL.md, the narrative contract, the plugin manifests and the
claude.ai zip, which must run from an extracted folder, even without tomllib."""

import importlib.util
import json
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

from glueguy import __version__
from glueguy.metrics import METRICS
from glueguy.parse import load_path
from glueguy.render import LINT_CLASSES, METRIC_ATTRS, render
from glueguy.report import build_analysis
from glueguy.validate import validate_box

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "role-player-analyst"
SKILL_MD = (SKILL / "SKILL.md").read_text(encoding="utf-8")
CONTRACT = (SKILL / "references" / "narrative-contract.md").read_text(encoding="utf-8")
DATA = Path(__file__).parent / "data"

_spec = importlib.util.spec_from_file_location(
    "build_skill_zip", ROOT / "tools" / "build_skill_zip.py"
)
build_skill_zip = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_skill_zip)


def frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match, "SKILL.md must start with YAML frontmatter"
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


# --- SKILL.md and the references -----------------------------------------------------------


def test_skill_md_frontmatter():
    meta = frontmatter(SKILL_MD)
    assert meta["name"] == SKILL.name
    assert 200 < len(meta["description"]) <= 1024
    assert "Never compute" in meta["description"]


def test_skill_md_is_short_and_its_references_exist():
    assert len(SKILL_MD.splitlines()) < 200  # the plan: about 150 lines; the docs: under 500
    for path in re.findall(r"`((?:references|assets|scripts)/[\w./-]+)`", SKILL_MD):
        assert (SKILL / path).exists(), path


def test_the_contract_documents_every_lint_class_and_attribute():
    for kind in LINT_CLASSES:
        assert f"`{kind}`" in CONTRACT, kind
    for attr in METRIC_ATTRS:
        assert f".{attr}" in CONTRACT or attr == "value", attr


def test_the_contract_example_renders():
    example = re.search(r"## Example\n\n```\n(.*?)```", CONTRACT, flags=re.DOTALL).group(1)
    box, findings = load_path(DATA / "nba_api_style.csv")
    analysis = build_analysis(box, validate_box(box, None, findings), "fixture")
    text, errors = render(example, analysis)
    assert errors == [], [e.message for e in errors]
    assert "2 of 5 threes" in text and "[1]" in text


# --- plugin and marketplace -------------------------------------------------------------------


def test_plugin_manifests_agree():
    plugin = json.loads((SKILL / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert plugin["version"] == __version__
    entry = market["plugins"][0]
    assert entry["name"] == plugin["name"] == "glueguy"
    assert entry["source"].startswith("./")
    assert (ROOT / entry["source"] / ".claude-plugin" / "plugin.json").exists()
    assert (ROOT / entry["source"] / "SKILL.md").exists()


# --- the claude.ai zip -----------------------------------------------------------------------


@pytest.fixture(scope="module")
def skill_zip(tmp_path_factory) -> Path:
    return build_skill_zip.build(tmp_path_factory.mktemp("dist") / "skill.zip")


def test_zip_contents(skill_zip):
    names = zipfile.ZipFile(skill_zip).namelist()
    assert "role-player-analyst/SKILL.md" in names
    assert "role-player-analyst/scripts/analyze.py" in names
    assert all(name.startswith("role-player-analyst/") for name in names)
    assert not [n for n in names if "evals/" in n or ".claude-plugin" in n or "__pycache__" in n]
    with zipfile.ZipFile(skill_zip) as archive:
        for name in ("leagues", "rules", "roles"):
            base = f"role-player-analyst/scripts/glueguy/data/{name}"
            toml = tomllib.loads(archive.read(f"{base}.toml").decode("utf-8"))
            assert json.loads(archive.read(f"{base}.json").decode("utf-8")) == toml


def test_zip_runs_when_extracted(skill_zip, tmp_path):
    zipfile.ZipFile(skill_zip).extractall(tmp_path)
    script = tmp_path / "role-player-analyst" / "scripts" / "analyze.py"
    result = subprocess.run(
        [sys.executable, "-I", str(script), "validate", str(DATA / "fiba_semicolon.csv")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_zip_runs_without_tomllib(skill_zip, tmp_path):
    zipfile.ZipFile(skill_zip).extractall(tmp_path)
    scripts = tmp_path / "role-player-analyst" / "scripts"
    code = (
        "import sys; sys.modules['tomllib'] = None; "  # as on a Python older than 3.11
        f"sys.path.insert(0, {str(scripts)!r}); "
        "from glueguy.leagues import get_league; from glueguy.rules import all_rules; "
        "print(get_league('fiba').foul_limit, len(all_rules()))"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["5", "9"]


def test_registry_ids_are_placeholders():
    """Every metric ID is a valid placeholder name."""
    for metric_id in METRICS:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", metric_id)

"""End-to-end tests for the privacy hooks in scripts/ (run inside a throwaway git repo)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TERM = "forbidden-term-xyz"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {**os.environ, "GLUEGUY_PYTHON": sys.executable}
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=check, env=env
    )


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    for key, value in {
        "user.name": "Test",
        "user.email": "test@example.invalid",
        "core.autocrlf": "false",
        "core.hooksPath": ".git/hooks",
        "commit.gpgsign": "false",
    }.items():
        _git(tmp_path, "config", key, value)
    hooks = tmp_path / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in ("pre-commit", "commit-msg"):
        target = hooks / name
        shutil.copyfile(ROOT / "scripts" / name, target)
        target.chmod(0o755)
    (tmp_path / "tools").mkdir()
    shutil.copyfile(
        ROOT / "tools" / "check_provenance.py", tmp_path / "tools" / "check_provenance.py"
    )
    info = tmp_path / ".git" / "info"
    info.mkdir(exist_ok=True)
    (info / "denylist").write_text(f"# local only, never committed\n\n{TERM}\n", encoding="utf-8")
    return tmp_path


def _commit(repo: Path, files: dict[str, str], message: str = "Add files"):
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        _git(repo, "add", name)
    result = _git(repo, "commit", "-q", "-m", message, check=False)
    return result, result.stdout + result.stderr


def test_clean_commit_passes(repo):
    result, output = _commit(repo, {"notes.md": "role players matter\n"})
    assert result.returncode == 0, output


def test_denylisted_content_is_blocked_without_echoing_the_term(repo):
    result, output = _commit(repo, {"notes.md": "ok\nthis line has FORBIDDEN-TERM-XYZ in it\n"})
    assert result.returncode != 0
    assert "notes.md:2" in output
    assert TERM not in output.lower()


def test_denylisted_file_name_is_blocked(repo):
    result, output = _commit(repo, {f"{TERM}.md": "harmless\n"})
    assert result.returncode != 0
    assert "file name" in output


def test_denylisted_commit_message_is_blocked(repo):
    result, output = _commit(repo, {"notes.md": "fine\n"}, message=f"Mention {TERM}")
    assert result.returncode != 0
    assert "commit message" in output


@pytest.mark.parametrize("name", ["report.pdf", "CLAUDE.local.md", ".env", "data/raw/x.txt"])
def test_forbidden_files_are_blocked(repo, name):
    result, output = _commit(repo, {name: "x\n"})
    assert result.returncode != 0
    assert name in output


def test_csv_without_provenance_is_blocked(repo):
    result, output = _commit(repo, {"fixtures/game.csv": "row_type,pts\nplayer,10\n"})
    assert result.returncode != 0
    assert "fixtures/game.csv" in output


def test_csv_with_provenance_passes(repo):
    csv = "# source: synthetic\nrow_type,pts\nplayer,10\n"
    result, output = _commit(repo, {"fixtures/game.csv": csv})
    assert result.returncode == 0, output

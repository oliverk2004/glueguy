"""Smoke tests that also enforce a design principle: the runtime is stdlib-only (D-003)."""

import ast
import sys
from pathlib import Path

import glueguy

PACKAGE_DIR = Path(glueguy.__file__).parent


def _top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_version_is_set():
    assert isinstance(glueguy.__version__, str)
    assert glueguy.__version__


def test_runtime_imports_are_standard_library_only():
    allowed = set(sys.stdlib_module_names) | {"glueguy"}
    offenders = {
        str(path.relative_to(PACKAGE_DIR)): sorted(extra)
        for path in sorted(PACKAGE_DIR.rglob("*.py"))
        if (extra := _top_level_imports(path) - allowed)
    }
    assert not offenders, f"non-stdlib imports in the runtime package: {offenders}"

#!/usr/bin/env python3
"""Build the skill zip for claude.ai: dist/role-player-analyst.zip.

    python tools/build_skill_zip.py [-o dist/role-player-analyst.zip]

The zip holds one top-level folder, role-player-analyst/, with SKILL.md, scripts/,
references/ and assets/. It leaves out the evals (P7), the Claude Code plugin manifest and
caches, and adds a JSON copy of each TOML data file, so the skill also runs on a Python
without tomllib (D-028).
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "role-player-analyst"
DEFAULT = ROOT / "dist" / "role-player-analyst.zip"
LEAVE_OUT = {"evals", ".claude-plugin", "__pycache__"}


def members() -> list[Path]:
    files = []
    for path in sorted(SKILL.rglob("*")):
        parts = set(path.relative_to(SKILL).parts)
        if path.is_file() and not parts & LEAVE_OUT and path.suffix != ".pyc":
            files.append(path)
    return files


def build(target: Path = DEFAULT) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    folder = SKILL.name
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in members():
            name = f"{folder}/{path.relative_to(SKILL).as_posix()}"
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))  # reproducible
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
            if path.suffix == ".toml":
                data = tomllib.loads(path.read_text(encoding="utf-8"))
                copy = zipfile.ZipInfo(name[:-5] + ".json", date_time=(2026, 1, 1, 0, 0, 0))
                copy.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(copy, json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    target = build(args.output)
    with zipfile.ZipFile(target) as archive:
        count = len(archive.namelist())
    print(f"wrote {target} ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

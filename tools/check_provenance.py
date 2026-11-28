#!/usr/bin/env python3
"""Check that committed data files declare where their numbers come from.

Every CSV file in the repository, and every JSON / JSONL file under a data
directory, must carry a provenance header (docs/PROVENANCE.md):

* CSV   - the first non-empty line is a comment:
              # source: synthetic
              # source: public-record; ref: <citation or URL>
* JSON  - a top-level object with "_provenance": {"source": "synthetic"}
          or {"source": "public-record", "ref": "..."}
* JSONL - the first non-empty line is such an object.

Usage:
    python tools/check_provenance.py            check all tracked files
    python tools/check_provenance.py --staged   check staged files, as staged (pre-commit hook)
    python tools/check_provenance.py FILE ...   check these files in the working tree

Exit code 0 when every checked file passes, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

SOURCES = {"synthetic", "public-record"}
DATA_DIRS = ("fixtures/", "data/", "research/", "tests/data/")
SKILL_DATA_DIRS = {"assets", "evals"}  # skills/<name>/assets/**, skills/<name>/evals/**
CSV_HEADER = re.compile(
    r"^#\s*source:\s*(?P<source>[A-Za-z-]+)\s*(?:;\s*ref:\s*(?P<ref>.*\S))?\s*$"
)


def is_data_file(path: str) -> bool:
    """Return True if a repository-relative path must carry a provenance header."""
    p = PurePosixPath(path.replace("\\", "/"))
    suffix = p.suffix.lower()
    if suffix == ".csv":
        return True
    if suffix not in {".json", ".jsonl"}:
        return False
    if p.as_posix().startswith(DATA_DIRS):
        return True
    parts = p.parts
    return len(parts) >= 3 and parts[0] == "skills" and parts[2] in SKILL_DATA_DIRS


def _check_source(source: str, ref: object) -> str | None:
    if source not in SOURCES:
        return f"unknown source {source!r} (expected one of {sorted(SOURCES)})"
    if source == "public-record" and not (isinstance(ref, str) and ref.strip()):
        return "source 'public-record' requires a non-empty ref"
    return None


def check_csv(text: str) -> str | None:
    for line in text.splitlines():
        if not line.strip():
            continue
        match = CSV_HEADER.match(line.strip())
        if not match:
            return (
                "first line must be '# source: synthetic' or "
                "'# source: public-record; ref: <citation>'"
            )
        return _check_source(match.group("source").lower(), match.group("ref"))
    return "empty file"


def check_json_object(obj: object) -> str | None:
    if not isinstance(obj, dict) or "_provenance" not in obj:
        return "missing top-level '_provenance' object"
    prov = obj["_provenance"]
    if not isinstance(prov, dict):
        return "'_provenance' must be an object"
    return _check_source(str(prov.get("source", "")).lower(), prov.get("ref"))


def check_text(path: str, text: str) -> str | None:
    """Return a problem description, or None if the file's provenance header is valid."""
    suffix = PurePosixPath(path.replace("\\", "/")).suffix.lower()
    if suffix == ".csv":
        return check_csv(text)
    if suffix == ".json":
        try:
            return check_json_object(json.loads(text))
        except json.JSONDecodeError as exc:
            return f"invalid JSON: {exc}"
    first = next((line for line in text.splitlines() if line.strip()), None)
    if first is None:
        return "empty file"
    try:
        return check_json_object(json.loads(first))
    except json.JSONDecodeError as exc:
        return f"invalid JSON on the first line: {exc}"


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def _split_z(raw: bytes) -> list[str]:
    return [p for p in raw.decode("utf-8").split("\0") if p]


def _read_index(path: str) -> str:
    return _git("show", f":{path}").decode("utf-8-sig")


def _read_worktree(path: str) -> str:
    return Path(path).read_text(encoding="utf-8-sig")


def run(paths: list[str], read: Callable[[str], str]) -> list[str]:
    """Check the data files among `paths`; return 'path: problem' lines."""
    failures = []
    for path in paths:
        if not is_data_file(path):
            continue
        problem = check_text(path, read(path))
        if problem:
            failures.append(f"{path}: {problem}")
    return failures


def main(argv: list[str]) -> int:
    if argv[:1] == ["--staged"]:
        paths = _split_z(_git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"))
        read = _read_index
    elif argv:
        paths, read = argv, _read_worktree
    else:
        paths = [p for p in _split_z(_git("ls-files", "-z")) if Path(p).is_file()]
        read = _read_worktree

    failures = run(paths, read)
    checked = sum(1 for p in paths if is_data_file(p))
    if failures:
        print("Provenance check failed (see docs/PROVENANCE.md):")
        for line in failures:
            print(f"  - {line}")
        return 1
    print(f"Provenance check passed ({checked} data file(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

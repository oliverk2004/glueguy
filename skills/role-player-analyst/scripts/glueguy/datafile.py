"""Read the data files (leagues, rules, roles).

The TOML files are the source. The skill zip for claude.ai also carries JSON copies, so
the skill runs where the Python is older than 3.11 and has no tomllib (D-028).
"""

from __future__ import annotations

import json
from importlib import resources


def load(name: str) -> dict:
    """data/<name>.toml as a dict, or its JSON copy when tomllib is not available."""
    folder = resources.files("glueguy").joinpath("data")
    try:
        import tomllib
    except ImportError:  # Python < 3.11: the zip build wrote data/<name>.json
        return json.loads(folder.joinpath(f"{name}.json").read_text(encoding="utf-8"))
    return tomllib.loads(folder.joinpath(f"{name}.toml").read_text(encoding="utf-8"))

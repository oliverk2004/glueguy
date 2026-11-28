#!/usr/bin/env python3
"""glueguy command line. Works from any directory, with the standard library only:

python skills/role-player-analyst/scripts/analyze.py validate box.csv --league nba
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from glueguy.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

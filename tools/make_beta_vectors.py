#!/usr/bin/env python3
"""Freeze reference values of the incomplete beta function and of Jeffreys intervals.

    python tools/make_beta_vectors.py      writes tests/data/beta_vectors.json

The values come from mpmath at 40 significant digits, an implementation independent of
glueguy's continued fraction. mpmath is a development dependency only: the tests read
the frozen file, and the runtime stays standard library (D-003).
"""

from __future__ import annotations

import json
from pathlib import Path

import mpmath

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "tests" / "data" / "beta_vectors.json"
DIGITS = 40

# Jeffreys parameters are half-integers; the rest cover small, large and uneven shapes.
SHAPES = [0.5, 1.0, 1.5, 2.5, 5.5, 10.5, 30.5, 100.5, 400.5, 0.1, 3.7, 25.25, 1000.0]
POINTS = [0.001, 0.01, 0.1, 0.25, 0.357, 0.5, 0.75, 0.9, 0.99, 0.999]
# (made, attempts): role-player lines from tiny to a full season of free throws.
LINES = [(0, 1), (1, 1), (0, 2), (2, 2), (1, 3), (2, 5), (5, 6), (10, 28), (36, 77),
         (160, 180), (400, 1000), (0, 50), (49, 50)]  # fmt: skip
LEVEL = mpmath.mpf("0.8")


def regularized(a, b, x) -> mpmath.mpf:
    return mpmath.betainc(a, b, 0, x, regularized=True)


def quantile(a, b, p) -> mpmath.mpf:
    lo, hi = mpmath.mpf(0), mpmath.mpf(1)
    for _ in range(200):
        mid = (lo + hi) / 2
        if regularized(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main() -> int:
    mpmath.mp.dps = DIGITS
    betainc = [
        [a, b, x, float(regularized(mpmath.mpf(a), mpmath.mpf(b), mpmath.mpf(x)))]
        for a in SHAPES
        for b in SHAPES
        for x in POINTS
    ]
    tail = (1 - LEVEL) / 2
    jeffreys = []
    for made, attempts in LINES:
        a, b = mpmath.mpf(made) + 0.5, mpmath.mpf(attempts - made) + 0.5
        lo = 0.0 if made == 0 else float(quantile(a, b, tail))
        hi = 1.0 if made == attempts else float(quantile(a, b, 1 - tail))
        jeffreys.append([made, attempts, lo, hi])
    data = {
        "_provenance": {
            "source": "synthetic",
            "generator": "tools/make_beta_vectors.py",
            "reference": f"mpmath {mpmath.__version__}, {DIGITS} significant digits",
        },
        "betainc": betainc,
        "jeffreys_80": jeffreys,
    }
    lines = ["{", f' "_provenance": {json.dumps(data["_provenance"])},']
    for key in ("betainc", "jeffreys_80"):
        rows = [f"  {json.dumps(row)}" for row in data[key]]
        lines.append(f' "{key}": [')
        lines.append(",\n".join(rows))
        lines.append(" ]," if key == "betainc" else " ]")
    lines.append("}")
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {TARGET.relative_to(ROOT)}: {len(betainc)} betainc, {len(jeffreys)} intervals")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

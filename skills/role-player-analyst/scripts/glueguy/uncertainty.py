"""Uncertainty, computed: the incomplete beta function, Jeffreys intervals, the probability
that a rate is above a reference, attempts-to-confidence and delta-method intervals.

Standard library only. The regularized incomplete beta I_x(a, b) is evaluated from its
continued fraction (DLMF 8.17.22), with the symmetry 8.17.4 for large x, using the modified
Lentz algorithm, and inverted by bisection. Nothing is ported from Numerical Recipes (D-006).
Every interval is an 80 % interval, and the level travels with it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

LEVEL = 0.80  # D-006
LIKELY = 2 / 3  # the lower edge of "likely" (wording.py); the default confidence target
_TINY = 1e-300
_EPS = 1e-16
_MAX_TERMS = 100_000


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _continued_fraction(a: float, b: float, x: float) -> float:
    """1 / (1 + d1 / (1 + d2 / (1 + ...))) of DLMF 8.17.22, by the modified Lentz method."""
    f = c = 1.0
    d = 0.0
    for j in range(1, _MAX_TERMS):
        m = j // 2
        if j % 2 == 0:
            coef = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            coef = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1.0 + coef * d
        d = 1.0 / (d if abs(d) > _TINY else _TINY)
        c = 1.0 + coef / c
        c = c if abs(c) > _TINY else _TINY
        delta = c * d
        f *= delta
        if abs(delta - 1.0) < _EPS:
            return 1.0 / f
    raise ArithmeticError(f"incomplete beta did not converge (a={a}, b={b}, x={x})")


def betainc(a: float, b: float, x: float) -> float:
    """The regularized incomplete beta function I_x(a, b), for a, b > 0."""
    if not (a > 0 and b > 0):
        raise ValueError(f"betainc needs a > 0 and b > 0, got a={a}, b={b}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if x > (a + 1) / (a + b + 2):  # the fraction converges fast below this point (DLMF 8.17)
        return 1.0 - betainc(b, a, 1.0 - x)
    log_front = a * math.log(x) + b * math.log1p(-x) - math.log(a) - _log_beta(a, b)
    return math.exp(log_front) * _continued_fraction(a, b, x)


def betaincinv(a: float, b: float, p: float) -> float:
    """The x with I_x(a, b) = p, by bisection (I_x is increasing in x)."""
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(2000):
        mid = 0.5 * (lo + hi)
        if betainc(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-15 * hi:  # relative, so quantiles near 0 are resolved too
            break
    return 0.5 * (lo + hi)


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float
    level: float
    method: str

    def to_dict(self) -> dict:
        return {"level": self.level, "lo": self.lo, "hi": self.hi, "method": self.method}


def jeffreys_interval(made: int, attempts: int, level: float = LEVEL) -> Interval:
    """Equal-tailed interval from the Beta(made + 1/2, misses + 1/2) posterior, with the
    lower limit 0 when nothing is made and the upper limit 1 when everything is
    (Brown, Cai & DasGupta 2001)."""
    if attempts <= 0 or not 0 <= made <= attempts:
        raise ValueError(f"need 0 <= made <= attempts and attempts > 0, got {made}/{attempts}")
    a, b = made + 0.5, attempts - made + 0.5
    tail = (1.0 - level) / 2
    lo = 0.0 if made == 0 else betaincinv(a, b, tail)
    hi = 1.0 if made == attempts else betaincinv(a, b, 1.0 - tail)
    return Interval(lo, hi, level, "jeffreys")


def prob_above(made: float, attempts: float, reference: float) -> float:
    """P(true rate > reference) under the Jeffreys posterior; the reference is a fixed number."""
    if reference <= 0.0:
        return 1.0
    if reference >= 1.0:
        return 0.0
    return 1.0 - betainc(made + 0.5, attempts - made + 0.5, reference)


@dataclass(frozen=True)
class MoreAttempts:
    """How many more attempts at the current rate before the claim reaches the target."""

    attempts: int | None
    direction: str  # "above" or "below" the reference
    target: float
    rate: float
    reason: str | None = None

    def to_dict(self) -> dict:
        out = {
            "attempts": self.attempts,
            "direction": self.direction,
            "target": self.target,
            "rate": self.rate,
        }
        if self.reason:
            out["reason"] = self.reason
        return out


def attempts_to_confidence(
    made: int,
    attempts: int,
    reference: float,
    target: float = LIKELY,
    cap: int = 10_000,
    scan: int = 400,
) -> MoreAttempts:
    """Attempts needed, if the player keeps his current rate, before it is and stays at least
    `target` probable that his true rate is on the same side of the reference (D-021).

    On small samples the exact probability can dip as attempts are added, because the
    prior's pull toward 50 % fades. So the first `scan` values are computed one by one;
    beyond them the probability only rises, and bisection finds the crossing.
    """
    rate = made / attempts
    if rate == reference:
        return MoreAttempts(None, "", target, rate, "the current rate equals the reference")
    direction = "above" if rate > reference else "below"

    def claim(extra: int) -> float:
        p = prob_above(made + rate * extra, attempts + extra, reference)
        return p if direction == "above" else 1.0 - p

    limit = min(cap, scan)
    values = [claim(extra) for extra in range(limit + 1)]
    if values[-1] >= target:
        first = limit
        while first > 0 and values[first - 1] >= target:
            first -= 1
        return MoreAttempts(first, direction, target, rate)
    if claim(cap) < target:
        return MoreAttempts(None, direction, target, rate, f"more than {cap} attempts at this rate")
    lo, hi = limit, cap  # claim(lo) < target <= claim(hi), and the claim rises in between
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if claim(mid) >= target:
            hi = mid
        else:
            lo = mid
    return MoreAttempts(hi, direction, target, rate)


# --- delta method -------------------------------------------------------------------------


def z_value(level: float = LEVEL) -> float:
    """The standard normal quantile for a two-sided `level` interval (1.2816 for 80 %)."""
    return NormalDist().inv_cdf(0.5 + level / 2)


def points_se(parts: list[tuple[float, float, float]], denominator: float) -> float:
    """Standard error of (points) / denominator, where points come from independent attempt
    types (made, attempts, value). Each type's rate is its Jeffreys posterior mean, so a
    2-for-2 line still has variance."""
    variance = 0.0
    for made, attempts, value in parts:
        if attempts > 0:
            rate = (made + 0.5) / (attempts + 1)
            variance += attempts * value * value * rate * (1.0 - rate)
    return math.sqrt(variance) / denominator


def delta_interval(value: float, se: float, level: float = LEVEL) -> Interval:
    z = z_value(level)
    return Interval(max(0.0, value - z * se), value + z * se, level, "delta")


def prob_above_normal(value: float, se: float, reference: float) -> float:
    """P(true value > reference) with the delta method's normal approximation."""
    if se <= 0.0:
        return 1.0 if value > reference else 0.0 if value < reference else 0.5
    return 1.0 - NormalDist(value, se).cdf(reference)

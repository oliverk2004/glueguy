"""The uncertainty core: the incomplete beta against closed forms, DLMF identities and
frozen mpmath values; Jeffreys intervals; attempts-to-confidence monotonicity; and the
delta-method TS% / eFG% intervals against a seeded Monte Carlo oracle."""

import json
import math
import random
from bisect import bisect_left
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from glueguy.uncertainty import (
    LEVEL,
    LIKELY,
    attempts_to_confidence,
    betainc,
    betaincinv,
    delta_interval,
    jeffreys_interval,
    points_se,
    prob_above,
    prob_above_normal,
    z_value,
)

DATA = Path(__file__).parent / "data"
VECTORS = json.loads((DATA / "beta_vectors.json").read_text(encoding="utf-8"))
XS = [0.001, 0.05, 0.25, 0.357, 0.5, 0.75, 0.95, 0.999]

# --- closed forms and identities (DLMF 8.17) ----------------------------------------------


@pytest.mark.parametrize("x", XS)
def test_closed_forms(x):
    assert betainc(1, 1, x) == pytest.approx(x, abs=1e-14)  # the uniform distribution
    for a in (0.5, 2, 7.5):
        assert betainc(a, 1, x) == pytest.approx(x**a, rel=1e-12)
        assert betainc(1, a, x) == pytest.approx(1 - (1 - x) ** a, rel=1e-12, abs=1e-15)
    # Beta(1/2, 1/2) is the arcsine distribution.
    assert betainc(0.5, 0.5, x) == pytest.approx(2 / math.pi * math.asin(math.sqrt(x)))


@pytest.mark.parametrize("a", [0.5, 3, 40.5, 500])
def test_half_at_the_centre_of_a_symmetric_beta(a):
    # About 1e-12 is the floor for shapes in the hundreds: log B(a, b) subtracts lgamma values
    # near 2600, so double precision keeps about 13 digits of the result.
    assert betainc(a, a, 0.5) == pytest.approx(0.5, abs=1e-12)


@pytest.mark.parametrize(("a", "b"), [(0.5, 2.5), (3, 7), (10.5, 1.5), (200.5, 50.5)])
@pytest.mark.parametrize("x", XS)
def test_symmetry_8_17_4(a, b, x):
    assert betainc(a, b, x) == pytest.approx(1 - betainc(b, a, 1 - x), abs=1e-13)


@pytest.mark.parametrize(("m", "n"), [(1, 1), (1, 5), (3, 7), (6, 6), (12, 30)])
@pytest.mark.parametrize(
    "x", [Fraction(1, 10), Fraction(357, 1000), Fraction(1, 2), Fraction(9, 10)]
)
def test_binomial_tail_8_17_5(m, n, x):
    """I_x(m, n - m + 1) = sum_{j=m}^{n} C(n, j) x^j (1 - x)^(n - j), exactly in fractions."""
    exact = sum(math.comb(n, j) * x**j * (1 - x) ** (n - j) for j in range(m, n + 1))
    assert betainc(m, n - m + 1, float(x)) == pytest.approx(float(exact), abs=1e-14)


@pytest.mark.parametrize("x", XS)
def test_half_integer_recurrences_8_17_20_and_21(x):
    """Jeffreys parameters are half-integers: build I_x(k + 1/2, j + 1/2) up from the
    arcsine closed form with DLMF 8.17.20 / 8.17.21, independently of the fraction."""

    def term(a, b):
        log_b = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
        return math.exp(a * math.log(x) + b * math.log1p(-x) - log_b)

    value = {(0, 0): 2 / math.pi * math.asin(math.sqrt(x))}
    for k in range(6):
        for j in range(6):
            a, b = k + 0.5, j + 0.5
            if (k, j) == (0, 0):
                continue
            if k > 0:  # 8.17.20: I_x(a, b) = I_x(a + 1, b) + x^a (1 - x)^b / (a B(a, b))
                value[(k, j)] = value[(k - 1, j)] - term(a - 1, b) / (a - 1)
            else:  # 8.17.21: I_x(a, b) = I_x(a, b + 1) - x^a (1 - x)^b / (b B(a, b))
                value[(k, j)] = value[(k, j - 1)] + term(a, b - 1) / (b - 1)
            assert betainc(a, b, x) == pytest.approx(value[(k, j)], abs=1e-12), (a, b)


def test_frozen_mpmath_vectors():
    worst = max(abs(betainc(a, b, x) - expected) for a, b, x, expected in VECTORS["betainc"])
    assert worst < 1e-11
    assert len(VECTORS["betainc"]) > 1000


@settings(max_examples=200, deadline=None)
@given(
    a=st.floats(0.2, 2000),
    b=st.floats(0.2, 2000),
    p=st.floats(0.0005, 0.9995),
)
def test_inverse_round_trip(a, b, p):
    assert betainc(a, b, betaincinv(a, b, p)) == pytest.approx(p, abs=1e-9)


def test_domain():
    assert betainc(2, 3, 0) == 0.0 and betainc(2, 3, 1) == 1.0
    with pytest.raises(ValueError):
        betainc(0, 1, 0.5)


# --- Jeffreys intervals ---------------------------------------------------------------------


@pytest.mark.parametrize(("made", "attempts", "lo", "hi"), VECTORS["jeffreys_80"])
def test_jeffreys_matches_frozen_values(made, attempts, lo, hi):
    interval = jeffreys_interval(made, attempts)
    assert (interval.lo, interval.hi) == (
        pytest.approx(lo, abs=1e-12),
        pytest.approx(hi, abs=1e-12),
    )
    assert interval.level == LEVEL == 0.8
    assert interval.method == "jeffreys"


def test_jeffreys_boundary_modification():
    """Brown, Cai & DasGupta (2001): lower limit 0 when nothing is made, upper 1 when all is."""
    assert jeffreys_interval(0, 2).lo == 0.0
    assert jeffreys_interval(2, 2).hi == 1.0
    assert 0 < jeffreys_interval(1, 2).lo < jeffreys_interval(1, 2).hi < 1


def _coverage(n: int, p: float, interval) -> float:
    return sum(
        math.comb(n, x) * p**x * (1 - p) ** (n - x)
        for x in range(n + 1)
        if interval(x, n)[0] <= p <= interval(x, n)[1]
    )


def _wald(x: int, n: int) -> tuple[float, float]:
    rate = x / n
    half = z_value() * math.sqrt(rate * (1 - rate) / n)
    return rate - half, rate + half


def _jeffreys(x: int, n: int) -> tuple[float, float]:
    interval = jeffreys_interval(x, n)
    return interval.lo, interval.hi


@pytest.mark.parametrize("n", [5, 10, 20])
def test_jeffreys_coverage_beats_the_normal_approximation(n):
    """Exact coverage of the nominal 80 % interval over true rates 0.05 ... 0.95. Discrete
    data make every interval's coverage oscillate, but Jeffreys holds about 80 % on average,
    while the normal (Wald) interval falls short on small samples (D-006, BCD 2001)."""
    rates = [i / 20 for i in range(1, 20)]
    jeffreys = [_coverage(n, p, _jeffreys) for p in rates]
    wald = [_coverage(n, p, _wald) for p in rates]
    assert abs(sum(jeffreys) / len(rates) - 0.8) < 0.02
    assert sum(wald) / len(rates) < 0.8 - 0.04
    deviation = [sum(abs(c - 0.8) for c in cover) / len(rates) for cover in (jeffreys, wald)]
    assert deviation[0] < deviation[1]


# --- probability above a reference ----------------------------------------------------------


def test_prob_above_closed_form():
    # made 0.5 of 1 gives Beta(1, 1), the uniform distribution: P(p > r) = 1 - r.
    assert prob_above(0.5, 1, 0.3) == pytest.approx(0.7)
    assert prob_above(5, 6, 0.0) == 1.0 and prob_above(5, 6, 1.0) == 0.0


@settings(max_examples=100, deadline=None)
@given(attempts=st.integers(1, 400), share=st.floats(0, 1), r1=st.floats(0, 1), r2=st.floats(0, 1))
def test_prob_above_falls_as_the_reference_rises(attempts, share, r1, r2):
    made = round(share * attempts)
    low, high = sorted((r1, r2))
    assert prob_above(made, attempts, low) >= prob_above(made, attempts, high) - 1e-12


# --- attempts to confidence -----------------------------------------------------------------


def test_attempts_to_confidence_example():
    # 2/5 from three against teammates' 10/28 = 35.7 %: about as likely as not today.
    more = attempts_to_confidence(2, 5, 10 / 28)
    assert more.direction == "above" and more.rate == 0.4
    assert more.attempts > 0
    after = prob_above(2 + 0.4 * more.attempts, 5 + more.attempts, 10 / 28)
    before = prob_above(2 + 0.4 * (more.attempts - 1), 5 + more.attempts - 1, 10 / 28)
    assert after >= LIKELY > before  # the smallest number that reaches "likely"


def test_attempts_to_confidence_edges():
    assert attempts_to_confidence(160, 180, 0.75).attempts == 0  # already almost certain
    assert attempts_to_confidence(1, 4, 0.25).attempts is None  # rate equals the reference
    assert attempts_to_confidence(1, 10, 0.4).direction == "below"
    far = attempts_to_confidence(3580, 10000, 0.357)  # 35.8 % against 35.7 %
    assert far.attempts is None and "more than" in far.reason


lines = st.tuples(st.integers(1, 60), st.floats(0.05, 0.95), st.floats(0.05, 0.95))


def test_the_exact_probability_can_dip_on_small_samples():
    """Why attempts-to-confidence asks for the point from which the claim *stays* reached:
    3/13 against 22.66 %: the prior's pull toward 50 % fades as attempts are added (D-021)."""
    at = [prob_above(3 + 3 / 13 * extra, 13 + extra, 0.2265625) for extra in (0, 5)]
    assert at[1] < at[0]


@settings(max_examples=60, deadline=None)
@given(line=lines)
def test_once_reached_the_target_stays_reached(line):
    attempts, share, reference = line
    made = round(share * attempts)
    more = attempts_to_confidence(made, attempts, reference)
    if more.attempts is None:
        return
    rate = made / attempts
    later = (more.attempts, more.attempts + 1, 2 * more.attempts + 3, max(5000, more.attempts))
    for extra in sorted(set(later)):
        p = prob_above(made + rate * extra, attempts + extra, reference)
        claim = p if more.direction == "above" else 1 - p
        assert claim >= LIKELY - 1e-12, extra


@settings(max_examples=40, deadline=None)
@given(line=lines, scale=st.integers(2, 6))
def test_attempts_needed_is_monotone(line, scale):
    attempts, share, reference = line
    made = round(share * attempts)
    base = attempts_to_confidence(made, attempts, reference)
    if base.attempts is None:
        return
    # A stricter target never needs fewer attempts.
    stricter = attempts_to_confidence(made, attempts, reference, target=0.9)
    assert stricter.attempts is None or stricter.attempts >= base.attempts
    # The same rate on more evidence never needs more attempts.
    bigger = attempts_to_confidence(made * scale, attempts * scale, reference)
    assert bigger.attempts is not None and bigger.attempts <= base.attempts
    # Above the reference, one more make never needs more attempts.
    if base.direction == "above" and made < attempts:
        better = attempts_to_confidence(made + 1, attempts, reference)
        assert better.attempts is not None and better.attempts <= base.attempts


# --- delta method against a Monte Carlo oracle ---------------------------------------------


def _sampler(n: int, p: float):
    cdf, total = [], 0.0
    for k in range(n + 1):
        total += math.comb(n, k) * p**k * (1 - p) ** (n - k)
        cdf.append(total)
    return lambda u: min(bisect_left(cdf, u), n)


def _monte_carlo(parts, denominator, draws=40_000, seed=7):
    rng = random.Random(seed)
    samplers = [(_sampler(n, (m + 0.5) / (n + 1)), v) for m, n, v in parts if n > 0]
    values = sorted(
        sum(v * draw(rng.random()) for draw, v in samplers) / denominator for _ in range(draws)
    )
    mean = sum(values) / draws
    sd = math.sqrt(sum((x - mean) ** 2 for x in values) / (draws - 1))
    return mean, sd, values[int(0.1 * draws)], values[int(0.9 * draws)]


# (2PM, 2PA), (3PM, 3PA), (FTM, FTA)
TS_LINES = {
    "one game, 11 attempts": ((2, 4), (2, 5), (1, 2)),
    "one game, 17 attempts": ((5, 9), (1, 3), (4, 5)),
    "a season": ((180, 360), (60, 170), (120, 150)),
}


@pytest.mark.parametrize("name", sorted(TS_LINES))
def test_ts_delta_interval_is_within_the_monte_carlo_tolerance(name):
    (m2, n2), (m3, n3), (mft, nft) = TS_LINES[name]
    parts = [(m2, n2, 2), (m3, n3, 3), (mft, nft, 1)]
    denominator = 2 * (n2 + n3 + 0.44 * nft)
    se = points_se(parts, denominator)
    mean, sd, q10, q90 = _monte_carlo(parts, denominator)
    width = 2 * z_value() * se
    assert se == pytest.approx(sd, rel=0.01)  # the variance formula is exact for the model
    assert abs(q10 - (mean - z_value() * se)) <= 0.05 * width  # D-022: lines of 10+ attempts
    assert abs(q90 - (mean + z_value() * se)) <= 0.05 * width


def test_efg_delta_matches_monte_carlo():
    parts = [(5, 9, 1.0), (3, 8, 1.5)]  # eFG% = (2PM + 1.5 * 3PM) / FGA
    se = points_se(parts, 17)
    _, sd, _, _ = _monte_carlo(parts, 17)
    assert se == pytest.approx(sd, rel=0.01)


def test_delta_interval_and_probability():
    interval = delta_interval(0.55, 0.05)
    assert interval.lo == pytest.approx(0.55 - 1.2815515655 * 0.05)
    assert interval.level == 0.8 and interval.method == "delta"
    assert delta_interval(0.05, 0.1).lo == 0.0
    assert prob_above_normal(0.6, 0.05, 0.6) == pytest.approx(0.5)
    assert prob_above_normal(0.6, 0.0, 0.5) == 1.0

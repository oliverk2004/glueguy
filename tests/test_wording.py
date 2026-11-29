"""Probability-to-wording bands: edges, symmetry, and calibration in both directions."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from glueguy.uncertainty import jeffreys_interval, prob_above
from glueguy.wording import MIDDLE, MIRROR, ORDER, TABLE, wording


@pytest.mark.parametrize(
    ("probability", "words"),
    [
        (1.0, "almost certain"),
        (0.99, "almost certain"),
        (0.95, "very likely"),
        (0.90, "very likely"),
        (0.80, "likely"),
        (2 / 3, "likely"),
        (0.5, MIDDLE),
        (1 / 3, "unlikely"),
        (0.2, "unlikely"),
        (0.10, "very unlikely"),
        (0.05, "very unlikely"),
        (0.01, "almost certainly not"),
        (0.0, "almost certainly not"),
    ],
)
def test_band_edges(probability, words):
    assert wording(probability) == words


@given(st.floats(0, 1))
def test_complements_get_mirrored_words(probability):
    assert wording(1 - probability) == MIRROR[wording(probability)]


@given(st.floats(0, 1), st.floats(0, 1))
def test_more_probable_never_gets_weaker_words(p, q):
    low, high = sorted((p, q))
    assert ORDER.index(wording(low)) <= ORDER.index(wording(high))


def test_table_lists_every_band_once():
    assert [words for words, _ in TABLE] == list(reversed(ORDER))


def test_out_of_range():
    with pytest.raises(ValueError):
        wording(1.2)


# --- calibration in both directions (SPEC F4) --------------------------------------------


def test_strong_evidence_is_not_hedged():
    # 160 free throws made out of 180 (88.9 %) against a 75 % reference.
    assert wording(prob_above(160, 180, 0.75)) == "almost certain"


def test_a_toss_up_is_called_one():
    # 2/5 from three against teammates' 10/28 (35.7 %).
    assert wording(prob_above(2, 5, 10 / 28)) == MIDDLE


def test_jeffreys_alone_is_bold_on_tiny_samples():
    """A known limit, recorded so that nobody mistakes it for a safeguard.

    5/6 from three against 35.7 % comes out "almost certain" under the nearly flat Jeffreys
    prior, which does not know how rare a true 45 % shooter is. What keeps a narrative from
    overselling it is the interval (58 % to 95 %, plainly wide) and the small-sample rule
    of P4; the empirical-Bayes priors of v0.2 address the prior itself (D-023)."""
    assert wording(prob_above(5, 6, 10 / 28)) == "almost certain"
    interval = jeffreys_interval(5, 6)
    assert interval.hi - interval.lo > 0.35

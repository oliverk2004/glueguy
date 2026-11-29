"""Probability to words: fixed bands, symmetric, applied in both directions (SPEC F4, D-020).

The terms and cut points follow the IPCC AR5 likelihood scale (66 % read as 2/3, so that the
scale is symmetric), with Sherman Kent's (1964) phrasing at the extremes. A probability of
0.9 and its complement 0.1 always get mirrored words, so strong evidence is not hedged and
weak evidence is not oversold.
"""

from __future__ import annotations

_SLACK = 1e-12  # so that 1 - 0.9 lands in the same band as 0.1

# (lower edge, words): the first edge the probability reaches.
UPPER = ((0.99, "almost certain"), (0.90, "very likely"), (2 / 3, "likely"))
# (upper edge, words): mirrors of the upper bands.
LOWER = ((0.01, "almost certainly not"), (0.10, "very unlikely"), (1 / 3, "unlikely"))
MIDDLE = "about as likely as not"
# From least to most probable.
ORDER = tuple(w for _, w in LOWER) + (MIDDLE,) + tuple(w for _, w in reversed(UPPER))
MIRROR = {**{u: lo for (_, u), (_, lo) in zip(UPPER, LOWER, strict=True)}, MIDDLE: MIDDLE}
MIRROR.update({lo: u for u, lo in list(MIRROR.items()) if u != MIDDLE})

# For the generated reference table: (words, range as text), from most to least probable.
TABLE = (
    ("almost certain", "0.99 or more"),
    ("very likely", "0.90 to 0.99"),
    ("likely", "2/3 to 0.90"),
    ("about as likely as not", "between 1/3 and 2/3"),
    ("unlikely", "0.10 to 1/3"),
    ("very unlikely", "0.01 to 0.10"),
    ("almost certainly not", "0.01 or less"),
)


# Finnish words for the same bands (D-027, for the maintainer to review).
FINNISH = {
    "almost certain": "lähes varmaa",
    "very likely": "erittäin todennäköistä",
    "likely": "todennäköistä",
    "about as likely as not": "yhtä todennäköistä kuin epätodennäköistä",
    "unlikely": "epätodennäköistä",
    "very unlikely": "erittäin epätodennäköistä",
    "almost certainly not": "lähes varmasti ei",
}
LANGUAGES = ("en", "fi")


def in_language(words: str, lang: str = "en") -> str:
    return FINNISH[words] if lang == "fi" else words


def wording(probability: float) -> str:
    """The words for the probability that a claim is true."""
    if not 0.0 <= probability <= 1.0:
        raise ValueError(f"a probability must be between 0 and 1, got {probability}")
    for edge, words in UPPER:
        if probability >= edge - _SLACK:
            return words
    for edge, words in LOWER:
        if probability <= edge + _SLACK:
            return words
    return MIDDLE

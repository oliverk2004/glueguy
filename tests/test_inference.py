"""Uncertainty attached to the metrics in analysis.json, on the hand-computed NBA fixture
(Player A: 2PM-A 2-4, 3PM-A 2-5, FTM-A 1-2, PTS 11; teammates 3PM-A 10-28)."""

import json
import math
from pathlib import Path

import pytest

from glueguy.aggregate import pool_box
from glueguy.inference import uncertainty
from glueguy.leagues import get_league
from glueguy.metrics import METRICS, compute
from glueguy.parse import load_path, parse_csv_text
from glueguy.report import build_analysis
from glueguy.uncertainty import attempts_to_confidence, prob_above
from glueguy.validate import validate_box
from glueguy.wording import wording

DATA = Path(__file__).parent / "data"
FROZEN = {
    (made, attempts): (lo, hi)
    for made, attempts, lo, hi in json.loads((DATA / "beta_vectors.json").read_text())[
        "jeffreys_80"
    ]
}


def analysis(path=DATA / "nba_api_style.csv"):
    box, findings = load_path(path)
    return build_analysis(box, validate_box(box, None, findings), str(path))


def test_binomial_interval_is_the_frozen_jeffreys_interval():
    fg3 = analysis()["metrics"]["fg3_pct"]
    lo, hi = FROZEN[(2, 5)]  # mpmath, 40 digits
    assert fg3["interval"]["lo"] == pytest.approx(lo, abs=1e-12)
    assert fg3["interval"]["hi"] == pytest.approx(hi, abs=1e-12)
    assert fg3["interval"]["level"] == 0.8 and fg3["interval"]["method"] == "jeffreys"


def test_ts_interval_by_hand():
    # Variance of points with Jeffreys-mean rates: 2P 2.5/5, 3P 2.5/6, FT 1.5/3
    #   4 * 2^2 * 0.5 * 0.5 + 5 * 3^2 * (2.5/6)(3.5/6) + 2 * 1^2 * 0.5 * 0.5 = 15.4375
    se = math.sqrt(15.4375) / 19.76  # TS% denominator: 2 * (9 + 0.44 * 2)
    z = 1.2815515655446004  # the 90th percentile of the standard normal
    ts = analysis()["metrics"]["ts_pct"]
    assert ts["interval"]["lo"] == pytest.approx(11 / 19.76 - z * se)
    assert ts["interval"]["hi"] == pytest.approx(11 / 19.76 + z * se)
    assert ts["interval"]["method"] == "delta"


def test_comparison_with_the_rest_of_the_team():
    vs = analysis()["metrics"]["fg3_pct"]["vs_rest"]
    reference = 10 / 28
    assert vs["reference"] == pytest.approx(reference)
    assert vs["prob_above"] == pytest.approx(prob_above(2, 5, reference))
    assert vs["wep"] == wording(vs["prob_above"]) == "about as likely as not"
    assert vs["wep_below"] == wording(1 - vs["prob_above"])
    more = attempts_to_confidence(2, 5, reference)
    assert vs["more"] == more.to_dict()
    assert vs["more"]["direction"] == "above" and vs["more"]["attempts"] > 0


def test_every_modelled_metric_gets_an_interval():
    metrics = analysis()["metrics"]
    for metric_id, spec in METRICS.items():
        has_model = spec.binomial is not None or spec.points is not None
        assert ("interval" in metrics[metric_id]) == has_model, metric_id
        assert ("vs_rest" in metrics[metric_id]) == has_model, metric_id


def test_points_metrics_have_no_attempts_to_confidence():
    assert "more" not in analysis()["metrics"]["ts_pct"]["vs_rest"]


def test_without_team_totals_there_is_no_comparison():
    box, _ = parse_csv_text("row_type,min,fgm,fga,fg3m,fg3a,pts\nplayer,20,3,7,1,4,7\n")
    pooled = pool_box(box, get_league("nba"))
    found = uncertainty(compute(pooled)["fg3_pct"], pooled)
    assert "interval" in found and "vs_rest" not in found


def test_zero_attempts_has_no_interval():
    box, _ = parse_csv_text("row_type,min,fgm,fga,fg3m,fg3a,pts\nplayer,20,3,7,0,0,6\n")
    pooled = pool_box(box, get_league("nba"))
    assert uncertainty(compute(pooled)["fg3_pct"], pooled) == {}


def test_impossible_counts_from_an_accepted_input_get_no_interval():
    # FGM 4 of FGA 3 can only reach the analysis through --accept; it must not crash it.
    box, _ = parse_csv_text("row_type,min,fgm,fga,fg3m,fg3a,ftm,fta,pts\nplayer,20,4,3,1,2,0,0,9\n")
    pooled = pool_box(box, get_league("nba"))
    outputs = compute(pooled)
    assert uncertainty(outputs["fg_pct"], pooled) == {}
    assert "interval" not in uncertainty(outputs["ts_pct"], pooled)

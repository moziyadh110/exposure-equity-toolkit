import numpy as np
import pandas as pd
import pytest

from src.models import daily_exposure as de


def test_neighbor_features_leave_one_out_never_uses_own_value():
    xy = np.array([[0.0, 0.0], [10.0, 0.0], [25.0, 0.0]])
    pm = np.array([1.0, 2.0, 100.0])
    idw, near, dist = de.neighbor_features(xy, xy, pm, k=2, power=2, self_index=np.arange(3))
    assert near.tolist() == [2.0, 1.0, 2.0] and dist.tolist() == [10.0, 10.0, 15.0]
    # Site 0: neighbours at 10 km (2.0) and 25 km (100.0), weights 1/100 and 1/625.
    assert idw[0] == pytest.approx((2.0 / 100 + 100.0 / 625) / (1 / 100 + 1 / 625))


def test_held_out_sites_never_feed_features():
    df = pd.DataFrame({"date": pd.Timestamp("2023-06-07"), "x": [0.0, 5.0, 10.0, 15.0],
                       "y": 0.0, "pm25": [10.0, 12.0, 1e6, 14.0]})
    is_source = np.array([True, True, False, True])  # site 2 held out with an absurd value
    out = de.add_neighbor_features(df, is_source, k=3, power=2)
    assert (out[["idw_pm", "nearest_pm"]].to_numpy() < 100).all()
    assert out.loc[2, "nearest_km"] == 5.0


def test_conformal_quantile_is_the_finite_sample_rank():
    # ceil((10 + 1) * 0.8) = 9th smallest residual
    assert de.conformal_quantile(np.arange(1.0, 11.0), alpha=0.2) == 9


def test_conformal_widths_differ_by_predicted_bin_and_fall_back_when_empty():
    # Clean days (pred 5) err by 1; smoke days (pred 50) err by 20. One width per bin keeps both covered.
    pred = np.r_[np.full(50, 5.0), np.full(50, 50.0)]
    sites = pd.DataFrame({"year": 2023, "pm25": np.r_[np.full(50, 6.0), np.full(50, 70.0)],
                          "plume_pop_share_medium": 0.0})
    folds = np.tile([0, 1], 50)
    widths, report = de.conformal(sites, pred, folds, alpha=0.1, edges=[12, 35.5], threshold=35.5)
    assert widths[0][(2023, 0)] == 1 and widths[0][(2023, 2)] == 20
    assert report.set_index("year").loc["all", "coverage_unhealthy_days"] == 1
    # A year with no calibration data in a bin uses the bin's width pooled over years.
    assert de.lookup_widths(widths, [2018], [2]).tolist() == [20]


def test_county_days_prefers_observed_and_bounds_estimates():
    pred = pd.DataFrame({"GEOID": ["01001", "01003", "01005"], "date": pd.Timestamp("2023-06-07"), "year": 2023,
                         "pm25_pred": [20.0, 30.0, 60.0], "nearest_km": [5.0, 40.0, 40.0]})
    sites = pd.DataFrame({"GEOID": ["01001", "01001"], "date": pd.Timestamp("2023-06-07"), "pm25": [40.0, 50.0]})
    widths = (pd.Series({(2023, 0): 3.0, (2023, 1): 6.0, (2023, 2): 25.0}), pd.Series({0: 3.0, 1: 6.0, 2: 25.0}))
    out = de.county_days(pred, sites, widths, [12, 35.5]).set_index("GEOID")
    cols = ["pm25", "pm25_lo", "pm25_hi", "estimated"]
    assert out.loc["01001", cols].tolist() == [45.0, 45.0, 45.0, False]
    assert out.loc["01003", cols].tolist() == [30.0, 24.0, 36.0, True]
    assert out.loc["01005", cols].tolist() == [60.0, 35.0, 85.0, True]


def test_scores_count_caught_unhealthy_days():
    s = de.scores(np.array([10.0, 40.0, 50.0]), np.array([12.0, 38.0, 20.0]), 35.5)
    assert (s["unhealthy_days_observed"], s["unhealthy_days_caught"], s["recall"], s["precision"]) == (2, 1, 0.5, 1.0)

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


def test_conformal_half_width_is_the_finite_sample_quantile():
    sites = pd.DataFrame({"year": 2023, "pm25": np.arange(1.0, 11.0), "plume_pop_share_medium": 0.0})
    oof = np.zeros(10)  # absolute residuals 1..10
    row = de.conformal(sites, oof, alpha=0.2, threshold=35.5).iloc[0]
    # ceil((10 + 1) * 0.8) = 9th smallest residual
    assert row["half_width"] == 9 and row["coverage"] == 0.9


def test_county_days_prefers_observed_and_bounds_estimates():
    pred = pd.DataFrame({"GEOID": ["01001", "01003"], "date": pd.Timestamp("2023-06-07"), "year": 2023,
                         "pm25_pred": [20.0, 30.0], "nearest_km": [5.0, 40.0]})
    sites = pd.DataFrame({"GEOID": ["01001", "01001"], "date": pd.Timestamp("2023-06-07"), "pm25": [40.0, 50.0]})
    out = de.county_days(pred, sites, pd.Series({2023: 6.0})).set_index("GEOID")
    assert out.loc["01001", ["pm25", "pm25_lo", "pm25_hi", "estimated"]].tolist() == [45.0, 45.0, 45.0, False]
    assert out.loc["01003", ["pm25", "pm25_lo", "pm25_hi", "estimated"]].tolist() == [30.0, 24.0, 36.0, True]


def test_scores_count_caught_unhealthy_days():
    s = de.scores(np.array([10.0, 40.0, 50.0]), np.array([12.0, 38.0, 20.0]), 35.5)
    assert (s["unhealthy_days_observed"], s["unhealthy_days_caught"], s["recall"], s["precision"]) == (2, 1, 0.5, 1.0)

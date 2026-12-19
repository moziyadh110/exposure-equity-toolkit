import numpy as np
import pandas as pd
import pytest

from src.core import equity


def test_fractional_rank_is_weighted_midpoint():
    r = equity.fractional_rank(np.array([3.0, 1.0, 2.0]), np.array([2.0, 1.0, 1.0]))
    assert r.tolist() == pytest.approx([0.75, 0.125, 0.375])


def test_concentration_index_sign_and_bounds():
    rank, w = np.arange(5.0), np.ones(5)
    assert equity.concentration_index(np.ones(5), rank, w) == pytest.approx(0)        # even
    assert equity.concentration_index(rank + 1, rank, w) > 0                         # more in vulnerable
    assert equity.concentration_index(5 - rank, rank, w) < 0                         # more in less vulnerable
    # All exposure in the single most vulnerable of n equal units: C = (n - 1) / n
    assert equity.concentration_index(np.r_[0, 0, 0, 0, 1.0], rank, w) == pytest.approx(0.8)


def test_concentration_curve_ends_at_one_and_lies_below_diagonal_when_concentrated_in_vulnerable():
    c = equity.concentration_curve(np.arange(1.0, 6.0), np.arange(5.0), np.ones(5))
    assert c.iloc[-1].tolist() == [1.0, 1.0]
    assert (c["cum_exposure"] <= c["cum_people"] + 1e-12).all()


def test_group_means_are_weighted():
    out = equity.group_means(np.array([10.0, 0.0, 4.0]), np.array(["a", "a", "b"]), np.array([1.0, 3.0, 2.0]))
    assert out.to_dict() == {"a": 2.5, "b": 4.0}


def test_cluster_bootstrap_resamples_whole_clusters():
    df = pd.DataFrame({"state": ["A", "A", "B"], "x": [1, 1, 5]})
    sizes = set(equity.cluster_bootstrap(df, "state", len, n=50, seed=0))
    assert sizes <= {2, 3, 4}  # AA+B, AA+AA, B+B ... always whole states

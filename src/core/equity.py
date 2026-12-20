"""M7 equity metrics: weighted group means, concentration index and curve, state-cluster bootstrap.

The concentration index ranks counties by a vulnerability variable (e.g. SVI) and weights them by people at risk.
It is positive when the exposure is concentrated in more vulnerable counties, negative when in less vulnerable ones,
and 0 when spread evenly. Values describe counties, not individuals (ecological).
"""

import numpy as np
import pandas as pd


def fractional_rank(rank_by: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Weighted fractional rank in (0, 1): the share of total weight ranked below each county, plus half its own."""
    order = np.argsort(rank_by, kind="stable")
    cum = np.cumsum(w[order])
    r = np.empty(len(w))
    r[order] = (cum - w[order] / 2) / cum[-1]
    return r


def concentration_index(h: np.ndarray, rank_by: np.ndarray, w: np.ndarray) -> float:
    """Weighted concentration index: 2 * cov_w(h, r) / mean_w(h)."""
    h, w = np.asarray(h, float), np.asarray(w, float)
    r = fractional_rank(np.asarray(rank_by, float), w)
    mu = np.sum(w * h) / np.sum(w)
    if mu == 0:
        return np.nan
    return 2 * np.sum(w * (h - mu) * (r - 0.5)) / (np.sum(w) * mu)


def concentration_curve(h: np.ndarray, rank_by: np.ndarray, w: np.ndarray) -> pd.DataFrame:
    """Cumulative share of people at risk (ranked least to most vulnerable) vs cumulative share of exposure."""
    order = np.argsort(np.asarray(rank_by, float), kind="stable")
    w, hw = np.asarray(w, float)[order], (np.asarray(h, float) * np.asarray(w, float))[order]
    return pd.DataFrame({"cum_people": np.r_[0, np.cumsum(w) / w.sum()],
                         "cum_exposure": np.r_[0, np.cumsum(hw) / hw.sum()]})


def group_means(h: np.ndarray, group: np.ndarray, w: np.ndarray) -> pd.Series:
    """Weighted mean of h within each group."""
    df = pd.DataFrame({"hw": np.asarray(h, float) * w, "w": w, "g": group})
    s = df.groupby("g", observed=True)[["hw", "w"]].sum()
    return s["hw"] / s["w"]


def cluster_bootstrap(df: pd.DataFrame, cluster: str, stat, n: int, seed: int) -> list:
    """Apply stat(resampled df) n times, resampling whole clusters (e.g. states) with replacement."""
    rng = np.random.default_rng(seed)
    groups = {k: idx for k, idx in df.groupby(cluster).indices.items()}
    keys = np.array(list(groups))
    out = []
    for _ in range(n):
        pick = rng.choice(keys, size=len(keys), replace=True)
        out.append(stat(df.iloc[np.concatenate([groups[k] for k in pick])]))
    return out


def decompose_by_group(h: np.ndarray, rank_by: np.ndarray, w: np.ndarray, group: np.ndarray) -> dict:
    """Split the national concentration index exactly into between-group and within-group parts.

    With national fractional ranks r and group means hbar_g, write h - mu = (hbar_g - mu) + (h - hbar_g):
      between = CI of hbar_g along r: groups with more exposure have more (or fewer) vulnerable people;
      within  = the rest, summed over groups: exposure differences among counties inside each group.
    total = between + within with no residual. Each group's share of `within` is reported too.
    """
    h, w = np.asarray(h, float), np.asarray(w, float)
    r = fractional_rank(np.asarray(rank_by, float), w) - 0.5
    mu = np.sum(w * h) / np.sum(w)
    scale = 2 / (np.sum(w) * mu)
    hbar = pd.Series(group).map(group_means(h, group, w)).to_numpy()
    parts = pd.Series(w * (h - hbar) * r * scale).groupby(np.asarray(group)).sum()
    between = scale * np.sum(w * (hbar - mu) * r)
    return {"total": between + parts.sum(), "between": between, "within": parts.sum(),
            **{f"within_{g}": v for g, v in parts.items()}}

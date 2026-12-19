"""M5: daily PM2.5 for every county-day, May–September (PLAN.md section 8.2, step 2).

- Observed where the county has a monitor that day (mean of its sites); otherwise predicted by XGBoost at the
  county's population-weighted centroid.
- Features: same-day IDW and nearest-monitor values from *other* sites, plume coverage, location, day of year,
  year, population density.
- Held-out-monitor experiment: nearest vs IDW vs XGBoost, random vs spatial-block CV. In spatial CV the neighbour
  features of held-out sites come only from training-fold sites, as they would for an unmonitored county.
- 90% split-conformal intervals per year from spatial out-of-fold residuals.

Outputs: data/interim/pm25_county_day.parquet; reports/daily_heldout_experiment.csv, daily_conformal.csv,
daily_gapfill_by_year.csv.
"""

import logging

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, KFold
from sklearn.neighbors import KDTree
from xgboost import XGBRegressor

from src.common import load_config, path

log = logging.getLogger(__name__)
FEATURES = ["idw_pm", "nearest_pm", "nearest_km", "plume_pop_share", "plume_pop_share_medium",
            "plume_pop_share_heavy", "lat", "lon", "doy", "year", "log_pop_density"]
PLUME_COLS = ["plume_pop_share", "plume_pop_share_medium", "plume_pop_share_heavy"]


def xy_km(lon, lat, crs: str) -> np.ndarray:
    pts = gpd.points_from_xy(lon, lat, crs="EPSG:4326").to_crs(crs)
    return np.c_[pts.x, pts.y] / 1000


def neighbor_features(target_xy, source_xy, source_pm, k: int, power: float, self_index=None):
    """IDW mean of the k nearest sources, nearest source value and its distance (km).

    self_index: for each target, its own position among the sources (leave-one-out), or None.
    """
    loo = self_index is not None
    kk = min(k + loo, len(source_xy))
    dist, ind = KDTree(source_xy).query(target_xy, k=kk)
    if loo:
        dist = np.where(ind == np.asarray(self_index)[:, None], np.inf, dist)
        order = np.argsort(dist, axis=1)[:, : kk - 1]
        dist, ind = np.take_along_axis(dist, order, 1), np.take_along_axis(ind, order, 1)
    w = 1 / np.maximum(dist, 1.0) ** power  # 1 km floor for co-located sites
    return (w * source_pm[ind]).sum(1) / w.sum(1), source_pm[ind[:, 0]], dist[:, 0]


def add_neighbor_features(df: pd.DataFrame, is_source: np.ndarray, k: int, power: float) -> pd.DataFrame:
    """Same-day neighbour features for every row of a site-day table, using only source rows.

    Source rows get leave-one-out features (never their own value); other rows use all sources.
    """
    xy, pm = df[["x", "y"]].to_numpy(), df["pm25"].to_numpy()
    out = np.full((len(df), 3), np.nan)
    for idx in df.groupby("date").indices.values():
        src = idx[is_source[idx]]
        if len(src) < 2:
            continue
        rest = idx[~is_source[idx]]
        out[src] = np.c_[neighbor_features(xy[src], xy[src], pm[src], k, power, np.arange(len(src)))]
        if len(rest):
            out[rest] = np.c_[neighbor_features(xy[rest], xy[src], pm[src], k, power)]
    return df.assign(idw_pm=out[:, 0], nearest_pm=out[:, 1], nearest_km=out[:, 2])


def covariates(cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """County covariates (pop centroid, density) and county-day plume coverage."""
    cty = gpd.read_parquet(path(cfg, "interim", "counties.parquet"))
    area_km2 = cty.geometry.area / 1e6
    cty = pd.DataFrame({"GEOID": cty["GEOID"], "pop_lat": cty["pop_lat"], "pop_lon": cty["pop_lon"],
                        "log_pop_density": np.log1p(cty["pop_2020"] / area_km2)})
    smoke = pd.read_parquet(path(cfg, "interim", "smoke_county_day.parquet"), columns=["GEOID", "date", *PLUME_COLS])
    return cty, smoke


def site_table(cfg: dict, cty: pd.DataFrame, smoke: pd.DataFrame) -> pd.DataFrame:
    """Monitor site-days with covariates, projected coordinates and spatial CV block."""
    pm = pd.read_parquet(path(cfg, "interim", "pm25_site_day.parquet"))
    per_day = pm.groupby("date")["site_id"].transform("nunique")
    pm = pm[per_day >= cfg["pm25"]["min_monitors_per_day"]]
    df = pm.merge(cty[["GEOID", "log_pop_density"]], on="GEOID").merge(smoke, on=["GEOID", "date"])
    xy = xy_km(df["lon"], df["lat"], cfg["crs_equal_area"])
    cell = (xy // cfg["daily_model"]["block_km"]).astype(int).astype(str)
    df = df.assign(x=xy[:, 0], y=xy[:, 1], doy=df["date"].dt.dayofyear, year=df["date"].dt.year,
                   block=np.char.add(np.char.add(cell[:, 0], "_"), cell[:, 1]))
    return df.sort_values(["date", "site_id"]).reset_index(drop=True)


def model(cfg: dict) -> XGBRegressor:
    m = cfg["daily_model"]
    return XGBRegressor(**m["xgb"], tree_method="hist", n_jobs=-1, random_state=m["seed"])


def scores(obs: np.ndarray, pred: np.ndarray, threshold: float) -> dict:
    """RMSE, MAE, R² and how well the method catches unhealthy days."""
    hit_obs, hit_pred = obs >= threshold, pred >= threshold
    caught = (hit_obs & hit_pred).sum()
    return {"n": len(obs), "rmse": np.sqrt(np.mean((pred - obs) ** 2)), "mae": np.mean(np.abs(pred - obs)),
            "r2": 1 - np.sum((pred - obs) ** 2) / np.sum((obs - obs.mean()) ** 2),
            "unhealthy_days_observed": int(hit_obs.sum()), "unhealthy_days_caught": int(caught),
            "recall": caught / max(hit_obs.sum(), 1), "precision": caught / max(hit_pred.sum(), 1)}


def experiment(cfg: dict, sites: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """Held-out-monitor experiment. Returns the score table and spatial out-of-fold XGBoost predictions."""
    m = cfg["daily_model"]
    k, power, thr = m["idw_neighbors"], m["idw_power"], cfg["pm25"]["unhealthy"]
    obs = sites["pm25"].to_numpy()
    preds = {}

    # Random CV: rows split at random; neighbour features from every other site that day.
    feats = add_neighbor_features(sites, np.ones(len(sites), bool), k, power)
    xgb = np.full(len(sites), np.nan)
    for train, test in KFold(m["n_folds"], shuffle=True, random_state=m["seed"]).split(feats):
        xgb[test] = model(cfg).fit(feats.iloc[train][FEATURES], obs[train]).predict(feats.iloc[test][FEATURES])
    preds["random"] = {"nearest": feats["nearest_pm"].to_numpy(), "idw": feats["idw_pm"].to_numpy(), "xgboost": xgb}

    # Spatial CV: whole 200 km blocks held out; held-out sites see only training-fold neighbours.
    near, idw, xgb = (np.full(len(sites), np.nan) for _ in range(3))
    for fold, (train, test) in enumerate(GroupKFold(m["n_folds"]).split(sites, groups=sites["block"])):
        is_train = np.zeros(len(sites), bool)
        is_train[train] = True
        f = add_neighbor_features(sites, is_train, k, power)
        near[test], idw[test] = f["nearest_pm"].to_numpy()[test], f["idw_pm"].to_numpy()[test]
        xgb[test] = model(cfg).fit(f.iloc[train][FEATURES], obs[train]).predict(f.iloc[test][FEATURES])
        log.info("Spatial fold %d: %d test site-days", fold, len(test))
    preds["spatial"] = {"nearest": near, "idw": idw, "xgboost": xgb}

    rows = []
    for cv, methods in preds.items():
        for method, p in methods.items():
            ok = ~np.isnan(p)
            rows.append({"cv": cv, "method": method, **scores(obs[ok], p[ok], thr)})
    return pd.DataFrame(rows), xgb


def conformal(sites: pd.DataFrame, oof: np.ndarray, alpha: float, threshold: float) -> pd.DataFrame:
    """Per-year half-width q of split-conformal intervals (pred ± q) from out-of-fold absolute residuals,
    with coverage overall, on unhealthy days, and by plume level."""
    df = sites.assign(abs_res=np.abs(sites["pm25"] - oof))
    plume = pd.cut(df["plume_pop_share_medium"], [-1, 0, 0.5, 1.01], labels=["none", "partial", "most"])
    rows = []
    for year, g in df.groupby("year"):
        n = len(g)
        rank = min(n, int(np.ceil((n + 1) * (1 - alpha))))  # the ceil((n+1)(1-alpha))-th smallest residual
        q = np.sort(g["abs_res"].to_numpy())[rank - 1]
        covered = g["abs_res"] <= q
        row = {"year": year, "n": n, "half_width": q, "coverage": covered.mean(),
               "coverage_unhealthy_days": covered[g["pm25"] >= threshold].mean()}
        for level, cov in covered.groupby(plume[g.index], observed=False).mean().items():
            row[f"coverage_medium_plume_{level}"] = cov
        rows.append(row)
    return pd.DataFrame(rows)


def predict_counties(cfg: dict, sites: pd.DataFrame, cty: pd.DataFrame, smoke: pd.DataFrame,
                     fitted: XGBRegressor) -> pd.DataFrame:
    """Model prediction at every county's population-weighted centroid for every day with monitors."""
    m = cfg["daily_model"]
    xy = xy_km(cty["pop_lon"], cty["pop_lat"], cfg["crs_equal_area"])
    days = []
    for date, day in sites.groupby("date"):
        idw, near, dist = neighbor_features(xy, day[["x", "y"]].to_numpy(), day["pm25"].to_numpy(),
                                            m["idw_neighbors"], m["idw_power"])
        days.append(cty.assign(date=date, idw_pm=idw, nearest_pm=near, nearest_km=dist))
    df = pd.concat(days, ignore_index=True).merge(smoke, on=["GEOID", "date"])
    df = df.rename(columns={"pop_lat": "lat", "pop_lon": "lon"})
    df = df.assign(doy=df["date"].dt.dayofyear, year=df["date"].dt.year)
    df["pm25_pred"] = fitted.predict(df[FEATURES])
    return df[["GEOID", "date", "year", "pm25_pred", "nearest_km"]]


def county_days(pred: pd.DataFrame, sites: pd.DataFrame, half_width: pd.Series) -> pd.DataFrame:
    """Observed county mean where a monitor reported, else the prediction ± the year's conformal half-width."""
    obs = sites.groupby(["GEOID", "date"])["pm25"].mean().rename("pm25_obs").reset_index()
    df = pred.merge(obs, on=["GEOID", "date"], how="left")
    df["estimated"] = df["pm25_obs"].isna()
    q = df["year"].map(half_width)
    df["pm25"] = df["pm25_obs"].fillna(df["pm25_pred"])
    df["pm25_lo"] = np.where(df["estimated"], df["pm25_pred"] - q, df["pm25_obs"])
    df["pm25_hi"] = np.where(df["estimated"], df["pm25_pred"] + q, df["pm25_obs"])
    return df[["GEOID", "date", "pm25", "pm25_lo", "pm25_hi", "estimated", "pm25_pred", "nearest_km"]]


def main(cfg: dict) -> None:
    cty, smoke = covariates(cfg)
    sites = site_table(cfg, cty, smoke)
    log.info("Training site-days: %d from %d sites", len(sites), sites["site_id"].nunique())

    table, oof = experiment(cfg, sites)
    table.to_csv(path(cfg, "reports", "daily_heldout_experiment.csv"), index=False)
    log.info("Held-out-monitor experiment:\n%s", table.round(3).to_string(index=False))

    thr, alpha = cfg["pm25"]["unhealthy"], cfg["daily_model"]["conformal_alpha"]
    conf = conformal(sites, oof, alpha, thr)
    conf.to_csv(path(cfg, "reports", "daily_conformal.csv"), index=False)
    log.info("Conformal intervals:\n%s", conf.round(3).to_string(index=False))

    m = cfg["daily_model"]
    full = add_neighbor_features(sites, np.ones(len(sites), bool), m["idw_neighbors"], m["idw_power"])
    fitted = model(cfg).fit(full[FEATURES], full["pm25"])
    out = county_days(predict_counties(cfg, sites, cty, smoke, fitted), sites, conf.set_index("year")["half_width"])
    out.to_parquet(path(cfg, "interim", "pm25_county_day.parquet"))

    gap = out.groupby(out["date"].dt.year).agg(county_days=("pm25", "size"), share_estimated=("estimated", "mean"),
                                                median_nearest_km=("nearest_km", "median"))
    gap.to_csv(path(cfg, "reports", "daily_gapfill_by_year.csv"))
    log.info("County-days: %d\n%s", len(out), gap.round(3).to_string())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

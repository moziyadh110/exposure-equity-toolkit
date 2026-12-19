"""M5 (simple check): season-mean PM2.5 per county from site season means by IDW.

A deliberately simple model, used to check the daily model and as a sensitivity exposure (PLAN.md section 8.2,
step 5). Counties with a qualifying monitor get its mean; others get IDW from site means at the
population-weighted centroid. Spatial-block CV compares nearest vs IDW.

Outputs: data/interim/pm25_county_season.parquet; reports/season_pm25_check.csv.
"""

import logging

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from src.common import load_config, path
from src.ingest.download import season_dates
from src.models.daily_exposure import covariates, neighbor_features, xy_km

log = logging.getLogger(__name__)


def site_season_means(pm: pd.DataFrame, months: list[int], min_coverage: float) -> pd.DataFrame:
    """Season mean per site-year, for sites reporting on at least min_coverage of season days."""
    pm = pm.assign(year=pm["date"].dt.year)
    out = (pm.groupby(["site_id", "year"])
             .agg(GEOID=("GEOID", "first"), lat=("lat", "first"), lon=("lon", "first"),
                  pm25=("pm25", "mean"), n_days=("pm25", "size"))
             .reset_index())
    season_len = out["year"].map(lambda y: len(season_dates(y, months)))
    return out[out["n_days"] >= min_coverage * season_len].reset_index(drop=True)


def heldout(sites: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Spatial-block CV of nearest and IDW for site season means, per year."""
    m = cfg["daily_model"]
    rows = []
    for year, g in sites.groupby("year"):
        xy = xy_km(g["lon"], g["lat"], cfg["crs_equal_area"])
        cell = (xy // m["block_km"]).astype(int)
        blocks = [f"{a}_{b}" for a, b in cell]
        obs = g["pm25"].to_numpy()
        near, idw = np.zeros(len(g)), np.zeros(len(g))
        for train, test in GroupKFold(m["n_folds"]).split(g, groups=blocks):
            idw[test], near[test], _ = neighbor_features(xy[test], xy[train], obs[train],
                                                         m["idw_neighbors"], m["idw_power"])
        for method, p in [("nearest", near), ("idw", idw)]:
            rows.append({"year": year, "method": method, "n_sites": len(g),
                         "rmse": np.sqrt(np.mean((p - obs) ** 2)), "r": np.corrcoef(p, obs)[0, 1]})
    return pd.DataFrame(rows)


def county_estimates(sites: pd.DataFrame, cty: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """County season mean: observed (mean of qualifying sites) where available, else IDW of site means."""
    m = cfg["daily_model"]
    target = xy_km(cty["pop_lon"], cty["pop_lat"], cfg["crs_equal_area"])
    out = []
    for year, g in sites.groupby("year"):
        idw, _, _ = neighbor_features(target, xy_km(g["lon"], g["lat"], cfg["crs_equal_area"]),
                                      g["pm25"].to_numpy(), m["idw_neighbors"], m["idw_power"])
        obs = g.groupby("GEOID")["pm25"].mean()
        est = pd.Series(idw, index=cty["GEOID"].to_numpy())
        out.append(pd.DataFrame({"GEOID": cty["GEOID"].to_numpy(), "year": year,
                                 "pm25_season_idw": obs.reindex(est.index).fillna(est).to_numpy(),
                                 "season_observed": est.index.isin(obs.index)}))
    return pd.concat(out, ignore_index=True)


def main(cfg: dict) -> pd.DataFrame:
    cty, _ = covariates(cfg)
    pm = pd.read_parquet(path(cfg, "interim", "pm25_site_day.parquet"))
    sites = site_season_means(pm, cfg["season_months"], cfg["season_model"]["min_site_coverage"])
    est = county_estimates(sites, cty, cfg)
    est.to_parquet(path(cfg, "interim", "pm25_county_season.parquet"))

    daily = pd.read_parquet(path(cfg, "interim", "pm25_county_day.parquet"), columns=["GEOID", "date", "pm25"])
    daily_mean = daily.groupby(["GEOID", daily["date"].dt.year.rename("year")])["pm25"].mean().rename("daily_mean")
    both = est.merge(daily_mean.reset_index(), on=["GEOID", "year"])
    agree = both.groupby("year").apply(lambda g: pd.Series({
        "r_with_daily_model": g["pm25_season_idw"].corr(g["daily_mean"]),
        "mean_diff_vs_daily_model": (g["pm25_season_idw"] - g["daily_mean"]).mean()}), include_groups=False)
    check = heldout(sites, cfg).pivot(index="year", columns="method", values=["rmse", "r"])
    check.columns = [f"cv_{a}_{b}" for a, b in check.columns]
    report = check.join(sites.groupby("year").size().rename("n_sites")).join(agree).reset_index()
    report.to_csv(path(cfg, "reports", "season_pm25_check.csv"), index=False)
    log.info("Season PM2.5 check:\n%s", report.round(3).to_string(index=False))
    return est


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

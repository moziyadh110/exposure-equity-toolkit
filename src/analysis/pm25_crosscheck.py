"""M5 independent check: our daily county PM2.5 against the EPA Downscaler (CDC Tracking), 2018-2022 season days.

The Downscaler fuses the same AQS monitors with CMAQ model output, so it is a different method, not fully
independent data. The useful comparison is on county-days without a monitor, where our values come from XGBoost.
Writes reports/pm25_crosscheck.csv: one row per year and source (monitor / estimated), plus all years.
"""

import logging

import numpy as np
import pandas as pd

from src.common import load_config, path

log = logging.getLogger(__name__)


def load_cdc(cfg: dict) -> pd.DataFrame:
    files = sorted(path(cfg, "raw", "cdc_pm25").glob("cdc_pm25_*.csv"))
    df = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    return pd.DataFrame({
        "GEOID": df["statefips"].str.zfill(2) + df["countyfips"].str.zfill(3),
        "date": pd.to_datetime(df["date"], format="%d%b%Y"),
        "cdc": df["pm25_pop_pred"].astype(float),
    })


def agreement(g: pd.DataFrame, threshold: float) -> pd.Series:
    """Error and unhealthy-day agreement of `ours` against `cdc` for one group of county-days."""
    ours, cdc = g["ours"] >= threshold, g["cdc"] >= threshold
    diff = g["ours"] - g["cdc"]
    return pd.Series({
        "county_days": len(g), "r": g["ours"].corr(g["cdc"]), "bias": diff.mean(), "rmse": np.sqrt((diff**2).mean()),
        "unhealthy_cdc": cdc.sum(), "unhealthy_ours": ours.sum(), "unhealthy_both": (ours & cdc).sum(),
        "share_of_cdc_unhealthy_caught": (ours & cdc).sum() / cdc.sum() if cdc.any() else np.nan,
    })


def compare(ours: pd.DataFrame, cdc: pd.DataFrame, threshold: float) -> pd.DataFrame:
    df = ours.merge(cdc, on=["GEOID", "date"])
    df["year"] = df["date"].dt.year.astype(str)
    df["source"] = np.where(df["estimated"], "estimated", "monitor")
    parts = [df, df.assign(year="all"), df.assign(source="all"), df.assign(year="all", source="all")]
    out = pd.concat(parts).groupby(["year", "source"]).apply(agreement, threshold, include_groups=False)
    return out.reset_index()


def main(cfg: dict) -> pd.DataFrame:
    cdc = load_cdc(cfg)
    cols = ["GEOID", "date", "pm25", "estimated"]
    ours = pd.read_parquet(path(cfg, "interim", "pm25_county_day.parquet"), columns=cols)
    ours = ours[ours["date"].dt.year.isin(cdc["date"].dt.year.unique())].rename(columns={"pm25": "ours"})
    out = compare(ours, cdc, cfg["pm25"]["unhealthy"])
    matched = out.query("year == 'all' and source == 'all'")["county_days"].iloc[0]
    log.info("Cross-check: matched %d of our %d county-days (%.1f%%); Connecticut planning regions and a few counties"
             " with old or missing codes are not in the CDC data", matched, len(ours), 100 * matched / len(ours))
    out.to_csv(path(cfg, "reports", "pm25_crosscheck.csv"), index=False)
    log.info("PM2.5 cross-check against the EPA Downscaler:\n%s", out.round(3).to_string(index=False))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

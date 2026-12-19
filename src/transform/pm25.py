"""M2 adapter: EPA AirData daily PM2.5 (88101) -> one row per monitoring site per season day."""

import logging

import pandas as pd

from src.common import path
from src.transform.counties import assign_county

log = logging.getLogger(__name__)
COLUMNS = ["State Code", "County Code", "Site Num", "POC", "Latitude", "Longitude", "Pollutant Standard",
           "Date Local", "Event Type", "Arithmetic Mean"]


def tidy(raw: pd.DataFrame, standard: str, months: list[int]) -> pd.DataFrame:
    """Site-day PM2.5 (µg/m³), averaged over co-located monitors (POCs).

    Keeps the regulatory daily rows and wildfire days: 'Excluded' rows are the event-removed duplicates of 'Included'.
    """
    df = raw[(raw["Pollutant Standard"] == standard) & (raw["Event Type"] != "Excluded")]
    df = df.assign(date=pd.to_datetime(df["Date Local"]))
    df = df[df["date"].dt.month.isin(months)]
    df = df.assign(GEOID=df["State Code"] + df["County Code"], site_id=lambda d: d["GEOID"] + d["Site Num"],
                   lat=df["Latitude"].astype(float), lon=df["Longitude"].astype(float),
                   pm25=df["Arithmetic Mean"].astype(float))
    return (df.groupby(["site_id", "date"])
              .agg(GEOID=("GEOID", "first"), lat=("lat", "first"), lon=("lon", "first"),
                   pm25=("pm25", "mean"), n_poc=("POC", "nunique"))
              .reset_index())


def load(cfg: dict, year: int, counties) -> pd.DataFrame:
    raw = pd.read_csv(path(cfg, "raw", "airdata", f"daily_88101_{year}.zip"), dtype=str, keep_default_na=False,
                      usecols=COLUMNS)
    df = assign_county(tidy(raw, cfg["pm25"]["pollutant_standard"], cfg["season_months"]), counties)
    log.info("PM2.5 %d: %d site-days, %d sites", year, len(df), df["site_id"].nunique())
    return df.reset_index(drop=True)

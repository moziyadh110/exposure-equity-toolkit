"""M1: 2020 tract population points and population-weighted county centroids."""

import logging

import pandas as pd

from src.common import path
from src.transform.counties import assign_county

log = logging.getLogger(__name__)


def tracts(cfg: dict, counties) -> pd.DataFrame:
    """One row per tract: GEOID (2023 county), pop, lat, lon (tract center of population)."""
    raw = pd.read_csv(path(cfg, "raw", "tract_centroids", "CenPop2020_Mean_TR.txt"), dtype=str, encoding="utf-8-sig")
    df = pd.DataFrame({
        "GEOID": raw["STATEFP"].str.zfill(2) + raw["COUNTYFP"].str.zfill(3),
        "pop": raw["POPULATION"].astype(int),
        "lat": raw["LATITUDE"].astype(float),
        "lon": raw["LONGITUDE"].astype(float),
    })
    df = assign_county(df, counties)
    log.info("Tracts: %d in %d counties, population %d", len(df), df["GEOID"].nunique(), df["pop"].sum())
    return df.reset_index(drop=True)


def county_centroids(tr: pd.DataFrame) -> pd.DataFrame:
    """Population-weighted centroid and 2020 population per county."""
    weighted = tr.assign(wlat=tr["lat"] * tr["pop"], wlon=tr["lon"] * tr["pop"])
    w = weighted.groupby("GEOID")[["wlat", "wlon", "pop"]].sum()
    out = pd.DataFrame({"pop_lat": w["wlat"] / w["pop"], "pop_lon": w["wlon"] / w["pop"], "pop_2020": w["pop"]})
    return out.reset_index()

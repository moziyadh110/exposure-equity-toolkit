"""M2 adapter: CDC PLACES county prevalence -> one row per county.

Output columns: GEOID, places_year, asthma_crude, asthma_adj, copd_crude, copd_adj (percent of adults).
Crude prevalence is used for counts of people; age-adjusted for comparing counties.
"""

import pandas as pd

from src.common import drop_excluded_states, fips5, path

COLUMN_NAMES = {
    ("CASTHMA", "CrdPrv"): "asthma_crude",
    ("CASTHMA", "AgeAdjPrv"): "asthma_adj",
    ("COPD", "CrdPrv"): "copd_crude",
    ("COPD", "AgeAdjPrv"): "copd_adj",
}


def tidy(raw: pd.DataFrame) -> pd.DataFrame:
    """Long PLACES rows -> wide county table for the contiguous US."""
    df = raw[raw["stateabbr"] != "US"]  # national total row (locationid 59)
    df = df.assign(GEOID=fips5(df["locationid"]))
    df = drop_excluded_states(df)
    df["column"] = [COLUMN_NAMES.get(k) for k in zip(df["measureid"], df["datavaluetypeid"])]
    df = df.dropna(subset=["column"])
    wide = df.pivot(index="GEOID", columns="column", values="data_value").reset_index()
    years = df.groupby("GEOID")["year"].max().rename("places_year")
    return wide.merge(years, on="GEOID")[["GEOID", "places_year", *COLUMN_NAMES.values()]]


def load(cfg: dict, key: str = "places") -> pd.DataFrame:
    """Read the downloaded PLACES release named by `key` in config (places or places_2025)."""
    release = cfg["sources"][key]["release"]
    raw = pd.read_csv(path(cfg, "raw", "places", f"places_{release}.csv"), dtype={"locationid": str})
    return tidy(raw)

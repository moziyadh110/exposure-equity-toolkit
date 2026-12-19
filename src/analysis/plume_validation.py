"""Plume validation (PLAN.md section 8.2, step 4): how often is a smoke plume overhead also unhealthy air at the ground?

Uses monitored county-days only (observed PM2.5, nothing modeled). Plume level = the densest HMS level covering at
least half of the county's residents. Agreement treats "plume overhead" as a test for "PM2.5 >= 35.5".

Outputs: reports/plume_validation_levels.csv, reports/plume_validation_agreement.csv.
"""

import logging

import numpy as np
import pandas as pd

from src.common import load_config, path
from src.features.build_table import STATE_REGION

log = logging.getLogger(__name__)
LEVELS = ["none", "light", "medium", "heavy"]


def plume_level(df: pd.DataFrame, share: float) -> pd.Series:
    """Densest plume level over >= `share` of residents."""
    level = np.select([df["plume_pop_share_heavy"] >= share, df["plume_pop_share_medium"] >= share,
                       df["plume_pop_share"] >= share], ["heavy", "medium", "light"], "none")
    return pd.Series(pd.Categorical(level, LEVELS, ordered=True), index=df.index)


def agreement(plume: pd.Series, unhealthy: pd.Series) -> dict:
    """Plume overhead as a test for unhealthy PM2.5."""
    tp, fp = (plume & unhealthy).sum(), (plume & ~unhealthy).sum()
    fn, tn = (~plume & unhealthy).sum(), (~plume & ~unhealthy).sum()
    return {"county_days": len(plume), "plume_days": int(plume.sum()), "unhealthy_days": int(unhealthy.sum()),
            "sensitivity": tp / max(tp + fn, 1),      # unhealthy days that had a plume overhead
            "precision": tp / max(tp + fp, 1),        # plume days that were unhealthy at the ground
            "specificity": tn / max(tn + fp, 1)}


def monitored_county_days(cfg: dict) -> pd.DataFrame:
    smoke = pd.read_parquet(path(cfg, "interim", "smoke_county_day.parquet"))
    pm = pd.read_parquet(path(cfg, "interim", "pm25_county_day.parquet"),
                         columns=["GEOID", "date", "pm25", "estimated"])
    df = smoke.merge(pm[~pm["estimated"]], on=["GEOID", "date"])
    return df.assign(year=df["date"].dt.year, region=df["GEOID"].str[:2].map(STATE_REGION),
                     level=plume_level(df, cfg["smoke"]["min_pop_share"]))


def main(cfg: dict) -> dict:
    df = monitored_county_days(cfg)
    thr = cfg["pm25"]["unhealthy"]
    unhealthy, plume = df["pm25"] >= thr, df["level"] != "none"

    levels = (df.groupby(["year", "level"], observed=False)["pm25"]
                .agg(county_days="size", median="median", p90=lambda s: s.quantile(0.9),
                     share_unhealthy=lambda s: (s >= thr).mean())
                .reset_index())
    levels.to_csv(path(cfg, "reports", "plume_validation_levels.csv"), index=False)

    rows = [{"year": "all", "region": "all", **agreement(plume, unhealthy)}]
    rows += [{"year": y, "region": "all", **agreement(plume[g.index], unhealthy[g.index])}
             for y, g in df.groupby("year")]
    rows += [{"year": "all", "region": r, **agreement(plume[g.index], unhealthy[g.index])}
             for r, g in df.groupby("region")]
    agree = pd.DataFrame(rows)
    agree.to_csv(path(cfg, "reports", "plume_validation_agreement.csv"), index=False)
    log.info("Plume validation (monitored county-days):\n%s", agree.round(3).to_string(index=False))
    return {"plume_days_unhealthy_share": agree.iloc[0]["precision"],
            "unhealthy_days_with_plume_share": agree.iloc[0]["sensitivity"]}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

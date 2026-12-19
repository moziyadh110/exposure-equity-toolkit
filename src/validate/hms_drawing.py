"""Diagnostic: how HMS analysts drew smoke each year (PLAN.md section 8.2, step 4 motivation).

From 2021, analysts drew far fewer but much larger light-smoke polygons. "Plume overhead" days therefore rise
partly because of drawing practice, so plume-only day counts are not compared across years on their own; the
PM2.5-confirmed unhealthy smoke day is. Writes reports/hms_drawing_by_year.csv.
"""

import logging

import geopandas as gpd
import pandas as pd

from src.common import load_config, path
from src.transform.smoke_days import hms_files

log = logging.getLogger(__name__)


def polygons(cfg: dict) -> pd.DataFrame:
    """One row per day and density: polygon count and total drawn area (km²)."""
    rows = []
    for f in hms_files(cfg):
        g = gpd.read_file(f).to_crs(cfg["crs_equal_area"])
        g["km2"] = g.area / 1e6
        for density, sub in g.groupby("Density"):
            rows.append({"date": pd.Timestamp(f.stem[-8:]), "density": density, "n": len(sub), "km2": sub["km2"].sum()})
    return pd.DataFrame(rows)


def summarize(poly: pd.DataFrame, smoke: pd.DataFrame, share: float) -> pd.DataFrame:
    """Per year: polygons and area drawn per day by density; mean plume days per county (any vs medium+)."""
    poly = poly.assign(year=poly["date"].dt.year)
    days = poly.groupby("year")["date"].nunique()
    drawn = poly.pivot_table(index="year", columns="density", values=["n", "km2"], aggfunc="sum").div(days, axis=0)
    drawn.columns = [f"{'polygons' if a == 'n' else 'km2'}_per_day_{b.lower()}" for a, b in drawn.columns]
    sm = smoke.assign(year=smoke["date"].dt.year,
                      any_day=smoke["plume_pop_share"] >= share, medium_day=smoke["plume_pop_share_medium"] >= share)
    per_county = sm.groupby(["year", "GEOID"])[["any_day", "medium_day"]].sum().groupby("year").mean()
    per_county.columns = ["plume_days_any_per_county", "plume_days_medium_per_county"]
    return drawn.join(per_county).reset_index()


def main(cfg: dict) -> pd.DataFrame:
    smoke = pd.read_parquet(path(cfg, "interim", "smoke_county_day.parquet"))
    out = summarize(polygons(cfg), smoke, cfg["smoke"]["min_pop_share"])
    dest = path(cfg, "reports", "hms_drawing_by_year.csv")
    out.to_csv(dest, index=False)
    log.info("Wrote %s", dest)
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(main(load_config()).round(2).to_string(index=False))

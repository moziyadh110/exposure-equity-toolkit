"""M1/M2: daily HMS plume coverage per county (PLAN.md section 8.2, step 1).

For every county and season day:
  plume_pop_share          share of residents (2020 tract centers of population) under any plume
  plume_pop_share_medium   ... under a medium or heavy plume
  plume_pop_share_heavy    ... under a heavy plume
  plume_area_share_medium  share of county area under a medium or heavy plume (area-rule sensitivity)
  plume_centroid_medium    county centroid under a medium or heavy plume (centroid-rule sensitivity)
Thresholds that turn these shares into "smoke days" live in config.yaml and are applied in the features stage.
"""

import logging
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from src.common import path

log = logging.getLogger(__name__)
DENSITY_LEVEL = {"Light": 1, "Medium": 2, "Heavy": 3}


class Grid:
    """County and tract arrays in the equal-area CRS, prepared once and reused for every day."""

    def __init__(self, counties: gpd.GeoDataFrame, tracts: pd.DataFrame):
        self.geoid = counties["GEOID"].to_numpy()
        self.geoms = counties.geometry.to_numpy()
        shapely.prepare(self.geoms)
        self.area = shapely.area(self.geoms)
        c = shapely.centroid(self.geoms)
        self.cx, self.cy = shapely.get_x(c), shapely.get_y(c)
        self.tree = shapely.STRtree(self.geoms)
        pts = gpd.points_from_xy(tracts["lon"], tracts["lat"], crs="EPSG:4326").to_crs(counties.crs)
        self.tx, self.ty = pts.x, pts.y
        self.tract_county = pd.Index(self.geoid).get_indexer(tracts["GEOID"])
        if (self.tract_county < 0).any():
            raise ValueError("Tracts with a GEOID not in the county table")
        self.pop = tracts["pop"].to_numpy(float)
        self.county_pop = np.bincount(self.tract_county, weights=self.pop, minlength=len(self.geoid))


def day_shares(plumes: gpd.GeoDataFrame, grid: Grid) -> pd.DataFrame:
    """Plume coverage for every county on one day. `plumes` must be in the grid's CRS with a Density column."""
    level = plumes["Density"].map(DENSITY_LEVEL).to_numpy()
    geoms = shapely.make_valid(plumes.geometry.to_numpy())
    n = len(grid.geoid)
    out = {"GEOID": grid.geoid}
    for col, min_level in [("plume_pop_share", 1), ("plume_pop_share_medium", 2), ("plume_pop_share_heavy", 3)]:
        sel = geoms[level >= min_level]
        if len(sel) == 0:
            out[col] = np.zeros(n)
            if min_level == 2:
                out["plume_area_share_medium"], out["plume_centroid_medium"] = np.zeros(n), np.zeros(n, bool)
            continue
        plume = shapely.union_all(sel)
        shapely.prepare(plume)
        inside = shapely.contains_xy(plume, grid.tx, grid.ty)
        covered = np.bincount(grid.tract_county, weights=grid.pop * inside, minlength=n)
        out[col] = np.divide(covered, grid.county_pop, out=np.zeros(n), where=grid.county_pop > 0)
        if min_level == 2:
            area = np.zeros(n)
            hit = grid.tree.query(plume, predicate="intersects")
            area[hit] = shapely.area(shapely.intersection(grid.geoms[hit], plume)) / grid.area[hit]
            out["plume_area_share_medium"] = np.clip(area, 0, 1)
            out["plume_centroid_medium"] = shapely.contains_xy(plume, grid.cx, grid.cy)
    return pd.DataFrame(out)


def hms_files(cfg: dict) -> list[Path]:
    return sorted(path(cfg, "raw", "hms_smoke").rglob("hms_smoke*.zip"))


def build(cfg: dict, counties: gpd.GeoDataFrame, tracts: pd.DataFrame) -> pd.DataFrame:
    """County-day plume coverage for every downloaded HMS day."""
    grid = Grid(counties, tracts)
    days = []
    for f in hms_files(cfg):
        plumes = gpd.read_file(f).to_crs(counties.crs)
        unknown = ~plumes["Density"].isin(DENSITY_LEVEL)
        if unknown.any():
            log.warning("%s: %d plumes with unknown density %s dropped", f.name, unknown.sum(),
                        plumes.loc[unknown, "Density"].unique())
        day = day_shares(plumes[~unknown], grid)
        day.insert(1, "date", datetime.strptime(f.stem[-8:], "%Y%m%d"))
        days.append(day)
    out = pd.concat(days, ignore_index=True)
    log.info("Smoke county-days: %d (%d days x %d counties)", len(out), len(days), len(grid.geoid))
    return out

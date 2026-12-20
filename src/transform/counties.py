"""M1 geo spine: 2023 county boundaries for the contiguous US, and county assignment for points."""

import logging

import geopandas as gpd
import pandas as pd

from src.common import drop_excluded_states, path

log = logging.getLogger(__name__)


def load(cfg: dict) -> gpd.GeoDataFrame:
    """Counties in the equal-area CRS: GEOID, name, state, lat, lon (geometric centroid), geometry.

    name is the Census full name (NAMELSAD), e.g. "Baltimore city" vs "Baltimore County".
    """
    raw = gpd.read_file(path(cfg, "raw", "counties", "cb_2023_us_county_500k.zip"))
    gdf = drop_excluded_states(raw).to_crs(cfg["crs_equal_area"])
    centroid = gdf.geometry.centroid.to_crs("EPSG:4326")
    out = gpd.GeoDataFrame(
        {"GEOID": gdf["GEOID"], "name": gdf["NAMELSAD"], "state": gdf["STUSPS"], "lat": centroid.y, "lon": centroid.x},
        geometry=gdf.geometry,
    )
    log.info("Counties: %d", len(out))
    return out.sort_values("GEOID").reset_index(drop=True)


def assign_county(df: pd.DataFrame, counties: gpd.GeoDataFrame) -> pd.DataFrame:
    """Keep points in the counties' states; fix GEOIDs not in the boundary file by location.

    Needed because 2020 tracts and some AirData sites still use Connecticut's old county codes,
    while the 2023 boundaries use its planning regions. Expects GEOID, lat, lon columns.
    """
    df = df[df["GEOID"].str[:2].isin(set(counties["GEOID"].str[:2]))].copy()
    unknown = ~df["GEOID"].isin(counties["GEOID"])
    if unknown.any():
        pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(df.loc[unknown, "lon"], df.loc[unknown, "lat"]),
                               index=df.index[unknown], crs="EPSG:4326").to_crs(counties.crs)
        hit = gpd.sjoin_nearest(pts, counties[["GEOID", "geometry"]], distance_col="dist_m")
        hit = hit[~hit.index.duplicated()]
        df.loc[hit.index, "GEOID"] = hit["GEOID"]
        log.info("Reassigned %d points by location (max distance %.0f m)", len(hit), hit["dist_m"].max())
    return df

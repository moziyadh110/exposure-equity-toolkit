import geopandas as gpd
import pandas as pd
from shapely.geometry import box

CRS = "EPSG:5070"


def two_counties():
    """Two 10 km squares side by side in an equal-area CRS."""
    return gpd.GeoDataFrame({"GEOID": ["09110", "09120"]}, geometry=[box(0, 0, 10_000, 10_000),
                            box(10_000, 0, 20_000, 10_000)], crs=CRS)


def tracts_for(counties, xy_pop):
    pts = gpd.GeoSeries(gpd.points_from_xy([p[0] for p in xy_pop], [p[1] for p in xy_pop]), crs=CRS).to_crs(4326)
    return pd.DataFrame({"GEOID": [p[3] for p in xy_pop], "pop": [p[2] for p in xy_pop], "lat": pts.y, "lon": pts.x})

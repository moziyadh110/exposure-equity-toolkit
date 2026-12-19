import geopandas as gpd
import pytest
from shapely.geometry import box

from src.transform import smoke_days
from tests.helpers import CRS, tracts_for, two_counties


def test_day_shares_weights_by_population():
    cty = two_counties()
    # County 1: 900 people west (x=2 km), 100 east (x=8 km). County 2: 500 people.
    tr = tracts_for(cty, [(2_000, 5_000, 900, "09110"), (8_000, 5_000, 100, "09110"), (15_000, 5_000, 500, "09120")])
    grid = smoke_days.Grid(cty, tr)
    # Medium plume over the west 5 km of county 1 only: half its area, 90% of its residents, not its centroid.
    plumes = gpd.GeoDataFrame({"Density": ["Medium"]}, geometry=[box(0, 0, 5_000, 10_000)], crs=CRS)
    out = smoke_days.day_shares(plumes, grid).set_index("GEOID")
    assert out.loc["09110", "plume_pop_share"] == pytest.approx(0.9)
    assert out.loc["09110", "plume_pop_share_medium"] == pytest.approx(0.9)
    assert out.loc["09110", "plume_area_share_medium"] == pytest.approx(0.5)
    assert not out.loc["09110", "plume_centroid_medium"]
    assert out.loc["09110", "plume_pop_share_heavy"] == 0
    assert out.loc["09120"].drop("plume_centroid_medium").sum() == 0


def test_day_shares_light_plume_counts_only_as_any_density():
    cty = two_counties()
    tr = tracts_for(cty, [(5_000, 5_000, 100, "09110"), (15_000, 5_000, 100, "09120")])
    plumes = gpd.GeoDataFrame({"Density": ["Light"]}, geometry=[box(-1, -1, 30_000, 30_000)], crs=CRS)
    out = smoke_days.day_shares(plumes, smoke_days.Grid(cty, tr))
    assert out["plume_pop_share"].tolist() == [1.0, 1.0]
    assert out["plume_pop_share_medium"].sum() == 0 and out["plume_area_share_medium"].sum() == 0

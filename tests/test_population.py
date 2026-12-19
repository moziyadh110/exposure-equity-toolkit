import pandas as pd

from src.transform import population
from src.transform.counties import assign_county
from tests.helpers import tracts_for, two_counties


def test_assign_county_fixes_old_codes_by_location_and_drops_other_states():
    cty = two_counties()
    tr = tracts_for(cty, [(15_000, 5_000, 10, "09001"), (5_000, 5_000, 10, "09110"), (5_000, 5_000, 10, "80001")])
    out = assign_county(tr, cty)
    assert out["GEOID"].tolist() == ["09120", "09110"]  # old CT code fixed; Mexico (80) dropped


def test_county_centroids_are_population_weighted():
    tr = pd.DataFrame({"GEOID": ["01001", "01001"], "pop": [3, 1], "lat": [30.0, 34.0], "lon": [-90.0, -86.0]})
    row = population.county_centroids(tr).iloc[0]
    assert (row["pop_lat"], row["pop_lon"], row["pop_2020"]) == (31.0, -89.0, 4)

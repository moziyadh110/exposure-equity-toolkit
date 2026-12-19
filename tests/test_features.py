import pandas as pd
import pytest

from src.common import load_config
from src.features import build_table as bt

CFG = load_config()


def county_days():
    """One county, four days in 2023: plume+high PM, plume+low PM (high upper bound), no plume+high PM, nothing."""
    dates = pd.date_range("2023-06-01", periods=4)
    smoke = pd.DataFrame({"GEOID": "24510", "date": dates, "plume_pop_share": [0.9, 0.8, 0.1, 0.0],
                          "plume_pop_share_medium": [0.6, 0.0, 0.0, 0.0],
                          "plume_area_share_medium": [0.3, 0.0, 0.0, 0.0],
                          "plume_centroid_medium": [True, False, False, False], "plume_pop_share_heavy": 0.0})
    pm = pd.DataFrame({"GEOID": "24510", "date": dates, "pm25": [60.0, 20.0, 40.0, 5.0],
                       "pm25_hi": [70.0, 40.0, 50.0, 9.0]})
    season = pd.DataFrame({"GEOID": ["24510"], "year": [2023], "pm25_season_idw": [12.0]})
    return smoke, pm, season


def test_county_year_counts_each_definition():
    row = bt.county_year(*county_days(), CFG).iloc[0]
    assert row["smoke_pm_days"] == 1          # day 1 only: plume and PM >= 35.5
    assert row["smoke_pm_days_possible"] == 2  # days 1-2: plume and upper bound >= 35.5
    assert row["pm_days"] == 2                 # days 1 and 3
    assert row["smoke_days_any"] == 2 and row["smoke_days_medium_plus"] == 1
    assert row["smoke_days_medium_plus_area"] == 1 and row["smoke_days_centroid"] == 1
    assert row["pm25_season_mean"] == pytest.approx(31.25) and row["pm25_season_idw"] == 12.0
    bt.check_panel(bt.county_year(*county_days(), CFG), n_days=153)


def test_check_panel_rejects_impossible_nesting():
    panel = bt.county_year(*county_days(), CFG).assign(smoke_pm_days=5)
    with pytest.raises(ValueError, match="PM2.5 days"):
        bt.check_panel(panel, n_days=153)


def test_analysis_table_uses_2023_and_baseline_mean_and_counts_people():
    cols = list(bt.EXPOSURES)
    panel = pd.DataFrame([{"GEOID": "24510", "year": y, **{c: v for c in cols}}
                          for y, v in [(2018, 1), (2019, 2), (2020, 3), (2021, 4), (2022, 5), (2023, 10)]])
    cty = pd.DataFrame({"GEOID": ["24510"], "name": "Baltimore city", "state": "MD", "pop_2020": 585708,
                        "pop_lat": 39.3, "pop_lon": -76.6})
    svi = pd.DataFrame({"GEOID": ["24510"], "svi_overall": 0.9, "adults": 1000})
    places = pd.DataFrame({"GEOID": ["24510"], "asthma_crude": 12.0, "copd_crude": 8.0})
    row = bt.analysis_table(panel, cty, places, svi, CFG).iloc[0]
    assert row["smoke_pm_days"] == 10 and row["smoke_pm_days_base"] == 3
    assert row["region"] == "South" and row["asthma_adults"] == 120 and row["copd_adults"] == 80

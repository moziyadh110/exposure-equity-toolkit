import pandas as pd

from src.common import load_config
from src.validate import checks

CFG = load_config()
CT = sorted(checks.CT_PLANNING_REGIONS)


def tables():
    """Smallest valid set of interim tables: Alabama county + the 9 CT planning regions, one season day each year."""
    ids = ["01001", *CT]
    n = len(ids)
    counties = pd.DataFrame({"GEOID": ids, "pop_2020": 1000, "pop_lat": 35.0, "pop_lon": -80.0})
    places = pd.DataFrame({"GEOID": ids, "places_year": 2022, "asthma_crude": 10.0, "asthma_adj": 10.0,
                           "copd_crude": 6.0, "copd_adj": 5.0})
    svi = pd.DataFrame({"GEOID": ids, **{c: 0.5 for c in ["svi_overall", "svi_socioeconomic", "svi_household",
                        "svi_minority", "svi_housing_transport"]}, "adults": 800, "pct_65plus": 17.0})
    days = pd.date_range("2018-05-01", periods=1)
    cfg = {**CFG, "season_months": [5]}
    smoke = pd.DataFrame({"GEOID": ids * len(days), "date": days.repeat(n), "plume_pop_share": 0.6,
                          "plume_pop_share_medium": 0.4, "plume_pop_share_heavy": 0.1, "plume_area_share_medium": 0.3})
    pm25 = pd.DataFrame({"site_id": [f"s{i}" for i in range(25)], "date": days[0], "GEOID": "01001", "pm25": 8.0})
    t = {"counties": counties, "tracts": counties.assign(pop=10)[["GEOID", "pop"]], "places": places, "svi": svi,
         "pm25": pm25, "smoke": smoke}
    return t, cfg


def failed(report):
    return report.loc[~report["passed"], "check"].tolist()


def test_valid_tables_pass_except_missing_days():
    t, cfg = tables()
    cfg = {**cfg, "spine": {**cfg["spine"], "baseline": [2018, 2018], "year": 2018}}
    t["smoke"] = pd.concat([t["smoke"].assign(date=d) for d in pd.date_range("2018-05-01", "2018-05-31")])
    t["pm25"] = pd.concat([t["pm25"].assign(date=d) for d in pd.date_range("2018-05-01", "2018-05-31")])
    assert failed(checks.validate(t, cfg)) == []


def test_catches_old_ct_codes_bad_ranges_and_unnested_shares():
    t, cfg = tables()
    t["places"].loc[1, "GEOID"] = "09001"           # old Connecticut county
    t["svi"].loc[0, "svi_overall"] = 1.5
    t["smoke"].loc[0, "plume_pop_share_heavy"] = 0.9  # heavy > medium+
    t["pm25"].loc[0, "pm25"] = -20
    out = failed(checks.validate(t, cfg))
    for check in ["Connecticut uses planning regions", "svi_overall in [0, 1]", "heavy <= medium+ <= any",
                  "pm25 in valid range", "every season day present"]:
        assert check in out

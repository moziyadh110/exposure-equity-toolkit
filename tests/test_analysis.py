import numpy as np
import pandas as pd
import pytest

from src.analysis import burden, plume_validation
from src.analysis.places_sensitivity import headline
from src.common import load_config

CFG = load_config()


def table():
    """Four counties in two regions."""
    return pd.DataFrame({
        "GEOID": ["01001", "01003", "36001", "36003"], "state": ["AL", "AL", "NY", "NY"],
        "region": ["South", "South", "Northeast", "Northeast"],
        "smoke_pm_days": [0.0, 2.0, 8.0, 10.0], "smoke_pm_days_base": [0.0, 0.0, 0.0, 4.0],
        "asthma_adults": [100.0, 100.0, 200.0, 100.0], "adults": [1000.0, 1000.0, 2000.0, 1000.0],
        "asthma_adj": [9.0, 12.0, 12.5, 10.0], "asthma_crude": [10.0, 10.0, 10.0, 10.0],
        "svi_overall": [0.1, 0.9, 0.8, 0.3]})


def test_burden_sums_person_days_by_region_and_us():
    b = burden.burden_by_region(table(), "smoke_pm_days", ["asthma_adults"]).set_index("region")
    assert b.loc["US", "person_days_2023"] == 100 * 2 + 200 * 8 + 100 * 10
    assert b.loc["US", "person_days_baseline"] == 400 and b.loc["US", "ratio"] == 7
    assert b.loc["South", "people_in_counties_with_any_2023"] == 100


def test_flags_follow_config_thresholds():
    out = burden.flags(table(), "smoke_pm_days", CFG).set_index("GEOID")
    # Newly exposed: baseline <= median (0) and 2023 >= 75th percentile (8.5): none... 36001 has 8 < 8.5
    assert not out["newly_exposed"].any()
    # Triple burden needs top-10% smoke (>= 9.4), top-25% asthma (>= 12.125) and SVI >= 0.75: none here
    assert not out["triple_burden"].any()
    t = table().assign(smoke_pm_days=[0.0, 2.0, 10.0, 8.0])
    out = burden.flags(t, "smoke_pm_days", CFG).set_index("GEOID")
    assert out["triple_burden"].tolist() == [False, False, True, False]
    assert out["newly_exposed"].tolist() == [False, False, True, False]


def test_quintiles_cut_svi_into_fifths():
    q = burden.svi_quintile(pd.Series([0.0, 0.2, 0.21, 0.99, 1.0]))
    assert q.astype(str).tolist() == ["Q1 (least vulnerable)", "Q1 (least vulnerable)", "Q2",
                                      "Q5 (most vulnerable)", "Q5 (most vulnerable)"]


def test_plume_level_and_agreement():
    df = pd.DataFrame({"plume_pop_share": [0.0, 0.6, 0.9, 0.9], "plume_pop_share_medium": [0.0, 0.1, 0.7, 0.9],
                       "plume_pop_share_heavy": [0.0, 0.0, 0.2, 0.8]})
    assert plume_validation.plume_level(df, 0.5).astype(str).tolist() == ["none", "light", "medium", "heavy"]
    a = plume_validation.agreement(pd.Series([True, True, True, False]), pd.Series([True, False, False, True]))
    assert (a["sensitivity"], a["precision"], a["specificity"]) == (0.5, pytest.approx(1 / 3), 0.0)


def test_places_headline_drops_missing_counties_and_recounts_people():
    prev = pd.DataFrame({"GEOID": ["01001", "01003", "36001"], "asthma_crude": [20.0, 20.0, 20.0]})  # no 36003
    h = headline(table(), prev, "smoke_pm_days", "svi_overall")
    assert h["counties"] == 3 and h["adults_with_asthma"] == 800
    assert h["asthma_smoke_days_2023"] == 200 * 2 + 400 * 8


def test_places_headline_skips_counties_without_estimate():
    prev = pd.DataFrame({"GEOID": ["01001", "01003", "36001", "36003"], "asthma_crude": [20.0, 20.0, 20.0, None]})
    h = headline(table(), prev, "smoke_pm_days", "svi_overall")
    assert h["counties"] == 3 and not np.isnan(h["concentration_index_2023"])

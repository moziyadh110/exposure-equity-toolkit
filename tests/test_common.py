import pandas as pd
import pytest

from src.common import baseline_years, drop_excluded_states, fips5, load_config


def test_fips5_pads_ints_floats_and_strings():
    out = fips5(pd.Series([1001, 1001.0, "1001", " 06037 "]))
    assert out.tolist() == ["01001", "01001", "01001", "06037"]


def test_fips5_rejects_non_numeric():
    with pytest.raises(ValueError):
        fips5(pd.Series(["01001", "abc"]))


def test_config_loads_and_baseline_is_inclusive():
    cfg = load_config()
    assert baseline_years(cfg) == [2018, 2019, 2020, 2021, 2022]
    assert cfg["spine"]["year"] == 2023


def test_drop_excluded_states_keeps_contiguous_counties_only():
    df = pd.DataFrame({"GEOID": ["01001", "02020", "15003", "72001", "11001", "59"]})
    assert drop_excluded_states(df)["GEOID"].tolist() == ["01001", "11001"]

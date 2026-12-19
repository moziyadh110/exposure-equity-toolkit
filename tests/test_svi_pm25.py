import numpy as np
import pandas as pd

from src.transform import pm25, svi


def test_pm25_keeps_wildfire_days_and_averages_monitors():
    std = "PM25 24-hour 2012"
    base = {"State Code": "24", "County Code": "510", "Site Num": "0040", "Latitude": "39.3", "Longitude": "-76.6",
            "Pollutant Standard": std, "Date Local": "2023-06-07"}
    raw = pd.DataFrame([
        {**base, "POC": "1", "Event Type": "Included", "Arithmetic Mean": "80.0"},
        {**base, "POC": "1", "Event Type": "Excluded", "Arithmetic Mean": "10.0"},  # event-removed duplicate
        {**base, "POC": "2", "Event Type": "None", "Arithmetic Mean": "90.0"},
        {**base, "POC": "3", "Event Type": "None", "Arithmetic Mean": "5.0", "Pollutant Standard": ""},  # hourly row
        {**base, "POC": "1", "Event Type": "None", "Arithmetic Mean": "7.0", "Date Local": "2023-01-10"},  # off season
    ])
    out = pm25.tidy(raw, std, [5, 6, 7, 8, 9])
    assert len(out) == 1
    assert out.iloc[0][["GEOID", "site_id", "pm25", "n_poc"]].tolist() == ["24510", "245100040", 85.0, 2]


def test_svi_missing_code_and_adults():
    raw = pd.DataFrame({"FIPS": ["1001", "2013"], "RPL_THEMES": [0.4, 0.5], "RPL_THEME1": [-999, 0.1],
                        "RPL_THEME2": [0.1, 0.1], "RPL_THEME3": [0.1, 0.1], "RPL_THEME4": [0.1, 0.1],
                        "E_TOTPOP": [100, 50], "E_AGE17": [20, 10], "EP_AGE65": [15.0, 9.0]})
    out = svi.tidy(raw)
    assert out["GEOID"].tolist() == ["01001"]  # Alaska dropped
    assert np.isnan(out.loc[0, "svi_socioeconomic"]) and out.loc[0, "adults"] == 80

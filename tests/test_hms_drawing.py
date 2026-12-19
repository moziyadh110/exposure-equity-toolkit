import pandas as pd

from src.validate import hms_drawing


def test_hms_summary_counts_polygons_and_plume_days():
    poly = pd.DataFrame({"date": pd.to_datetime(["2023-06-01", "2023-06-01", "2023-06-02"]),
                         "density": ["Light", "Medium", "Light"], "n": [4, 1, 2], "km2": [100.0, 10.0, 300.0]})
    smoke = pd.DataFrame({"GEOID": ["01001"] * 2, "date": pd.to_datetime(["2023-06-01", "2023-06-02"]),
                          "plume_pop_share": [0.9, 0.6], "plume_pop_share_medium": [0.7, 0.0]})
    row = hms_drawing.summarize(poly, smoke, 0.5).iloc[0]
    assert row["polygons_per_day_light"] == 3 and row["km2_per_day_light"] == 200
    assert row["plume_days_any_per_county"] == 2 and row["plume_days_medium_per_county"] == 1

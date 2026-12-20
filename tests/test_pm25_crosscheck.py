import pandas as pd

from src.analysis.pm25_crosscheck import compare


def test_compare_counts_unhealthy_agreement_by_source():
    d = pd.to_datetime(["2020-09-10", "2020-09-11", "2020-09-12", "2020-09-13"])
    ours = pd.DataFrame({"GEOID": "06001", "date": d, "ours": [40.0, 10.0, 50.0, 36.0],
                         "estimated": [True, True, False, False]})
    cdc = pd.DataFrame({"GEOID": "06001", "date": d, "cdc": [38.0, 12.0, 30.0, 40.0]})
    out = compare(ours, cdc, 35.5).set_index(["year", "source"])
    total = out.loc[("all", "all")]
    assert total["county_days"] == 4 and total["unhealthy_cdc"] == 2 and total["unhealthy_ours"] == 3
    assert total["unhealthy_both"] == 2 and total["share_of_cdc_unhealthy_caught"] == 1.0
    est = out.loc[("2020", "estimated")]
    assert est["county_days"] == 2 and est["bias"] == 0.0 and est["rmse"] == 2.0

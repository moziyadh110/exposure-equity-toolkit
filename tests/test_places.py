import pandas as pd

from src.transform.places import tidy


def test_tidy_pivots_measures_and_drops_non_contiguous():
    rows = []
    for geoid, st in [("01001", "AL"), ("02020", "AK"), ("59", "US")]:
        for (m, t), v in {("CASTHMA", "CrdPrv"): 10.0, ("CASTHMA", "AgeAdjPrv"): 9.5,
                          ("COPD", "CrdPrv"): 7.0, ("COPD", "AgeAdjPrv"): 6.0, ("SLEEP", "CrdPrv"): 30.0}.items():
            rows.append({"locationid": geoid, "stateabbr": st, "measureid": m, "datavaluetypeid": t,
                         "data_value": v, "year": 2022})
    out = tidy(pd.DataFrame(rows))
    assert out.to_dict("records") == [{"GEOID": "01001", "places_year": 2022, "asthma_crude": 10.0,
                                       "asthma_adj": 9.5, "copd_crude": 7.0, "copd_adj": 6.0}]

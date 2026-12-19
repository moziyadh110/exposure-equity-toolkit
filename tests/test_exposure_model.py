import pandas as pd

from src.models import exposure_model as em


def test_site_season_means_require_coverage():
    days = pd.date_range("2023-05-01", "2023-09-30")
    full = pd.DataFrame({"site_id": "a", "date": days, "GEOID": "24510", "lat": 39.3, "lon": -76.6, "pm25": 10.0})
    sparse = full.iloc[:50].assign(site_id="b")
    out = em.site_season_means(pd.concat([full, sparse]), [5, 6, 7, 8, 9], 0.75)
    assert out["site_id"].tolist() == ["a"] and out.loc[0, "n_days"] == 153

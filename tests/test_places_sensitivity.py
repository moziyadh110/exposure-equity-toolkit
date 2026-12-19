import pandas as pd
import pytest

from src.analysis.places_sensitivity import MEASURES, compare_releases


def test_compare_releases_uses_shared_counties_only():
    main = pd.DataFrame({"GEOID": ["01001", "01003", "21001"], **{m: [10.0, 12.0, 14.0] for m in MEASURES}})
    alt = pd.DataFrame({"GEOID": ["01001", "01003"], **{m: [11.0, 13.0] for m in MEASURES}})  # no KY
    out = compare_releases(main, alt).set_index(["item", "statistic"])["value"]
    assert out[("asthma_crude", "n_counties")] == 2
    assert out[("asthma_crude", "mean_diff")] == pytest.approx(1.0)
    assert out[("copd_adj", "correlation")] == pytest.approx(1.0)

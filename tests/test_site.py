import numpy as np
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon

from src.site.export import curves, svg_path

IDENTITY = lambda xy: xy  # noqa: E731


def test_svg_path_uses_relative_steps_in_tenths():
    square = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    assert svg_path(square, IDENTITY) == "M0,0l10,0 0,10 -10,0 0,-10z"


def test_svg_path_skips_rings_that_collapse_at_map_scale():
    speck = Polygon([(5, 5), (5.01, 5), (5.01, 5.01)])
    square = Polygon([(0, 0), (1, 0), (1, 1)])
    assert svg_path(MultiPolygon([square, speck]), IDENTITY) == "M0,0l1,0 0,1 -1,-1z"


def test_curves_run_from_zero_to_one_on_a_fixed_grid():
    df = pd.DataFrame({"smoke_pm_days": [1, 2, 3], "smoke_pm_days_base": [0, 1, 1], "svi": [0.1, 0.5, 0.9],
                       "asthma_adults": [10, 10, 10]})
    c = curves(df, "svi", points=11)
    assert len(c["x"]) == 11 and c["smoke_pm_days"][0] == 0 and np.isclose(c["smoke_pm_days"][-1], 1)

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import MultiPolygon, Polygon

from src.site.export import curves, fill_html, svg_path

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


def test_summary_numbers_are_formatted_from_story():
    from src.site.summary import numbers

    story = {
        "meta": {"year": 2023, "baseline": [2018, 2022], "unhealthy_pm25": 35.5, "min_pop_share": 0.5,
                 "counties": 3109},
        "headline": {"asthma_smoke_days_2023": "65462471.8", "asthma_smoke_days_baseline": "18646844.4",
                     "asthma_smoke_days_ratio": "3.51", "adults_with_asthma_in_counties_with_any_2023": "16480217.5",
                     "concentration_index_2023": "-0.202", "concentration_index_2023_lo": "-0.309",
                     "concentration_index_2023_hi": "-0.087", "concentration_index_baseline": "0.057",
                     "plume_days_unhealthy_share": "0.0232", "unhealthy_days_with_plume_share": "0.954",
                     "triple_burden_counties": "31", "triple_burden_adults_with_asthma": "432225.9",
                     "newly_exposed_counties": "398", "newly_exposed_adults_with_asthma": "4516214.2",
                     "sanity_june_MD": "24 of 24 counties"},
        "regions": [{"region": r, "ratio": x} for r, x in [("Midwest", 25.6), ("Northeast", 18.3), ("West", 0.33)]],
        "quintiles": [{"quintile": "Q1 (least vulnerable)", "2023": 4.159},
                      {"quintile": "Q5 (most vulnerable)", "2023": 1.38}],
        "gapfill": [{"share_estimated": 0.853}, {"share_estimated": 0.826}],
        "regional_equity": {"between_share_2023": 0.696, "smoke_share_midwest_northeast_2023": 0.75,
                            "within_Northeast_2023": 0.032, "within_Northeast_hi_2023": 0.152,
                            "within_South_2023": -0.327, "within_South_lo_2023": -0.44},
    }
    cfg = {"site": {"url": "u", "repo": "r", "author": "a"}}
    n = numbers(story, cfg)
    assert (n["asthma_days"], n["ratio"], n["ci"], n["ci_base"]) == ("65.5M", "3.5", "−0.20", "+0.06")
    assert (n["gapfill"], n["triple"], n["newly_people"], n["base"]) == ("83–85", 31, "4.5M", "2018–2022")
    assert (n["between"], n["mw_ne"], n["within_hi"], n["within_lo_region"]) == ("70", "75", "+0.03", "South")


def test_fill_html_writes_formatted_values_and_fails_on_unknown_keys():
    html = ('<b data-count="days" data-format="millions">0</b> <strong data-stat="share"\n data-format="pct1">'
            '2%</strong> <strong data-stat="range">x</strong> <span data-stat="c" data-format="signed">?</span>')
    out = fill_html(html, {"days": "65462471.8", "share": 0.0232, "range": "83–85%", "c": -0.003})
    assert '>65.5M</b>' in out and '>2.3%</strong>' in out and '>83–85%</strong>' in out and '>0.00</span>' in out
    with pytest.raises(KeyError):
        fill_html('<b data-stat="missing" data-format="int">0</b>', {})

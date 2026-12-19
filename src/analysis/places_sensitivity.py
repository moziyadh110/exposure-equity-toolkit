"""Sensitivity check: PLACES 2024 release (2022 BRFSS, used in the main analysis) vs 2025 release (2023 BRFSS).

The 2025 release has no asthma/COPD estimates for Kentucky and Pennsylvania, so comparisons use the counties
present in both releases. Writes reports/places_sensitivity.csv in long format: section, item, statistic, value.
"""

import logging

import pandas as pd

from src.common import load_config, path
from src.transform import places

log = logging.getLogger(__name__)
MEASURES = ["asthma_crude", "asthma_adj", "copd_crude", "copd_adj"]


def compare_releases(main: pd.DataFrame, alt: pd.DataFrame) -> pd.DataFrame:
    """Agreement between two PLACES releases for counties in both: n, correlation, mean (abs) difference alt - main."""
    both = main.merge(alt, on="GEOID", suffixes=("_main", "_alt"))
    rows = []
    for m in MEASURES:
        a, b = both[f"{m}_main"], both[f"{m}_alt"]
        stats = {"n_counties": len(both), "correlation": a.corr(b),
                 "mean_diff": (b - a).mean(), "mean_abs_diff": (b - a).abs().mean()}
        rows += [{"section": "release_agreement", "item": m, "statistic": k, "value": v} for k, v in stats.items()]
    return pd.DataFrame(rows)


def main(cfg: dict) -> pd.DataFrame:
    out = compare_releases(places.load(cfg, "places"), places.load(cfg, "places_2025"))
    # ponytail: headline rerun (asthma smoke-days, concentration index with 2025 PLACES minus KY/PA) is added
    # here once the burden and equity modules exist (analysis stage).
    dest = path(cfg, "reports", "places_sensitivity.csv")
    out.to_csv(dest, index=False)
    log.info("Wrote %s (%d rows)", dest, len(out))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(main(load_config()).pivot(index="item", columns="statistic", values="value").round(3))

"""Sensitivity check: PLACES 2024 release (2022 BRFSS, used in the main analysis) vs 2025 release (2023 BRFSS).

The 2025 release has no asthma/COPD estimates for Kentucky and Pennsylvania, so comparisons use the counties
present in both releases. Two sections: agreement between releases, and the headline numbers recomputed with each.
Writes reports/places_sensitivity.csv in long format: section, item, statistic, value.
"""

import logging

import pandas as pd

from src.common import load_config, path
from src.core import equity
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


def headline(analysis: pd.DataFrame, prevalence: pd.DataFrame, exposure: str, rank_by: str) -> dict:
    """US asthma smoke-days (2023, baseline, ratio) and concentration indices, using the given asthma prevalence.

    Counties missing from `prevalence` or without an estimate (KY, PA and Loving County TX in the 2025 release)
    are dropped.
    """
    prevalence = prevalence.dropna(subset=["asthma_crude"])
    df = analysis.drop(columns="asthma_crude").merge(prevalence[["GEOID", "asthma_crude"]], on="GEOID")
    people = df["adults"] * df["asthma_crude"] / 100
    now, base = (people * df[exposure]).sum(), (people * df[f"{exposure}_base"]).sum()
    return {"counties": len(df), "adults_with_asthma": people.sum(), "asthma_smoke_days_2023": now,
            "asthma_smoke_days_baseline": base, "ratio": now / base,
            "concentration_index_2023": equity.concentration_index(df[exposure], df[rank_by], people),
            "concentration_index_baseline": equity.concentration_index(df[f"{exposure}_base"], df[rank_by], people)}


def main(cfg: dict) -> pd.DataFrame:
    main_rel, alt_rel = places.load(cfg, "places"), places.load(cfg, "places_2025")
    out = compare_releases(main_rel, alt_rel)
    analysis = pd.read_parquet(path(cfg, "processed", "analysis.parquet"))
    exposure, rank_by = cfg["exposures"]["primary"], cfg["analysis"]["rank_by"]
    variants = {"2024 release, all counties (main)": main_rel,
                "2024 release, without KY/PA": main_rel[main_rel["GEOID"].isin(alt_rel["GEOID"])],
                "2025 release, without KY/PA": alt_rel}
    rows = [{"section": "headline", "item": name, "statistic": k, "value": v}
            for name, prev in variants.items() for k, v in headline(analysis, prev, exposure, rank_by).items()]
    out = pd.concat([out, pd.DataFrame(rows)], ignore_index=True)
    dest = path(cfg, "reports", "places_sensitivity.csv")
    out.to_csv(dest, index=False)
    log.info("Wrote %s (%d rows)", dest, len(out))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for section, g in main(load_config()).groupby("section"):
        print(g.pivot(index="item", columns="statistic", values="value").round(3))

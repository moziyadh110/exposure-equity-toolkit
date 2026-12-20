"""M4 feature store: county-day exposures -> county-year panel -> one-row-per-county analysis table.

Outputs:
  data/processed/county_year.parquet   one row per county x year (2018-2023), every exposure definition
  data/processed/analysis.parquet      one row per county: 2023 value and baseline (2018-2022) mean per exposure,
                                       people at risk, SVI, PLACES, region
  docs/data_dictionary.md              column descriptions for the analysis table
"""

import logging

import geopandas as gpd
import pandas as pd

from src.common import ROOT, baseline_years, load_config, path

log = logging.getLogger(__name__)

REGIONS = {  # Census regions by state FIPS (contiguous US)
    "Northeast": "09 23 25 33 44 50 34 36 42",
    "Midwest": "17 18 26 39 55 19 20 27 29 31 38 46",
    "South": "10 11 12 13 24 37 45 51 54 01 21 28 47 05 22 40 48",
    "West": "04 08 16 30 32 35 49 56 06 41 53",
}
STATE_REGION = {st: region for region, states in REGIONS.items() for st in states.split()}

EXPOSURES = {  # column: description (counts are days in the May-September season)
    "smoke_pm_days": "Unhealthy smoke days: plume over >= 50% of residents AND daily PM2.5 >= 35.5 ug/m3 (primary)",
    "smoke_pm_days_possible": "Plume over >= 50% of residents AND the 90% upper bound of daily PM2.5 >= 35.5",
    "pm_days": "Days with daily PM2.5 >= 35.5, any cause",
    "smoke_days_any": ("Plume (any density) over >= 50% of residents. Not comparable across years: "
                       "HMS drawing changed in 2021"),
    "smoke_days_medium_plus": "Medium or heavy plume over >= 50% of residents",
    "smoke_days_medium_plus_area": "Medium or heavy plume over >= 25% of county area",
    "smoke_days_centroid": "Medium or heavy plume over the county's geometric centroid",
    "pm25_season_mean": "Season-mean daily PM2.5 (ug/m3), daily model (observed or gap-filled)",
    "pm25_season_idw": "Season-mean PM2.5 (ug/m3), simple IDW of monitor season means (check model)",
}


def county_year(smoke: pd.DataFrame, pm: pd.DataFrame, season: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Count exposure days per county-year from county-day plume coverage and PM2.5."""
    s, thr = cfg["smoke"], cfg["pm25"]["unhealthy"]
    d = smoke.merge(pm[["GEOID", "date", "pm25", "pm25_hi"]], on=["GEOID", "date"], validate="one_to_one")
    plume = d["plume_pop_share"] >= s["min_pop_share"]
    flags = pd.DataFrame({
        "GEOID": d["GEOID"], "year": d["date"].dt.year,
        "smoke_pm_days": plume & (d["pm25"] >= thr),
        "smoke_pm_days_possible": plume & (d["pm25_hi"] >= thr),
        "pm_days": d["pm25"] >= thr,
        "smoke_days_any": plume,
        "smoke_days_medium_plus": d["plume_pop_share_medium"] >= s["min_pop_share"],
        "smoke_days_medium_plus_area": d["plume_area_share_medium"] >= s["min_area_share"],
        "smoke_days_centroid": d["plume_centroid_medium"],
        "pm25_season_mean": d["pm25"],
    })
    panel = flags.groupby(["GEOID", "year"]).agg(
        {c: ("mean" if c == "pm25_season_mean" else "sum") for c in flags.columns if c not in ("GEOID", "year")})
    return panel.reset_index().merge(season[["GEOID", "year", "pm25_season_idw"]], on=["GEOID", "year"], how="left")


def check_panel(panel: pd.DataFrame, n_days: int) -> None:
    """Hand-off checks (M3): unique keys and the logical nesting of exposure definitions."""
    problems = {
        "duplicate county-years": panel.duplicated(["GEOID", "year"]).any(),
        "day counts outside [0, season length]": not panel[list(EXPOSURES)[:7]].stack().between(0, n_days).all(),
        "unhealthy smoke days > PM2.5 days": (panel["smoke_pm_days"] > panel["pm_days"]).any(),
        "unhealthy smoke days > plume days": (panel["smoke_pm_days"] > panel["smoke_days_any"]).any(),
        "possible days < unhealthy smoke days": (panel["smoke_pm_days_possible"] < panel["smoke_pm_days"]).any(),
        "missing values": panel.isna().any().any(),
    }
    bad = [k for k, v in problems.items() if v]
    if bad:
        raise ValueError(f"County-year panel failed checks: {bad}")


def analysis_table(panel: pd.DataFrame, cty: pd.DataFrame, places: pd.DataFrame, svi: pd.DataFrame,
                   cfg: dict) -> pd.DataFrame:
    """One row per county: 2023 and baseline-mean exposures, people at risk, vulnerability, region."""
    year, base = cfg["spine"]["year"], baseline_years(cfg)
    cols = list(EXPOSURES)
    now = panel[panel["year"] == year].set_index("GEOID")[cols]
    baseline = panel[panel["year"].isin(base)].groupby("GEOID")[cols].mean().add_suffix("_base")
    df = (cty[["GEOID", "name", "state", "pop_2020", "pop_lat", "pop_lon"]]
          .merge(svi, on="GEOID").merge(places, on="GEOID")
          .merge(now.join(baseline).reset_index(), on="GEOID"))
    df.insert(3, "region", df["GEOID"].str[:2].map(STATE_REGION))
    for name, spec in cfg["populations"].items():
        df[name] = df[spec["count"]] * df[spec["prevalence"]] / 100
    return df


def data_dictionary(df: pd.DataFrame, cfg: dict) -> str:
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    described = {
        "GEOID": "County FIPS code (5 digits); Connecticut uses planning regions 09110-09190",
        "name": "County full name, e.g. Baltimore city", "state": "State abbreviation", "region": "Census region",
        "pop_2020": "2020 Census population (sum of tracts)",
        "pop_lat": "Latitude of the population-weighted centroid",
        "pop_lon": "Longitude of the population-weighted centroid",
        "svi_overall": "CDC/ATSDR SVI 2022 overall percentile rank (0-1, higher = more vulnerable)",
        "svi_socioeconomic": "SVI theme 1 percentile rank", "svi_household": "SVI theme 2 percentile rank",
        "svi_minority": "SVI theme 3 percentile rank", "svi_housing_transport": "SVI theme 4 percentile rank",
        "total_pop": "Total population (ACS 2018-2022, from SVI)",
        "adults": "Adults 18+ (total minus under 18, from SVI)",
        "pct_65plus": "Percent aged 65+ (from SVI)",
        "places_year": "BRFSS year behind the PLACES estimates (2022; PLACES 2024 release)",
        "asthma_crude": "Current asthma, adults, crude prevalence % (used for counts)",
        "asthma_adj": "Current asthma, adults, age-adjusted prevalence % (used for comparisons)",
        "copd_crude": "COPD, adults, crude prevalence %", "copd_adj": "COPD, adults, age-adjusted prevalence %",
        **{c: f"{d} ({year})" for c, d in EXPOSURES.items()},
        **{f"{c}_base": f"{d} (mean per year, {b0}-{b1})" for c, d in EXPOSURES.items()},
        **{n: f"People at risk: {s['count']} x {s['prevalence']} / 100" for n, s in cfg["populations"].items()},
    }
    lines = [f"# Data dictionary: analysis table ({len(df):,} counties)", "",
             "Generated by `run.py features`. One row per contiguous-US county. "
             "Descriptive, not causal; area-level values describe counties, not individuals.", "",
             "| Column | Type | Description |", "|---|---|---|"]
    lines += [f"| `{c}` | {df[c].dtype} | {described.get(c, '')} |" for c in df.columns]
    return "\n".join(lines) + "\n"


def main(cfg: dict) -> pd.DataFrame:
    i = lambda name: path(cfg, "interim", f"{name}.parquet")  # noqa: E731
    smoke, pm = pd.read_parquet(i("smoke_county_day")), pd.read_parquet(i("pm25_county_day"))
    panel = county_year(smoke, pm, pd.read_parquet(i("pm25_county_season")), cfg)
    check_panel(panel, n_days=smoke["date"].dt.year.value_counts().max())
    panel.to_parquet(path(cfg, "processed", "county_year.parquet"))

    cty = gpd.read_parquet(i("counties"))
    df = analysis_table(panel, cty, pd.read_parquet(i("places")), pd.read_parquet(i("svi")), cfg)
    df.to_parquet(path(cfg, "processed", "analysis.parquet"))
    (ROOT / "docs" / "data_dictionary.md").write_text(
        data_dictionary(df, cfg), encoding="utf-8")
    log.info("County-year panel: %d rows; analysis table: %d counties x %d columns", len(panel), len(df), df.shape[1])
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

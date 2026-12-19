"""M3 validation: schema, range, uniqueness and coverage checks on the interim tables.

Writes reports/coverage_report.csv (table, check, passed, detail) and stops the pipeline if any check fails.
"""

import logging

import geopandas as gpd
import pandas as pd

from src.common import load_config, path
from src.ingest.download import season_dates, study_years

log = logging.getLogger(__name__)
CT_PLANNING_REGIONS = {f"091{i}0" for i in range(1, 10)}  # 09110-09190
SHARES = ["plume_pop_share", "plume_pop_share_medium", "plume_pop_share_heavy", "plume_area_share_medium"]


class Report:
    def __init__(self):
        self.rows = []

    def add(self, table: str, check: str, passed, detail="") -> None:
        self.rows.append({"table": table, "check": check, "passed": bool(passed), "detail": str(detail)})

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=["table", "check", "passed", "detail"])


def county_table(r: Report, name: str, df: pd.DataFrame, spine: set) -> None:
    """Checks shared by every one-row-per-county table."""
    ids = set(df["GEOID"])
    r.add(name, "GEOID is 5 digits", df["GEOID"].str.fullmatch(r"\d{5}").all())
    r.add(name, "GEOID unique", df["GEOID"].is_unique)
    missing = sorted(spine - ids)
    r.add(name, "covers every spine county", not missing, f"{len(ids & spine)}/{len(spine)}; missing {missing[:10]}")
    extra = sorted(ids - spine)
    r.add(name, "no counties outside the spine", not extra, extra[:10])
    ct = {g for g in ids if g.startswith("09")}
    r.add(name, "Connecticut uses planning regions", ct == CT_PLANNING_REGIONS, sorted(ct))


def in_range(s: pd.Series, lo: float, hi: float) -> tuple[bool, str]:
    bad = s.notna() & ~s.between(lo, hi)
    return not bad.any(), f"{bad.sum()} outside [{lo}, {hi}]; observed [{s.min():.3g}, {s.max():.3g}]"


def validate(t: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """Run every check on the interim tables `t` (counties, tracts, places, svi, pm25, smoke)."""
    r = Report()
    cty = t["counties"]
    spine = set(cty["GEOID"])

    county_table(r, "counties", cty, spine)
    r.add("counties", "2020 population > 0", (cty["pop_2020"] > 0).all(), f"{(cty['pop_2020'] <= 0).sum()} not")
    r.add("counties", "pop centroid inside CONUS box",
          cty["pop_lat"].between(24, 50).all() and cty["pop_lon"].between(-125, -66).all())

    tr = t["tracts"]
    r.add("tracts", "GEOID in spine", tr["GEOID"].isin(spine).all())
    r.add("tracts", "population >= 0", (tr["pop"] >= 0).all())

    pl = t["places"]
    county_table(r, "places", pl, spine)
    for col in ["asthma_crude", "asthma_adj", "copd_crude", "copd_adj"]:
        r.add("places", f"{col} in [0, 100]", *in_range(pl[col], 0, 100))
    expected = cfg["sources"]["places"]["brfss_year"]
    years_seen = sorted(int(y) for y in pl["places_year"].unique())
    r.add("places", f"data year is {expected}", (pl["places_year"] == expected).all(), years_seen)

    sv = t["svi"]
    county_table(r, "svi", sv, spine)
    for col in ["svi_overall", "svi_socioeconomic", "svi_household", "svi_minority", "svi_housing_transport"]:
        r.add("svi", f"{col} in [0, 1]", *in_range(sv[col], 0, 1))
    n_missing = sv["svi_overall"].isna().sum()
    r.add("svi", "svi_overall not missing", n_missing == 0, f"{n_missing} missing")
    r.add("svi", "adults > 0", (sv["adults"] > 0).all())
    r.add("svi", "pct_65plus in [0, 100]", *in_range(sv["pct_65plus"], 0, 100))

    pm = t["pm25"]
    r.add("pm25", "(site_id, date) unique", not pm.duplicated(["site_id", "date"]).any())
    r.add("pm25", "GEOID in spine", pm["GEOID"].isin(spine).all())
    r.add("pm25", "pm25 in valid range", *in_range(pm["pm25"], *cfg["pm25"]["valid_range"]))
    r.add("pm25", "season months only", pm["date"].dt.month.isin(cfg["season_months"]).all())
    years = study_years(cfg)
    r.add("pm25", "study years only", pm["date"].dt.year.isin(years).all(), sorted(set(pm["date"].dt.year.tolist())))
    per_day = pm.groupby("date")["site_id"].nunique()
    low = (per_day < cfg["pm25"]["min_monitors_per_day"]).sum()
    r.add("pm25", "monitors per day >= minimum", low == 0, f"{low} days below; min {per_day.min()}")
    for y, g in pm.groupby(pm["date"].dt.year):
        r.add("pm25", f"coverage {y}", True, f"{g['site_id'].nunique()} sites in {g['GEOID'].nunique()} counties")

    sm = t["smoke"]
    r.add("smoke", "(GEOID, date) unique", not sm.duplicated(["GEOID", "date"]).any())
    r.add("smoke", "GEOID in spine", sm["GEOID"].isin(spine).all())
    want = {pd.Timestamp(d) for y in years for d in season_dates(y, cfg["season_months"])}
    have = set(sm["date"])
    gaps = sorted(want - have)
    r.add("smoke", "every season day present", not gaps, f"{len(have)}/{len(want)} days; missing {gaps[:5]}")
    r.add("smoke", "complete county x day grid", len(sm) == len(spine) * len(have), f"{len(sm)} rows")
    for col in SHARES:
        r.add("smoke", f"{col} in [0, 1]", *in_range(sm[col], 0, 1))
    eps = 1e-9
    nested = (sm["plume_pop_share_heavy"] <= sm["plume_pop_share_medium"] + eps) & (
        sm["plume_pop_share_medium"] <= sm["plume_pop_share"] + eps)
    r.add("smoke", "heavy <= medium+ <= any", nested.all(), f"{(~nested).sum()} rows violate")
    return r.frame()


def load_tables(cfg: dict) -> dict[str, pd.DataFrame]:
    f = lambda name: path(cfg, "interim", f"{name}.parquet")  # noqa: E731
    return {"counties": gpd.read_parquet(f("counties")), "tracts": pd.read_parquet(f("tracts")),
            "places": pd.read_parquet(f("places")), "svi": pd.read_parquet(f("svi")),
            "pm25": pd.read_parquet(f("pm25_site_day")), "smoke": pd.read_parquet(f("smoke_county_day"))}


def main(cfg: dict) -> pd.DataFrame:
    report = validate(load_tables(cfg), cfg)
    dest = path(cfg, "reports", "coverage_report.csv")
    report.to_csv(dest, index=False)
    failed = report[~report["passed"]]
    log.info("Validation: %d checks, %d failed -> %s", len(report), len(failed), dest)
    if len(failed):
        raise RuntimeError("Validation failed:\n" + failed.to_string(index=False))
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

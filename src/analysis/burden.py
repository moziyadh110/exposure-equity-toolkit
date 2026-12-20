"""M6 burden, M7 equity, M10 screening flags (PLAN.md section 8.3). Descriptive, not causal.

- Burden: people at risk x unhealthy smoke days (e.g. "asthma smoke-days"), by region and US, 2023 vs baseline.
- Equity: unhealthy smoke days per adult with asthma by SVI quintile, and concentration indices ranked by SVI,
  with state-cluster bootstrap 95% CIs; sensitivity across exposure definitions and populations.
- Regional equity: the concentration index within each Census region, and the national index split into
  between-region and within-region parts.
- Triple-burden counties: top 10% unhealthy smoke days, top 25% asthma (age-adjusted), SVI >= 0.75.
- Newly exposed counties: bottom half of baseline unhealthy smoke days and top quarter in 2023.

Outputs: data/processed/analysis_flags.parquet; reports/burden_by_region.csv, equity_svi_quintiles.csv,
equity_concentration.csv, equity_by_region.csv, triple_burden.csv, newly_exposed.csv, flags_by_region.csv, headline.csv.
"""

import logging

import numpy as np
import pandas as pd

from src.common import load_config, path
from src.core import equity

log = logging.getLogger(__name__)
QUINTILES = ["Q1 (least vulnerable)", "Q2", "Q3", "Q4", "Q5 (most vulnerable)"]


def burden_by_region(df: pd.DataFrame, exposure: str, populations: list[str]) -> pd.DataFrame:
    """Person-days of exposure (population x days), 2023 vs baseline mean, by region and for the US."""
    rows = []
    for region, g in [*df.groupby("region"), ("US", df)]:
        for pop in populations:
            now, base = (g[pop] * g[exposure]).sum(), (g[pop] * g[f"{exposure}_base"]).sum()
            rows.append({"region": region, "population": pop, "people": g[pop].sum(),
                         "person_days_2023": now, "person_days_baseline": base, "ratio": now / base if base else np.nan,
                         "people_in_counties_with_any_2023": g.loc[g[exposure] > 0, pop].sum()})
    return pd.DataFrame(rows)


def svi_quintile(svi: pd.Series) -> pd.Series:
    return pd.cut(svi, [-0.001, 0.2, 0.4, 0.6, 0.8, 1.0], labels=QUINTILES)


def quintile_table(df: pd.DataFrame, exposure: str, pop: str, rank_by: str, boot: dict) -> pd.DataFrame:
    """Weighted mean exposure per person at risk by SVI quintile, 2023 and baseline, with bootstrap CIs."""
    df = df.assign(quintile=svi_quintile(df[rank_by]))

    def stat(d):
        return pd.concat([equity.group_means(d[exposure], d["quintile"], d[pop]).rename("2023"),
                          equity.group_means(d[f"{exposure}_base"], d["quintile"], d[pop]).rename("baseline")], axis=1)

    point = stat(df)
    draws = pd.concat(equity.cluster_bootstrap(df, "state", stat, boot["n"], boot["seed"]))
    by_quintile = draws.groupby(level=0, observed=True)
    lo, hi = by_quintile.quantile(0.025), by_quintile.quantile(0.975)
    out = point.join(lo.add_suffix("_lo")).join(hi.add_suffix("_hi"))
    counts = df.groupby("quintile", observed=True).agg(counties=("GEOID", "size"), people=(pop, "sum"))
    return counts.join(out).reset_index()


def concentration_table(df: pd.DataFrame, exposures: list[str], populations: list[str], rank_by: str,
                        boot: dict) -> pd.DataFrame:
    """Concentration index (ranked by SVI, weighted by people at risk) for 2023, baseline and the difference."""
    def stat(d):
        out = {}
        for e in exposures:
            for p in populations:
                c_now = equity.concentration_index(d[e], d[rank_by], d[p])
                c_base = equity.concentration_index(d[f"{e}_base"], d[rank_by], d[p])
                out[(e, p)] = (c_now, c_base, c_now - c_base)
        return out

    point = stat(df)
    draws = equity.cluster_bootstrap(df, "state", stat, boot["n"], boot["seed"])
    rows = []
    for (e, p), (now, base, diff) in point.items():
        d = np.array([x[(e, p)] for x in draws])
        lo, hi = np.nanpercentile(d, 2.5, axis=0), np.nanpercentile(d, 97.5, axis=0)
        rows.append({"exposure": e, "population": p, "ci_2023": now, "ci_2023_lo": lo[0], "ci_2023_hi": hi[0],
                     "ci_baseline": base, "ci_baseline_lo": lo[1], "ci_baseline_hi": hi[1],
                     "ci_change": diff, "ci_change_lo": lo[2], "ci_change_hi": hi[2]})
    return pd.DataFrame(rows)


def with_ci(point: dict, draws: list) -> dict:
    """Point values with 2.5/97.5 percentiles of the bootstrap draws, for every key."""
    out = {}
    for k, v in point.items():
        d = np.array([x.get(k, np.nan) for x in draws], float)
        out[k] = (v, np.nanpercentile(d, 2.5), np.nanpercentile(d, 97.5))
    return out


def regional_equity(df: pd.DataFrame, exposure: str, pop: str, rank_by: str, boot: dict) -> pd.DataFrame:
    """Concentration index inside each region (regional SVI ranks), and the national between/within split.

    CIs resample whole states: within a region only that region's states, for the split all states.
    """
    rows = []
    for col, period in [(exposure, "2023"), (f"{exposure}_base", "baseline")]:
        for region, g in df.groupby("region"):
            stat = lambda d: {"index": equity.concentration_index(d[col], d[rank_by], d[pop])}  # noqa: E731
            est = with_ci(stat(g), equity.cluster_bootstrap(g, "state", stat, boot["n"], boot["seed"]))
            rows.append({"period": period, "scope": region, "measure": "within-region index", **_cols(est["index"])})
        stat = lambda d: equity.decompose_by_group(d[col], d[rank_by], d[pop], d["region"])  # noqa: E731
        est = with_ci(stat(df), equity.cluster_bootstrap(df, "state", stat, boot["n"], boot["seed"]))
        for k, v in est.items():
            rows.append({"period": period, "scope": "US", "measure": k.replace("_", " "), **_cols(v)})
    out = pd.DataFrame(rows)
    return out.pivot_table(index=["scope", "measure"], columns="period", values=["value", "lo", "hi"], sort=False)


def _cols(v: tuple) -> dict:
    return {"value": v[0], "lo": v[1], "hi": v[2]}


def flags(df: pd.DataFrame, exposure: str, cfg: dict) -> pd.DataFrame:
    """Triple-burden and newly-exposed flags (thresholds from config)."""
    t, n = cfg["analysis"]["triple_burden"], cfg["analysis"]["newly_exposed"]
    triple = ((df[exposure] >= df[exposure].quantile(1 - t["smoke_top_share"]))
              & (df["asthma_adj"] >= df["asthma_adj"].quantile(1 - t["asthma_top_share"]))
              & (df[cfg["analysis"]["rank_by"]] >= t["svi_min"]))
    newly = ((df[f"{exposure}_base"] <= df[f"{exposure}_base"].quantile(n["baseline_max_quantile"]))
             & (df[exposure] >= df[exposure].quantile(n["now_min_quantile"])))
    return df.assign(triple_burden=triple, newly_exposed=newly)


def flags_by_region(df: pd.DataFrame, pop: str) -> pd.DataFrame:
    rows = []
    for region, g in [*df.groupby("region"), ("US", df)]:
        for flag in ["triple_burden", "newly_exposed"]:
            rows.append({"region": region, "flag": flag, "counties": int(g[flag].sum()),
                         pop: g.loc[g[flag], pop].sum()})
    return pd.DataFrame(rows)


def sanity_check(cfg: dict) -> dict:
    """Counties in each sanity state with >= 1 unhealthy smoke day in June of the study year. Raises if none."""
    year, share, thr = cfg["spine"]["year"], cfg["smoke"]["min_pop_share"], cfg["pm25"]["unhealthy"]
    smoke = pd.read_parquet(path(cfg, "interim", "smoke_county_day.parquet"),
                            columns=["GEOID", "date", "plume_pop_share"])
    pm = pd.read_parquet(path(cfg, "interim", "pm25_county_day.parquet"), columns=["GEOID", "date", "pm25"])
    june = smoke[(smoke["date"].dt.year == year) & (smoke["date"].dt.month == 6)].merge(pm, on=["GEOID", "date"])
    states = pd.read_parquet(path(cfg, "processed", "analysis.parquet"), columns=["GEOID", "state"])
    june = june.merge(states, on="GEOID")
    hit = june[(june["plume_pop_share"] >= share) & (june["pm25"] >= thr)]
    out = {}
    for st in cfg["analysis"]["sanity_states"]:
        n, total = hit.loc[hit["state"] == st, "GEOID"].nunique(), states["state"].eq(st).sum()
        if n == 0:
            raise AssertionError(f"Sanity check failed: no {st} county has an unhealthy smoke day in June {year}")
        out[st] = f"{n} of {total} counties"
    return out


def main(cfg: dict) -> pd.DataFrame:
    a = cfg["analysis"]
    exposure, rank_by, boot = cfg["exposures"]["primary"], a["rank_by"], a["bootstrap"]
    pops = [*cfg["populations"], "adults"]
    df = pd.read_parquet(path(cfg, "processed", "analysis.parquet"))
    rep = lambda name: path(cfg, "reports", f"{name}.csv")  # noqa: E731

    burden = burden_by_region(df, exposure, pops)
    burden.to_csv(rep("burden_by_region"), index=False)
    quint = quintile_table(df, exposure, "asthma_adults", rank_by, boot)
    quint.to_csv(rep("equity_svi_quintiles"), index=False)
    conc = concentration_table(df, [exposure, *cfg["exposures"]["sensitivity"]], pops, rank_by, boot)
    conc.to_csv(rep("equity_concentration"), index=False)
    regional = regional_equity(df, exposure, "asthma_adults", rank_by, boot)
    regional.columns = [f"{stat}_{period}" for stat, period in regional.columns]
    regional = regional.reset_index()[["scope", "measure", "value_2023", "lo_2023", "hi_2023",
                                       "value_baseline", "lo_baseline", "hi_baseline"]]
    regional.to_csv(rep("equity_by_region"), index=False)

    df = flags(df, exposure, cfg)
    df.to_parquet(path(cfg, "processed", "analysis_flags.parquet"))
    keep = ["GEOID", "name", "state", "region", exposure, f"{exposure}_base", "asthma_adj", "asthma_adults", rank_by]
    df.loc[df["triple_burden"], keep].sort_values(exposure, ascending=False).to_csv(rep("triple_burden"), index=False)
    df.loc[df["newly_exposed"], keep].sort_values(exposure, ascending=False).to_csv(rep("newly_exposed"), index=False)
    by_region = flags_by_region(df, "asthma_adults")
    by_region.to_csv(rep("flags_by_region"), index=False)

    us = burden[(burden["region"] == "US") & (burden["population"] == "asthma_adults")].iloc[0]
    primary = conc[(conc["exposure"] == exposure) & (conc["population"] == "asthma_adults")].iloc[0]
    us_flags = by_region[by_region["region"] == "US"].set_index("flag")
    headline = {
        "asthma_smoke_days_2023": us["person_days_2023"], "asthma_smoke_days_baseline": us["person_days_baseline"],
        "asthma_smoke_days_ratio": us["ratio"],
        "adults_with_asthma_in_counties_with_any_2023": us["people_in_counties_with_any_2023"],
        "concentration_index_2023": primary["ci_2023"], "concentration_index_2023_lo": primary["ci_2023_lo"],
        "concentration_index_2023_hi": primary["ci_2023_hi"], "concentration_index_baseline": primary["ci_baseline"],
        "concentration_index_baseline_lo": primary["ci_baseline_lo"],
        "concentration_index_baseline_hi": primary["ci_baseline_hi"],
        "triple_burden_counties": us_flags.loc["triple_burden", "counties"],
        "triple_burden_adults_with_asthma": us_flags.loc["triple_burden", "asthma_adults"],
        "newly_exposed_counties": us_flags.loc["newly_exposed", "counties"],
        "newly_exposed_adults_with_asthma": us_flags.loc["newly_exposed", "asthma_adults"],
        **{f"sanity_june_{k}": v for k, v in sanity_check(cfg).items()},
    }
    out = pd.DataFrame({"metric": list(headline), "value": list(headline.values())})
    log.info("Burden by region:\n%s", burden.round(2).to_string(index=False))
    log.info("SVI quintiles:\n%s", quint.round(2).to_string(index=False))
    log.info("Concentration indices:\n%s", conc.round(3).to_string(index=False))
    log.info("Equity by region (%d rows):\n%s", len(regional), regional.round(3).to_string(index=False))
    log.info("Flags by region:\n%s", by_region.round(0).to_string(index=False))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

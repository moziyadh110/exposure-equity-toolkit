"""M14 figures (static PNGs in reports/figures/, committed). Colors come from a validated palette:
the site's "ember and slate" palette: ember ramp for smoke days, slate/ember with a neutral midpoint for change,
ember for 2023 and slate for the baseline. Same hexes as site/css/site.css (light theme).
"""

import logging

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from src.common import load_config, path  # noqa: E402
from src.core import equity  # noqa: E402

log = logging.getLogger(__name__)
INK, INK2, NONE = "#1f1a17", "#6b625b", "#dcd6cf"
SERIES = ["#d24100", "#0e6a9b", "#049d7b"]                       # 2023 ember, baseline slate, teal
SEQUENTIAL = ["#efa464", "#e47b3f", "#d44f13", "#af2e13", "#7c1e18"]  # amber to deep ember
DIVERGING = ["#0e6a9b", "#95bdda", NONE, "#eaae93", "#d75928", "#9a2a1e"]
SOURCE = "Sources: NOAA HMS, EPA AirData, CDC PLACES 2024, CDC/ATSDR SVI 2022. Descriptive, not causal."

plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.edgecolor": "#c8beb2", "axes.spines.top": False,
                     "axes.spines.right": False, "legend.frameon": False, "figure.dpi": 120})


def save(fig, cfg: dict, name: str) -> None:
    bottom = fig.get_tightbbox(fig.canvas.get_renderer()).y0 / fig.get_figheight()  # below the lowest label
    fig.text(0.01, bottom - 0.01, SOURCE, fontsize=7.5, color=INK2, va="top")
    fig.savefig(path(cfg, "figures", f"{name}.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def class_map(cfg, shapes, states, values: pd.Series, bins, labels, colors, title, legend_title, name) -> None:
    """Choropleth with discrete classes and a legend (no continuous color bar)."""
    cls = pd.cut(values, bins, labels=labels, right=False)
    fig, ax = plt.subplots(figsize=(10, 6.2))
    for label, color in zip(labels, colors):
        sel = shapes[cls.reindex(shapes["GEOID"]).to_numpy() == label]
        if len(sel):
            sel.plot(ax=ax, color=color, linewidth=0)
    states.boundary.plot(ax=ax, color="white", linewidth=0.6)
    counts = cls.value_counts()
    ax.legend([Patch(color=c) for c in colors], [f"{lab}  ({counts.get(lab, 0):,})" for lab in labels],
              title=legend_title, loc="lower left", fontsize=8.5, title_fontsize=9)
    ax.set_axis_off()
    ax.set_title(title, loc="left", fontsize=12)
    save(fig, cfg, name)


def maps(cfg: dict, df: pd.DataFrame, shapes: gpd.GeoDataFrame, states: gpd.GeoDataFrame) -> None:
    v = df.set_index("GEOID")
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    class_map(cfg, shapes, states, v["smoke_pm_days"], [0, 1, 3, 6, 11, 21, np.inf],
              ["0", "1–2", "3–5", "6–10", "11–20", "21+"], [NONE, *SEQUENTIAL],
              f"Unhealthy smoke days by county, May–September {year}",
              "Days (counties)", "map_unhealthy_smoke_days_2023")
    class_map(cfg, shapes, states, v["smoke_pm_days"] - v["smoke_pm_days_base"], [-np.inf, -3, -1, 1, 3, 10, np.inf],
              ["3+ fewer", "1–3 fewer", "within 1", "1–3 more", "3–10 more", "10+ more"], DIVERGING,
              f"Change in unhealthy smoke days: {year} vs {b0}–{b1} average",
              "Days vs baseline (counties)", "map_change_vs_baseline")
    flag = np.select([v["triple_burden"] & v["newly_exposed"], v["triple_burden"], v["newly_exposed"]], [3, 1, 2], 0)
    class_map(cfg, shapes, states, pd.Series(flag, index=v.index), [0, 1, 2, 3, 4],
              ["Neither", "Triple burden", "Newly exposed", "Both"], [NONE, *SERIES],
              f"Triple-burden and newly exposed counties, {year}", "Flag (counties)", "map_triple_burden_newly_exposed")


def labeled_bars(ax, groups, series: dict, fmt="{:.2f}", err: dict | None = None) -> None:
    """Grouped bars (one color per series) with values printed above each bar."""
    x, width = np.arange(len(groups)), 0.8 / len(series)
    for i, (name, vals) in enumerate(series.items()):
        pos = x - 0.4 + width * (i + 0.5)
        yerr = None
        if err:
            lo, hi = err[name]
            yerr = [np.asarray(vals) - lo, hi - np.asarray(vals)]
        ax.bar(pos, vals, width * 0.92, color=SERIES[i], label=name, yerr=yerr,
               error_kw={"ecolor": INK2, "elinewidth": 1, "capsize": 2})
        tops = err[name][1] if err else vals  # print above the error bar, not on it
        for p, val, top in zip(pos, vals, tops):
            ax.annotate(fmt.format(val), (p, top), ha="center", va="bottom", fontsize=7.5, color=INK,
                        xytext=(0, 3), textcoords="offset points")
    ax.set_xticks(x, groups)
    ax.grid(axis="y", color="#ebe4da")
    ax.set_axisbelow(True)


def plume_validation(cfg: dict) -> None:
    lv = pd.read_csv(path(cfg, "reports", "plume_validation_levels.csv"))
    year = cfg["spine"]["year"]
    lv["period"] = np.where(lv["year"] == year, str(year), "Baseline")
    w = lv.assign(hits=lv["share_unhealthy"] * lv["county_days"]).groupby(["period", "level"], sort=False)
    share = (w["hits"].sum() / w["county_days"].sum() * 100).unstack("period")
    levels = ["none", "light", "medium", "heavy"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    b0, b1 = cfg["spine"]["baseline"]
    labeled_bars(ax, [s.capitalize() for s in levels], {str(year): share.loc[levels, str(year)],
                 f"{b0}–{b1}": share.loc[levels, "Baseline"]}, fmt="{:.1f}%")
    ax.set_ylabel("Monitored county-days with PM2.5 ≥ 35.5 (%)")
    ax.set_xlabel("Densest HMS plume over most residents")
    ax.legend(loc="upper left")
    ax.set_title("A plume overhead is often not unhealthy air at the ground", loc="left", fontsize=12)
    save(fig, cfg, "plume_validation")


def heldout(cfg: dict) -> None:
    t = pd.read_csv(path(cfg, "reports", "daily_heldout_experiment.csv"))
    methods = ["nearest", "idw", "xgboost"]
    names = ["Nearest monitor", "IDW", "XGBoost"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    for ax, metric, label, fmt in [(axes[0], "rmse", "RMSE (µg/m³), lower is better", "{:.2f}"),
                                   (axes[1], "recall", "Share of unhealthy days caught", "{:.0%}")]:
        piv = t.pivot(index="method", columns="cv", values=metric).loc[methods]
        labeled_bars(ax, names, {"Random CV": piv["random"], "Spatial-block CV": piv["spatial"]}, fmt=fmt)
        ax.set_title(label, loc="left", fontsize=10, color=INK2)
    axes[0].legend(loc="upper right")
    fig.suptitle("Held-out monitors: random CV overstates accuracy", x=0.01, ha="left", fontsize=12)
    save(fig, cfg, "daily_heldout_experiment")


def svi_quintiles(cfg: dict) -> None:
    q = pd.read_csv(path(cfg, "reports", "equity_svi_quintiles.csv"))
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    labeled_bars(ax, q["quintile"].str.replace(" (", "\n(", regex=False),
                 {str(year): q["2023"], f"{b0}–{b1} average": q["baseline"]},
                 err={str(year): (q["2023_lo"], q["2023_hi"]),
                      f"{b0}–{b1} average": (q["baseline_lo"], q["baseline_hi"])})
    ax.set_ylabel("Unhealthy smoke days per adult with asthma")
    ax.set_xlabel("County SVI quintile (95% CI, state-cluster bootstrap)")
    ax.legend(loc="upper right")
    ax.set_title("Unhealthy smoke days per adult with asthma, by county social vulnerability", loc="left", fontsize=12)
    save(fig, cfg, "svi_quintiles")


def concentration_curves(cfg: dict, df: pd.DataFrame) -> None:
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    rank, w = df[cfg["analysis"]["rank_by"]], df["asthma_adults"]
    fig, ax = plt.subplots(figsize=(6.2, 6))
    for i, (col, label) in enumerate([("smoke_pm_days", str(year)), ("smoke_pm_days_base", f"{b0}–{b1}")]):
        c = equity.concentration_curve(df[col], rank, w)
        ci = equity.concentration_index(df[col], rank, w)
        ax.plot(c["cum_people"], c["cum_exposure"], color=SERIES[i], linewidth=2, label=f"{label} (C = {ci:+.2f})")
    ax.plot([0, 1], [0, 1], color="#bbbbbb", linewidth=1, linestyle="--", label="Equal share (C = 0)")
    ax.legend(loc="lower right", fontsize=9)
    ax.set_xlabel("Cumulative share of adults with asthma,\nfrom least to most vulnerable county (SVI)")
    ax.set_ylabel("Cumulative share of asthma smoke-days")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title("Concentration curves", loc="left", fontsize=12)
    save(fig, cfg, "concentration_curves")


def main(cfg: dict) -> None:
    df = pd.read_parquet(path(cfg, "processed", "analysis_flags.parquet"))
    shapes = gpd.read_parquet(path(cfg, "interim", "counties.parquet"))[["GEOID", "state", "geometry"]]
    shapes["geometry"] = shapes.simplify(1500)
    states = shapes.dissolve("state")
    maps(cfg, df, shapes, states)
    plume_validation(cfg)
    heldout(cfg)
    svi_quintiles(cfg)
    concentration_curves(cfg, df)
    log.info("Figures written to %s", path(cfg, "figures"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

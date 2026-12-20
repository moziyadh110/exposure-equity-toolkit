"""M14 site data: small JSON files for the static site in site/, built from the pipeline outputs.

- map.json: county and state shapes as SVG path strings (borders simplified, neighbours keep shared edges)
- counties.json: per-county numbers, the same ones the agent's get_profile tool returns
- story.json: headline numbers and the data behind each chart
- alerts.json: agent alerts with their checks (only once `run.py agent-eval` has run)
It also writes the real numbers into site/index.html, so the page reads correctly without JavaScript.
"""

import json
import logging
import math
import re

import numpy as np
import pandas as pd
import shapely

from src.agent.agent import load_table, profile
from src.common import load_config, path
from src.core import equity

log = logging.getLogger(__name__)
CONSTANT_KEYS = ["data_year", "season", "baseline_years", "definition"]  # same for every county: stored once


def svg_path(geom, transform) -> str:
    """SVG path for a (multi)polygon: absolute first point, then relative moves, in tenths of a pixel."""
    out = []
    for poly in getattr(geom, "geoms", [geom]):
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.round(transform(np.asarray(ring.coords)) * 10).astype(int)
            steps = np.diff(xy, axis=0)
            steps = steps[(steps != 0).any(axis=1)]
            if len(steps) < 3:  # ring collapsed to a point or line at this scale: nothing to draw
                continue
            moves = " ".join(f"{dx / 10:g},{dy / 10:g}" for dx, dy in steps)
            out.append(f"M{xy[0, 0] / 10:g},{xy[0, 1] / 10:g}l{moves}z")
    return "".join(out)


def map_shapes(cfg: dict) -> dict:
    """Simplified county and state outlines in a width x height pixel box (EPSG:5070, north up)."""
    cty = pd.read_parquet(path(cfg, "interim", "counties.parquet"))
    geoms = shapely.coverage_simplify(shapely.from_wkb(cty["geometry"]), cfg["site"]["map_tolerance_m"])
    minx, miny, maxx, maxy = shapely.total_bounds(geoms)
    width = cfg["site"]["map_width"]
    k = width / (maxx - minx)
    transform = lambda xy: np.column_stack([(xy[:, 0] - minx) * k, (maxy - xy[:, 1]) * k])  # noqa: E731
    states = pd.Series(geoms).groupby(cty["state"].values).agg(lambda g: shapely.union_all(g.values))
    log.info("Map: %d counties, %d states, %d points", len(geoms), len(states),
             shapely.get_num_coordinates(geoms).sum())
    return {"width": width, "height": round((maxy - miny) * k, 1),
            "counties": {g: svg_path(s, transform) for g, s in zip(cty["GEOID"], geoms)},
            "states": {st: svg_path(s, transform) for st, s in states.items()}}


def county_rows(cfg: dict) -> dict:
    """Every county's get_profile numbers, as field names plus one row of values per county."""
    table = load_table(cfg)
    profiles = [profile(table, g, cfg) for g in table.index]
    fields = ["GEOID"] + [k for k in profiles[0] if k not in CONSTANT_KEYS]
    return {"constants": {k: profiles[0][k] for k in CONSTANT_KEYS}, "fields": fields,
            "rows": [[g] + [p[k] for k in fields[1:]] for g, p in zip(table.index, profiles)]}


def curves(df: pd.DataFrame, rank_by: str, points: int = 101) -> dict:
    """Concentration curves for 2023 and the baseline, resampled to evenly spaced shares of people."""
    grid = np.linspace(0, 1, points)
    out = {"x": grid.round(3).tolist()}
    for col in ["smoke_pm_days", "smoke_pm_days_base"]:
        c = equity.concentration_curve(df[col], df[rank_by], df["asthma_adults"])
        out[col] = np.interp(grid, c["cum_people"], c["cum_exposure"]).round(4).tolist()
    return out


def regional_equity(cfg: dict, asthma: pd.DataFrame) -> dict:
    """Numbers for the site's sentence on regional equity: between-region share and within-region indices."""
    t = pd.read_csv(path(cfg, "reports", "equity_by_region.csv")).set_index(["scope", "measure"])
    regions = asthma[asthma["region"] != "US"].set_index("region")["person_days_2023"]
    within = {f"within_{r}_{k}2023": float(t.loc[(r, "within-region index"), f"{c}_2023"])
              for r in regions.index for k, c in [("", "value"), ("lo_", "lo"), ("hi_", "hi")]}
    v = t["value_2023"]
    return {"between_share_2023": float(v[("US", "between")] / v[("US", "total")]),
            "smoke_share_midwest_northeast_2023": float(regions[["Midwest", "Northeast"]].sum() / regions.sum()),
            **within}


def story(cfg: dict) -> dict:
    """Headline numbers and chart data, read from the analysis reports."""
    rep = lambda name: pd.read_csv(path(cfg, "reports", f"{name}.csv"))  # noqa: E731
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    headline = rep("headline").set_index("metric")["value"]
    burden = rep("burden_by_region")
    asthma = burden[burden["population"] == "asthma_adults"]
    plume = rep("plume_validation_levels").assign(period=lambda d: np.where(d["year"] == year, "now", "base"))
    plume = plume.assign(hits=plume["share_unhealthy"] * plume["county_days"]).groupby(["level", "period"])
    plume_share = (plume["hits"].sum() / plume["county_days"].sum()).unstack("period")
    panel = pd.read_parquet(path(cfg, "processed", "county_year.parquet"))
    flags = pd.read_parquet(path(cfg, "processed", "analysis_flags.parquet"))
    return {
        "meta": {"year": year, "baseline": [b0, b1], "unhealthy_pm25": cfg["pm25"]["unhealthy"],
                 "min_pop_share": cfg["smoke"]["min_pop_share"], "counties": len(flags)},
        "headline": {k: (v if isinstance(v, str) else float(v)) for k, v in headline.items()},
        "adults_with_asthma": float(asthma.loc[asthma["region"] == "US", "people"].iloc[0]),
        "regions": asthma[["region", "people", "person_days_2023", "person_days_baseline", "ratio"]]
        .round(3).to_dict("records"),
        "by_year": panel.groupby("year")["smoke_pm_days"].mean().round(3).to_dict(),
        "quintiles": rep("equity_svi_quintiles").round(3).to_dict("records"),
        "curves": curves(flags, cfg["analysis"]["rank_by"]),
        "plume": {lv: plume_share.loc[lv].round(4).to_dict() for lv in ["none", "light", "medium", "heavy"]},
        "heldout": rep("daily_heldout_experiment")[["cv", "method", "rmse", "recall", "precision"]]
        .round(3).to_dict("records"),
        "conformal": rep("daily_conformal")[["year", "coverage", "coverage_unhealthy_days"]]
        .round(3).to_dict("records"),
        "gapfill": rep("daily_gapfill_by_year").rename(columns={"date": "year"})[["year", "share_estimated"]]
        .round(3).to_dict("records"),
        "flags": rep("flags_by_region").round(0).to_dict("records"),
        "regional_equity": {k: round(v, 3) for k, v in regional_equity(cfg, asthma).items()},
    }


def alerts(cfg: dict) -> list | None:
    """Agent alerts that passed or failed the evaluation, or None if the evaluation hasn't run yet."""
    src = path(cfg, "reports", "agent_alerts.csv")
    if not src.exists():
        return None
    df = pd.read_csv(src, dtype={"GEOID": str}).dropna(subset=["alert"])
    keep = ["GEOID", "county", "audience", "alert", "grade", "faithful", "readable", "format", "required",
            "units", "plain_zero", "flags", "no_banned", "passed", "tool_calls"]
    keep = [k for k in keep if k in df]  # alerts recorded before a check existed simply lack it
    records = df[keep].round({"grade": 1}).to_dict("records")
    for r in records:
        r["tool_calls"] = json.loads(r["tool_calls"])
    return records


def _round(v: float) -> int:
    return math.floor(v + 0.5)  # like JavaScript's Math.round, so HTML and script show the same text


FORMATS = {  # same output as the `fmt` table in site/js/main.js
    "millions": lambda v: f"{v / 1e6:.1f}M",
    "thousands": lambda v: f"{_round(v / 1e3)}k",
    "times": lambda v: f"{v:.1f}×",
    "int": lambda v: f"{_round(v):,}",
    "pct": lambda v: f"{_round(v * 100)}%",
    "pct1": lambda v: f"{v * 100:.1f}%",
    "num1": lambda v: f"{v:.1f}",
    "num2": lambda v: f"{v:.2f}",
    "signed": lambda v: "0.00" if abs(v) < 0.005 else f"{'+' if v > 0 else '−'}{abs(v):.2f}",
}
FILLED = re.compile(r'(<(\w+)\b[^>]*\bdata-(?:stat|count)="([^"]+)"[^>]*>)([^<]*)(</\2>)')


def page_values(story_data: dict, counties: dict) -> dict:
    """Every value a data-stat or data-count element in index.html can ask for."""
    days = counties["fields"].index("unhealthy_smoke_days")
    shares = [g["share_estimated"] for g in story_data["gapfill"]]
    return {**story_data["headline"], **story_data.get("regional_equity", {}),
            "counties_with_any": sum(1 for r in counties["rows"] if r[days] > 0),
            "gapfill_range": f"{_round(min(shares) * 100)}–{_round(max(shares) * 100)}%"}


def fill_html(html: str, values: dict) -> str:
    """Put each value, formatted as the script would, inside its element. Fails on a key the data lacks."""
    def put(m):
        fmt = re.search(r'data-format="([^"]+)"', m[1])
        v = values[m[3]]
        return m[1] + (FORMATS[fmt[1]](float(v)) if fmt else str(v)) + m[5]
    return FILLED.sub(put, html)


def write(cfg: dict, name: str, obj) -> None:
    dest = path(cfg, "site_data", f"{name}.json")
    dest.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    log.info("Wrote %s (%.0f KB)", dest.name, dest.stat().st_size / 1024)


def main(cfg: dict) -> None:
    write(cfg, "map", map_shapes(cfg))
    counties, story_data = county_rows(cfg), story(cfg)
    write(cfg, "counties", counties)
    write(cfg, "story", story_data)
    page = path(cfg, "site_data").parent / "index.html"
    html = fill_html(page.read_text(encoding="utf-8"), page_values(story_data, counties))
    page.write_text(html, encoding="utf-8")
    log.info("Filled %d numbers into %s", len(FILLED.findall(html)), page)
    found = alerts(cfg)
    if found is None:
        log.info("No agent alerts yet (run.py agent-eval): the site hides its alerts section")
    write(cfg, "alerts", found or [])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

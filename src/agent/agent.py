"""M11 AI agent: writes a wildfire smoke alert for one county and one audience.

The model is given a county FIPS code and an audience, calls one tool (get_profile) for the county's numbers from
the analysis table, and writes an alert in a fixed four-part format. Uses the Anthropic API (Claude Opus 5.5).
Credentials come from the environment (ANTHROPIC_API_KEY or `ant auth login`), never from this repo.

Run one alert: python -m src.agent.agent 24510 "older adults"
"""

import json
import logging
import sys

import anthropic
import pandas as pd
from anthropic import beta_tool

from src.common import load_config, path

log = logging.getLogger(__name__)

SYSTEM = """You write short wildfire smoke alerts about one US county for one audience, for a public health team.
Call get_profile once with the county's FIPS code, then write the alert from its result.

Use these four headings, in this order, each on its own line:
{sections}

Rules:
- Write at a grade 8 reading level or lower: short sentences and everyday words. Keep it under 200 words.
- Say the numbers are for {season} {year}, and compare them with the {b0} to {b1} average.
- Explain in plain words what an "unhealthy smoke day" is, using the definition in the tool result.
- Use only numbers that appear in the tool result, written the same way. Do not calculate or round new numbers.
- If newly_exposed is true, say the county was "newly exposed" to smoke in {year} and may be less prepared for it.
- Under WHAT YOU CAN DO, give general steps for the audience: check the air quality, spend less time outdoors on
  smoky days, keep indoor air cleaner, and ask a health care provider about a plan for smoky days. Give no medical
  advice: do not mention medicines, inhalers or doses.
- The numbers describe where smoke went. Never say that smoke caused asthma, COPD or any other health number, and
  do not use the words "cause", "led to", "resulted in" or "due to".
- Under LIVE INFO, point readers to AirNow.gov for today's air quality.
Write only the alert."""


def load_table(cfg: dict) -> pd.DataFrame:
    """Analysis table with flags, plus the share of the study year's days with model-estimated PM2.5."""
    df = pd.read_parquet(path(cfg, "processed", "analysis_flags.parquet"))
    daily = pd.read_parquet(path(cfg, "interim", "pm25_county_day.parquet"), columns=["GEOID", "date", "estimated"])
    year = daily[daily["date"].dt.year == cfg["spine"]["year"]]
    est = year.groupby("GEOID")["estimated"].mean().rename("pm25_estimated_share")
    df = df.merge(est, on="GEOID", how="left").set_index("GEOID")
    log.info("Agent table: %d counties", len(df))
    return df


def profile(table: pd.DataFrame, geoid: str, cfg: dict) -> dict:
    """The numbers the agent may use for one county, rounded the way an alert should print them."""
    r = table.loc[geoid]
    year, (b0, b1) = cfg["spine"]["year"], cfg["spine"]["baseline"]
    share = round(cfg["smoke"]["min_pop_share"] * 100)
    return {
        "county": f"{r['name']}, {r['state']}",
        "data_year": year,
        "season": "May to September",
        "baseline_years": f"{b0} to {b1}",
        "definition": f"An unhealthy smoke day is a day when a wildfire smoke plume was over at least {share}% of "
                      f"the county's residents and fine-particle pollution (PM2.5) reached "
                      f"{cfg['pm25']['unhealthy']} micrograms per cubic meter or more, a level EPA calls unhealthy "
                      f"for sensitive groups.",
        "unhealthy_smoke_days": int(r["smoke_pm_days"]),
        "unhealthy_smoke_days_baseline_average": round(float(r["smoke_pm_days_base"]), 1),
        "percent_of_us_counties_with_fewer_unhealthy_smoke_days":
            round(float((table["smoke_pm_days"] < r["smoke_pm_days"]).mean() * 100)),
        "days_with_medium_or_heavy_smoke_plume": int(r["smoke_days_medium_plus"]),
        "season_average_pm25": round(float(r["pm25_season_mean"]), 1),
        "pm25_mostly_estimated_by_model": bool(r["pm25_estimated_share"] > 0.5),
        "adults_with_asthma": int(round(r["asthma_adults"], -2)),
        "percent_adults_with_asthma": round(float(r["asthma_crude"]), 1),
        "percent_adults_with_copd": round(float(r["copd_crude"]), 1),
        "percent_aged_65_plus": round(float(r["pct_65plus"]), 1),
        "social_vulnerability_percentile": round(float(r["svi_overall"]) * 100),
        "newly_exposed": bool(r["newly_exposed"]),
        "triple_burden": bool(r["triple_burden"]),
    }


def system_prompt(cfg: dict) -> str:
    b0, b1 = cfg["spine"]["baseline"]
    return SYSTEM.format(sections="\n".join(cfg["evaluation"]["sections"]), season="May to September",
                         year=cfg["spine"]["year"], b0=b0, b1=b1)


def write_alert(client: anthropic.Anthropic, cfg: dict, table: pd.DataFrame, geoid: str, audience: str,
                calls: list | None = None) -> str:
    """Run the tool-calling loop for one county and audience; return the alert text.

    If `calls` is given, each tool call is appended to it as {"input": fips, "output": result JSON}.
    """

    @beta_tool
    def get_profile(fips: str) -> str:
        """Get 2023 wildfire smoke exposure and health-risk numbers for one US county.

        Args:
            fips: 5-digit county FIPS code, e.g. "24510".
        """
        result = json.dumps(profile(table, fips, cfg) if fips in table.index
                            else {"error": f"unknown county FIPS code {fips}"})
        if calls is not None:
            calls.append({"input": fips, "output": result})
        return result

    a = cfg["agent"]
    runner = client.beta.messages.tool_runner(
        model=a["model"],
        max_tokens=a["max_tokens"],
        max_iterations=5,
        system=system_prompt(cfg),
        thinking={"type": "adaptive"},
        output_config={"effort": a["effort"]},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if Opus 5.5 declines, the API retries on a fallback model in the same call
        tools=[get_profile],
        messages=[{"role": "user", "content": f"Write the alert for county {geoid}, for {audience}."}],
    )
    final = runner.until_done()
    if final.stop_reason != "end_turn":
        raise RuntimeError(f"{geoid} / {audience}: stopped with {final.stop_reason}")
    return "".join(b.text for b in final.content if b.type == "text").strip()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cfg = load_config()
    print(write_alert(anthropic.Anthropic(), cfg, load_table(cfg), sys.argv[1], sys.argv[2]))

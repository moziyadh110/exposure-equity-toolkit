"""M11 AI agent: writes a wildfire smoke alert for one county and one audience.

The model is given a county FIPS code and an audience, calls one tool (get_profile) for the county's numbers from
the analysis table, and writes an alert in a fixed four-part format. Uses DeepSeek through its OpenAI-format API.
The key comes from the DEEPSEEK_API_KEY environment variable, never from this repo.

Run one alert: python -m src.agent.agent 24510 "older adults"
"""

import json
import logging
import os
import sys

import pandas as pd
from openai import OpenAI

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
- Write every PM2.5 number with its unit right after it: "micrograms per cubic meter".
- Never write "0.0". When a number of days is 0 or 0.0, write "no" (for example "no unhealthy smoke days") or "0".
- If newly_exposed is true, say the county was "newly exposed" to smoke in {year} and may be less prepared for it.
- If triple_burden is true, say it is a "triple burden" county: many unhealthy smoke days, many adults with asthma
  and high social vulnerability, compared with other US counties. Use no extra numbers for this.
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


TOOLS = [{"type": "function", "function": {
    "name": "get_profile",
    "description": "Get 2023 wildfire smoke exposure and health-risk numbers for one US county.",
    "parameters": {"type": "object", "required": ["fips"], "properties": {
        "fips": {"type": "string", "description": '5-digit county FIPS code, e.g. "24510".'}}},
}}]


def make_client(cfg: dict) -> OpenAI:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit("Set the DEEPSEEK_API_KEY environment variable to run the agent.")
    return OpenAI(api_key=key, base_url=cfg["agent"]["base_url"])


def get_profile(table: pd.DataFrame, arguments: str, cfg: dict) -> tuple[str, str]:
    """Run the tool on the model's JSON arguments; return (fips, result JSON)."""
    try:
        fips = str(json.loads(arguments).get("fips", ""))
    except json.JSONDecodeError:
        return "", json.dumps({"error": "arguments must be JSON like {\"fips\": \"24510\"}"})
    if fips not in table.index:
        return fips, json.dumps({"error": f"unknown county FIPS code {fips}"})
    return fips, json.dumps(profile(table, fips, cfg))


def write_alert(client: OpenAI, cfg: dict, table: pd.DataFrame, geoid: str, audience: str,
                calls: list | None = None, max_turns: int = 5) -> str:
    """Run the tool-calling loop for one county and audience; return the alert text.

    If `calls` is given, each tool call is appended to it as {"input": fips, "output": result JSON}.
    """
    a = cfg["agent"]
    messages = [{"role": "system", "content": system_prompt(cfg)},
                {"role": "user", "content": f"Write the alert for county {geoid}, for {audience}."}]
    for _ in range(max_turns):
        choice = client.chat.completions.create(model=a["model"], max_tokens=a["max_tokens"], messages=messages,
                                                tools=TOOLS, reasoning_effort=a["effort"]).choices[0]
        message = choice.message
        messages.append(message)  # kept whole: DeepSeek needs its reasoning passed back while tools are in use
        if not message.tool_calls:
            if choice.finish_reason != "stop" or not message.content:
                raise RuntimeError(f"{geoid} / {audience}: stopped with {choice.finish_reason}")
            return message.content.strip()
        for call in message.tool_calls:
            fips, result = get_profile(table, call.function.arguments, cfg)
            if calls is not None:
                calls.append({"input": fips, "output": result})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    raise RuntimeError(f"{geoid} / {audience}: no alert after {max_turns} turns")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cfg = load_config()
    print(write_alert(make_client(cfg), cfg, load_table(cfg), sys.argv[1], sys.argv[2]))

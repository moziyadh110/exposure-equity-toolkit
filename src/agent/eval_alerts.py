"""M12 evaluation of agent alerts: 30 counties x 3 audiences, each alert checked automatically.

Checks per alert:
- faithful: every number in the alert matches a number in the county's tool result (allowing rounding)
- readable: Flesch-Kincaid grade at or below evaluation.max_grade
- format: the four section headings in order, and AirNow.gov
- required: names the data year and season, and uses "unhealthy smoke day"
- units: every PM2.5 value (season average, unhealthy threshold) is followed by µg/m³ or "micrograms per cubic meter"
- plain_zero: no "0.0" anywhere; zero is written "no" or "0"
- flags: says "triple burden" and "newly exposed" when the county has those flags
- no_banned: no causal wording or medical advice (evaluation.banned_phrases)
Writes reports/agent_alerts.csv (one row per alert, with its text and tool calls) and reports/agent_eval.csv
(pass rates).
"""

import json
import logging
import re

import pandas as pd
import textstat
from openai import OpenAIError

from src.agent.agent import load_table, make_client, profile, write_alert
from src.common import load_config, path

log = logging.getLogger(__name__)
NUMBER = re.compile(r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?")
CHECKS = ["faithful", "readable", "format", "required", "units", "plain_zero", "flags", "no_banned"]
UNIT = re.compile(r"\s*(µg/m³|µg/m3|ug/m3|micrograms? per cubic met(er|re))", re.IGNORECASE)


def numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in NUMBER.findall(text)]


def faithful(alert: str, prof: dict) -> bool:
    """True if each number in the alert equals some tool-result number rounded to the alert's precision."""
    allowed = [float(n) for n in numbers(json.dumps(prof))]
    for n in numbers(alert):
        decimals = len(n.split(".")[1]) if "." in n else 0
        if not any(round(v, decimals) == float(n) for v in allowed):
            return False
    return True


def grade(alert: str, sections: list[str]) -> float:
    body = "\n".join(line for line in alert.splitlines() if line.strip().strip("#*: ").upper() not in sections)
    return textstat.flesch_kincaid_grade(body)


def has_format(alert: str, sections: list[str]) -> bool:
    """Section headings appear in order (markdown marks allowed), and the alert points to AirNow.gov."""
    heads = [line.strip().strip("#*: ").upper() for line in alert.splitlines()]
    found = [h for h in heads if h in sections]
    return found == sections and "airnow.gov" in alert.lower()


def has_required(alert: str, prof: dict) -> bool:
    text = alert.lower()
    return str(prof["data_year"]) in text and "may" in text and "september" in text and "unhealthy smoke day" in text


def has_units(alert: str, prof: dict, cfg: dict) -> bool:
    """Each PM2.5 value in the alert is followed by its unit. A value that is also another profile number (e.g. a
    percent of 13.7) is skipped, since the text can't say which one it is; a value followed by % is a percent."""
    others = [v for k, v in prof.items() if isinstance(v, float | int) and not isinstance(v, bool)
              and k != "season_average_pm25"]
    for v in {float(prof["season_average_pm25"]), float(cfg["pm25"]["unhealthy"])}:
        if v != cfg["pm25"]["unhealthy"] and v in others:
            continue
        text = rf"{int(v)}(?:\.0)?" if v.is_integer() else re.escape(str(v))
        for m in re.finditer(rf"(?<![\d.]){text}(?!\d|\.\d)", alert):
            rest = alert[m.end():]
            if not rest.startswith("%") and not UNIT.match(rest):
                return False
    return True


def has_plain_zero(alert: str) -> bool:
    return not re.search(r"(?<![\d.])0\.0(?!\d)", alert)


def has_flags(alert: str, prof: dict) -> bool:
    text = alert.lower()
    return ((not prof["triple_burden"] or re.search(r"triple[- ]burden", text) is not None)
            and (not prof["newly_exposed"] or "newly exposed" in text))


def has_banned(alert: str, patterns: list[str]) -> bool:
    return any(re.search(p, alert, re.IGNORECASE) for p in patterns)


def evaluate(alert: str, prof: dict, cfg: dict) -> dict:
    ev = cfg["evaluation"]
    g = grade(alert, ev["sections"])
    return {"grade": g, "faithful": faithful(alert, prof), "readable": g <= ev["max_grade"],
            "format": has_format(alert, ev["sections"]), "required": has_required(alert, prof),
            "units": has_units(alert, prof, cfg), "plain_zero": has_plain_zero(alert), "flags": has_flags(alert, prof),
            "no_banned": not has_banned(alert, ev["banned_phrases"])}


def sample_counties(table: pd.DataFrame, n: int, seed: int) -> list[str]:
    """n counties: a third triple-burden, a third newly exposed (not triple), the rest from all other counties."""
    k = n // 3
    triple = table[table["triple_burden"]]
    newly = table[table["newly_exposed"] & ~table["triple_burden"]]
    other = table.drop(triple.index.union(newly.index))
    picks = [triple.sample(k, random_state=seed), newly.sample(k, random_state=seed),
             other.sample(n - 2 * k, random_state=seed)]
    return [g for p in picks for g in p.index]


def main(cfg: dict) -> pd.DataFrame:
    table, ev = load_table(cfg), cfg["evaluation"]
    client = make_client(cfg)
    rows = []
    for geoid in sample_counties(table, ev["n_places"], ev["seed"]):
        prof = profile(table, geoid, cfg)
        for audience in cfg["agent"]["audiences"]:
            calls = []
            try:
                alert = write_alert(client, cfg, table, geoid, audience, calls)
            except (OpenAIError, RuntimeError) as e:  # keep going; one failure shouldn't lose the run
                log.warning("%s / %s failed: %s", geoid, audience, e)
                rows.append({"GEOID": geoid, "county": prof["county"], "audience": audience, "error": str(e)})
                continue
            checks = evaluate(alert, prof, cfg)
            rows.append({"GEOID": geoid, "county": prof["county"], "audience": audience, **checks,
                         "passed": all(checks[c] for c in CHECKS), "alert": alert, "tool_calls": json.dumps(calls)})
            log.info("%s / %s: %s", prof["county"], audience, "pass" if rows[-1]["passed"] else "FAIL")
    alerts = pd.DataFrame(rows)
    alerts.to_csv(path(cfg, "reports", "agent_alerts.csv"), index=False)
    ok = alerts.dropna(subset=["alert"]) if "alert" in alerts else alerts.iloc[:0]
    rates = {c: ok[c].astype(bool).mean() for c in CHECKS + ["passed"]}
    summary = pd.Series({"alerts": len(alerts), "errors": len(alerts) - len(ok), **rates,
                         "median_grade": ok["grade"].median()})
    summary.rename("value").to_csv(path(cfg, "reports", "agent_eval.csv"), index_label="metric")
    log.info("Agent evaluation:\n%s", summary.round(3).to_string())
    return alerts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

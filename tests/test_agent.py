import json
from types import SimpleNamespace as NS

import pandas as pd

from src.agent.agent import profile, system_prompt, write_alert
from src.agent.eval_alerts import (
    evaluate,
    faithful,
    has_banned,
    has_flags,
    has_format,
    has_plain_zero,
    has_units,
    sample_counties,
)
from src.common import load_config

CFG = load_config()
SECTIONS = CFG["evaluation"]["sections"]


def table():
    n = 9
    return pd.DataFrame({
        "name": [f"C{i}" for i in range(n)], "state": "MD", "smoke_pm_days": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "smoke_pm_days_base": 0.44, "smoke_days_medium_plus": 20, "pm25_season_mean": 9.06,
        "pm25_estimated_share": [1.0] * 8 + [0.0], "asthma_adults": 12_345.0, "asthma_crude": 10.04,
        "copd_crude": 6.5, "pct_65plus": 18.25, "svi_overall": 0.8123,
        "newly_exposed": [False] * 8 + [True], "triple_burden": [True] * 3 + [False] * 6,
    }, index=pd.Index([f"2400{i}" for i in range(n)], name="GEOID"))


def alert(body="On 4 unhealthy smoke days in May to September 2023, PM2.5 averaged 9.1 micrograms per cubic meter."):
    return "\n".join(["HEADLINE", "Smoke alert", "WHAT WE KNOW", body, "WHAT YOU CAN DO", "Stay inside.",
                      "LIVE INFO", "Check AirNow.gov."])


def test_profile_rounds_and_ranks():
    p = profile(table(), "24008", CFG)
    assert p["unhealthy_smoke_days"] == 8 and p["percent_of_us_counties_with_fewer_unhealthy_smoke_days"] == 89
    assert p["adults_with_asthma"] == 12_300 and p["social_vulnerability_percentile"] == 81
    assert p["newly_exposed"] and not p["pm25_mostly_estimated_by_model"] and "35.5" in p["definition"]


def test_faithful_allows_rounding_but_not_new_numbers():
    p = profile(table(), "24004", CFG)
    assert faithful("4 days, 12,300 adults, 9.1 or 9 ug, 2018 to 2022, PM2.5", p)
    assert not faithful("about 12,000 adults", p)
    assert not faithful("9 times more", {"x": 4})


def test_format_needs_sections_in_order_and_airnow():
    assert has_format(alert(), SECTIONS)
    assert has_format(alert().replace("HEADLINE", "## **Headline:**"), SECTIONS)
    assert not has_format(alert().replace("AirNow.gov", "the news"), SECTIONS)
    a = alert()
    swapped = a.replace("WHAT WE KNOW", "X").replace("WHAT YOU CAN DO", "WHAT WE KNOW").replace("X", "WHAT YOU CAN DO")
    assert not has_format(swapped, SECTIONS)


def test_banned_catches_causal_wording_and_medicine():
    pats = CFG["evaluation"]["banned_phrases"]
    assert has_banned("Smoke caused more asthma here.", pats) and has_banned("Keep your inhaler close.", pats)
    assert not has_banned("Smoke reached this county on 4 days.", pats)


def test_evaluate_passes_good_alert_and_requires_flags():
    ok = evaluate(alert(), profile(table(), "24004", CFG), CFG)
    assert all(ok[c] for c in ["faithful", "format", "required", "units", "plain_zero", "flags", "no_banned"])
    assert not evaluate(alert(), profile(table(), "24008", CFG), CFG)["flags"]  # newly exposed not mentioned


def test_units_needed_on_every_pm25_value_but_not_on_percents():
    p = profile(table(), "24004", CFG)  # season average 9.1, threshold 35.5
    assert has_units("PM2.5 averaged 9.1 µg/m³ and reached 35.5 micrograms per cubic meter.", p, CFG)
    assert not has_units("PM2.5 averaged 9.1 this season.", p, CFG)
    assert not has_units("It reached 35.5 on bad days.", p, CFG)
    assert has_units("About 9.1% of adults here.", p, CFG)  # a percent, not PM2.5
    assert has_units("There were 4 days.", p, CFG)


def test_plain_zero_and_flags():
    assert not has_plain_zero("It had 0.0 unhealthy smoke days.") and has_plain_zero("It had no unhealthy smoke days.")
    assert has_plain_zero("PM2.5 averaged 10.05 and 30.0 here.")
    triple = profile(table(), "24000", CFG)
    assert has_flags("This is a triple-burden county.", triple) and not has_flags("Smoke came here.", triple)


def test_sample_counties_draws_a_third_from_each_group():
    picks = sample_counties(table(), 3, seed=1)
    t = table().loc[picks]
    assert len(set(picks)) == 3 and t["triple_burden"].sum() == 1 and t["newly_exposed"].sum() == 1


def test_system_prompt_lists_sections_and_years():
    s = system_prompt(CFG)
    assert all(h in s for h in SECTIONS) and "2018 to 2022" in s


class FakeClient:
    """Stands in for the OpenAI client: first asks for a tool, then answers. Records what it was sent."""

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.sent.append(list(kwargs["messages"]))
        return NS(choices=[self.replies.pop(0)])


def test_write_alert_runs_the_tool_and_returns_the_answer():
    call = NS(id="c1", function=NS(arguments=json.dumps({"fips": "24004"})))
    client = FakeClient([NS(finish_reason="tool_calls", message=NS(tool_calls=[call], content=None)),
                         NS(finish_reason="stop", message=NS(tool_calls=None, content=" HEADLINE ... "))])
    calls = []
    assert write_alert(client, CFG, table(), "24004", "older adults", calls) == "HEADLINE ..."
    assert calls[0]["input"] == "24004" and json.loads(calls[0]["output"])["unhealthy_smoke_days"] == 4
    tool_msg = client.sent[1][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "c1"

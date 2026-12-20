"""M14 one-page research summary: site/summary.pdf, printed from an HTML page with headless Microsoft Edge.

The numbers come from the same story() data as the site, so the PDF, the site and the reports never disagree.
The HTML is a temporary file: only the PDF is kept (and served with the site).
"""

import logging
import subprocess
import tempfile
import time
from html import escape
from pathlib import Path

import pandas as pd

from src.common import load_config, path
from src.site.export import story

log = logging.getLogger(__name__)


def numbers(s: dict, cfg: dict) -> dict:
    """The handful of values the page quotes, already formatted."""
    h = {k: float(v) for k, v in s["headline"].items() if not str(v).endswith("counties")}
    region = {r["region"]: r["ratio"] for r in s["regions"]}
    q = {r["quintile"][:2]: r[str(s["meta"]["year"])] for r in s["quintiles"]}
    b0, b1 = s["meta"]["baseline"]
    out = {
        "year": s["meta"]["year"], "base": f"{b0}–{b1}", "counties": f"{s['meta']['counties']:,}",
        "pm": s["meta"]["unhealthy_pm25"], "share": round(s["meta"]["min_pop_share"] * 100),
        "asthma_days": f"{h['asthma_smoke_days_2023'] / 1e6:.1f}M",
        "asthma_days_base": f"{h['asthma_smoke_days_baseline'] / 1e6:.1f}M",
        "ratio": f"{h['asthma_smoke_days_ratio']:.1f}",
        "in_any": f"{h['adults_with_asthma_in_counties_with_any_2023'] / 1e6:.1f}M",
        "ci": f"{h['concentration_index_2023']:.2f}".replace("-", "−"),
        "ci_lo": f"{h['concentration_index_2023_lo']:.2f}".replace("-", "−"),
        "ci_hi": f"{h['concentration_index_2023_hi']:.2f}".replace("-", "−"),
        "ci_base": f"{h['concentration_index_baseline']:+.2f}".replace("-", "−"),
        "q1": f"{q['Q1']:.1f}", "q5": f"{q['Q5']:.1f}",
        "midwest": f"{region['Midwest']:.0f}", "northeast": f"{region['Northeast']:.0f}",
        "west": f"{region['West']:.2f}",
        "plume_unhealthy": f"{h['plume_days_unhealthy_share'] * 100:.1f}",
        "unhealthy_plume": f"{h['unhealthy_days_with_plume_share'] * 100:.0f}",
        "triple": int(h["triple_burden_counties"]),
        "triple_people": f"{h['triple_burden_adults_with_asthma'] / 1e3:.0f}k",
        "newly": int(h["newly_exposed_counties"]),
        "newly_people": f"{h['newly_exposed_adults_with_asthma'] / 1e6:.1f}M",
        "gapfill": f"{min(r['share_estimated'] for r in s['gapfill']) * 100:.0f}–"
                   f"{max(r['share_estimated'] for r in s['gapfill']) * 100:.0f}",
        "site": cfg["site"]["url"].removeprefix("https://"), "repo": cfg["site"]["repo"].removeprefix("https://"),
        "author": cfg["site"]["author"],
    }
    eq = s["regional_equity"]
    within = {k.split("_")[1]: v for k, v in eq.items() if k.startswith("within_") and k.count("_") == 2}
    hi, lo = max(within, key=within.get), min(within, key=within.get)
    out |= {"between": f"{eq['between_share_2023'] * 100:.0f}",
            "mw_ne": f"{eq['smoke_share_midwest_northeast_2023'] * 100:.0f}",
            "within_hi": f"{within[hi]:+.2f}".replace("-", "−"), "within_hi_region": hi,
            "within_lo": f"{within[lo]:+.2f}".replace("-", "−"), "within_lo_region": lo}
    return out


def agent_line(cfg: dict) -> str:
    """One sentence on the alert evaluation, or nothing if it has not run yet."""
    f = path(cfg, "reports", "agent_eval.csv")
    if not f.exists():
        return ""
    ev = pd.read_csv(f).set_index("metric")["value"]
    return f"Of {ev['alerts']:.0f} test alerts, {ev['passed'] * 100:.0f}% passed every check."


def html(n: dict, cfg: dict) -> str:
    fig = lambda name: path(cfg, "figures", name).resolve().as_uri()  # noqa: E731
    n = {k: escape(str(v)) for k, v in n.items()}
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Who breathed the {n['year']} smoke?</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Inter:wght@400;600&display=swap">
<style>
  @page {{ size: letter; margin: 0.45in 0.55in; }}
  body {{ font: 9.1pt/1.4 Inter, "Segoe UI", sans-serif; color: #1f1a17; margin: 0; }}
  h1 {{ font: 600 22pt/1.1 Fraunces, Georgia, serif; margin: 0 0 2pt; }}
  h2 {{ font: 600 11pt/1.2 Fraunces, Georgia, serif; margin: 9pt 0 3pt; }}
  .kicker {{ font-size: 7.5pt; letter-spacing: .12em; text-transform: uppercase; color: #d24100; margin: 0 0 4pt; }}
  .by {{ color: #6b625b; margin: 0 0 8pt; }}
  .lede {{ font-size: 10pt; margin: 0 0 8pt; }}
  .stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6pt; margin: 0 0 8pt; }}
  .stat {{ background: #f8f4ee; border-radius: 6pt; padding: 6pt 8pt; }}
  .stat b {{ display: block; font: 600 16pt/1.1 Fraunces, Georgia, serif; }}
  .stat span {{ font-size: 7.8pt; color: #6b625b; }}
  .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14pt; }}
  img {{ width: 100%; display: block; }}
  ul {{ margin: 0; padding-left: 12pt; }} li {{ margin: 0 0 2pt; }} p {{ margin: 0 0 4pt; }}
  .foot {{ border-top: 1px solid #ebe4da; margin-top: 8pt; padding-top: 4pt; font-size: 7.8pt; color: #6b625b; }}
</style></head><body>
<p class="kicker">Exposure Equity Toolkit · research summary</p>
<h1>Who breathed the {n['year']} smoke?</h1>
<p class="by">{n['author']} · descriptive exposure study of {n['counties']} US counties, May–September {n['year']}
vs {n['base']}</p>
<p class="lede">In {n['year']} Canadian wildfire smoke pushed unhealthy air deep into the Midwest and Northeast, regions
that rarely see it. This study counts how much of that smoke fell on adults with asthma and COPD, and on socially
vulnerable counties, compared with the five years before. It describes where the smoke went; it does not estimate
health effects.</p>
<div class="stats">
  <div class="stat"><b>{n['asthma_days']}</b><span>asthma smoke-days in {n['year']}: adults with asthma × unhealthy
    smoke days</span></div>
  <div class="stat"><b>{n['ratio']}×</b><span>the {n['base']} average of {n['asthma_days_base']}</span></div>
  <div class="stat"><b>{n['in_any']}</b><span>adults with asthma lived in a county with at least one unhealthy smoke
    day</span></div>
  <div class="stat"><b>{n['ci']}</b><span>concentration index by social vulnerability (95% CI {n['ci_lo']} to
    {n['ci_hi']})</span></div>
</div>
<div class="cols">
<div>
  <img src="{fig('map_change_vs_baseline.png')}" alt="Map of change in unhealthy smoke days by county">
  <h2>What we found</h2>
  <ul>
    <li>Asthma smoke-days rose {n['midwest']}× in the Midwest and {n['northeast']}× in the Northeast; the West had
      {n['west']}× its usual amount after its own large fire years.</li>
    <li>In {n['year']} the least vulnerable fifth of counties had {n['q1']} unhealthy smoke days per adult with asthma,
      the most vulnerable fifth {n['q5']}. The concentration index moved from {n['ci_base']} to {n['ci']}: the smoke
      fell more on less vulnerable counties far from the usual western fire zones.</li>
    <li>About {n['between']}% of that index is between Census regions: the Midwest and Northeast had {n['mw_ne']}% of
      asthma smoke-days and are less vulnerable on average. Within regions it ranged from {n['within_hi']}
      ({n['within_hi_region']}) to {n['within_lo']} ({n['within_lo_region']}).</li>
    <li>{n['triple']} <i>triple-burden</i> counties (top 10% smoke, top quarter asthma, high vulnerability) are home to
      {n['triple_people']} adults with asthma; {n['newly']} <i>newly exposed</i> counties, {n['newly_people']}.</li>
  </ul>
</div>
<div>
  <img src="{fig('svi_quintiles.png')}" alt="Bar chart of unhealthy smoke days per adult with asthma by SVI fifth">
  <h2>How it was measured</h2>
  <ul>
    <li><b>Unhealthy smoke day:</b> a NOAA satellite smoke plume over at least {n['share']}% of a county's residents
      <i>and</i> daily PM2.5 of {n['pm']} µg/m³ or more. A plume alone is not enough: only
      {n['plume_unhealthy']}% of plume days were unhealthy at ground level.</li>
    <li><b>PM2.5 for every county-day:</b> {n['gapfill']}% of county-days have no EPA monitor, so an XGBoost model fills
      them, tested on monitors held out by region, with 90% conformal intervals.</li>
    <li><b>People at risk:</b> CDC PLACES asthma and COPD prevalence; CDC/ATSDR Social Vulnerability Index.
      Concentration indices use a state-cluster bootstrap.</li>
    <li><b>Plain-language alerts:</b> an AI agent (DeepSeek) writes county alerts from these numbers, checked for
      accurate figures, PM2.5 units, plain zeros, the county's flags, reading level and non-causal
      wording. {escape(agent_line(cfg))}</li>
  </ul>
  <h2>Limitations</h2>
  <p>County averages hide differences within counties. Prevalence is from 2022 surveys. Most PM2.5 values are modeled.
  Results describe exposure, not harm or cause.</p>
</div>
</div>
<p class="foot">Interactive site: {n['site']} · Code and methods: {n['repo']} · Data: NOAA HMS, EPA AirData, CDC
PLACES 2024, CDC/ATSDR SVI 2022, US Census (public domain).</p>
</body></html>"""


def print_pdf(page: str, out: Path, edge: str, timeout: int = 120) -> None:
    """Print an HTML string to PDF with headless Edge (waits for fonts and images)."""
    out = out.resolve()
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = Path(tmp) / "summary.html"
        src.write_text(page, encoding="utf-8")
        # Own profile folder, or Edge hands the job to an open browser window.
        subprocess.run([edge, "--headless", "--disable-gpu", f"--user-data-dir={tmp}", "--no-pdf-header-footer",
                        "--virtual-time-budget=10000", f"--print-to-pdf={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=timeout)
        wait_for_file(out, timeout)  # msedge.exe is a launcher: it returns before the PDF is written
    log.info("Wrote %s (%d KB)", out.name, out.stat().st_size // 1024)


def wait_for_file(f: Path, timeout: int) -> None:
    """Block until f exists and its size has stopped changing."""
    last = -1
    for _ in range(timeout * 2):
        size = f.stat().st_size if f.exists() else -1
        if size > 0 and size == last:
            return
        last = size
        time.sleep(0.5)
    raise TimeoutError(f"Edge did not write {f} within {timeout}s")


def main(cfg: dict) -> None:
    out = Path(cfg["paths"]["site_data"]).parent / "summary.pdf"
    print_pdf(html(numbers(story(cfg), cfg), cfg), out, cfg["site"]["edge"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

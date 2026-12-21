# Exposure Equity Toolkit

A reusable county-level public health data toolkit. Instance 1: **Who breathed the 2023 smoke?** It measures how much
unhealthy wildfire smoke fell on US adults with asthma and COPD, and on socially vulnerable counties, in May–September
2023 compared with 2018–2022. This is a descriptive exposure-burden study: it describes where the smoke went, not
its health effects.

**[Interactive site](https://moziyadh110.github.io/exposure-equity-toolkit/)** ·
**[One-page summary (PDF)](https://moziyadh110.github.io/exposure-equity-toolkit/summary.pdf)** ·
design and module catalog in [PLAN.md](PLAN.md)

## Results

An **unhealthy smoke day** is a day when a NOAA satellite smoke plume covers at least 50% of a county's residents
*and* the county's daily PM2.5 is 35.5 µg/m³ or more. Results cover 3,109 counties in the contiguous US.

| | 2023 | 2018–2022 average |
|---|---|---|
| Asthma smoke-days (adults with asthma × unhealthy smoke days) | **65.5M** | 18.6M (2023 is 3.5×) |
| Adults with asthma in counties with at least one unhealthy smoke day | **16.5M** | |
| Concentration index by social vulnerability (95% CI) | **−0.20** (−0.31 to −0.09) | +0.06 (−0.24 to 0.19) |

![Change in unhealthy smoke days, 2023 vs 2018–2022](reports/figures/map_change_vs_baseline.png)

- **Where the smoke went.** Compared with 2018–2022, asthma smoke-days rose 25.6× in the Midwest, 18.3× in the
  Northeast and 17.7× in the South. The West had 0.33× its usual amount, because its own fire years in 2020–2021 make
  its baseline high.
- **Who got it.** In 2023 the least vulnerable fifth of counties (by CDC/ATSDR SVI) had 4.2 unhealthy smoke days per
  adult with asthma, and the most vulnerable fifth had 1.4. The negative concentration index means the 2023 smoke fell
  more on less vulnerable counties, mostly in the Midwest and Northeast, far from the usual western fire zones. About
  70% of the national index (−0.14 of −0.20) comes from differences *between* Census regions: the Midwest and Northeast
  had 75% of 2023's asthma smoke-days and are less vulnerable on average than the South and West. The figures that follow are
  a separate measure: each region's own concentration index, with counties ranked against others in the same region.
  These don't add up to the within-region part of the national split. Within regions the picture is mixed: in the
  Midwest the smoke was spread almost evenly by vulnerability (index 0.00, 95% CI −0.06 to 0.04) and in the Northeast it
  leaned slightly toward more vulnerable counties (0.03, −0.02 to 0.15), while in the South it fell more on less
  vulnerable counties (−0.33, −0.44 to −0.17). In the West it also leaned toward less vulnerable counties (−0.21, −0.35
  to 0.12), but the interval includes zero. Table: `reports/equity_by_region.csv`. This describes exposure. It says
  nothing about who was harmed, which also depends on housing, work, health care and other factors this study does not
  measure.
- **Counties to watch.** 31 *triple-burden* counties (top 10% of unhealthy smoke days, top quarter of asthma
  prevalence, SVI of at least 0.75) are home to 432k adults with asthma. 398 *newly exposed* counties (at or below
  the median in 2018–2022, top quarter in 2023) are home to 4.5M.
- **Sanity check.** All 24 Maryland counties and all 62 New York counties had at least one unhealthy smoke day in
  June 2023.

| Smoke days per adult with asthma, by SVI fifth | Concentration curves |
|---|---|
| ![SVI quintiles](reports/figures/svi_quintiles.png) | ![Concentration curves](reports/figures/concentration_curves.png) |

![Triple-burden and newly exposed counties](reports/figures/map_triple_burden_newly_exposed.png)

### How much to trust the exposure numbers

- **A plume overhead is not unhealthy air.** 95.4% of unhealthy county-days had a plume overhead, but only 2.3% of
  plume days were unhealthy at ground level. That is why the study requires both the plume and high PM2.5.
- **Most PM2.5 values are modeled.** 83–85% of county-days have no EPA monitor. An XGBoost model fills them in.
  Tested on monitors held out by region, it ties distance-weighted interpolation on error (RMSE 5.7 vs 5.7 µg/m³)
  but catches a few more unhealthy days (63% vs 60%). A random split looks much better for every method (RMSE 3.7),
  which is why the honest test holds out whole regions.
- **Intervals.** 90% conformal intervals have widths by year and predicted-PM2.5 level. They cover 90% of all days
  and 71% of unhealthy days, the days with the largest errors.
- **Outside check.** For 2018–2022 our daily county PM2.5 was compared with EPA's Downscaler, published by CDC
  (monitors blended with an air-quality model, so a different method, not fully independent data). On the 1.98M
  county-days without a monitor the two agree closely (r = 0.88, mean difference −0.08 µg/m³, RMSE 3.0). Our values
  include 83% of the Downscaler's unhealthy days, and flag about 45% more unhealthy days in total; the Downscaler is
  smoother, and on days with a monitor it also flags fewer unhealthy days than the monitors themselves. 2023 is not
  in the CDC data yet (`reports/pm25_crosscheck.csv`).
- **Prevalence release.** Using the 2025 PLACES release instead of 2024 gives a concentration index of −0.21 and a
  ratio of 3.3, so the findings do not depend on the release (`reports/places_sensitivity.csv`).

| Plume level vs PM2.5 | Held-out-monitor experiment |
|---|---|
| ![Plume validation](reports/figures/plume_validation.png) | ![Held-out monitors](reports/figures/daily_heldout_experiment.png) |

### Plain-language alerts

An AI agent (`src/agent/agent.py`, DeepSeek V4 Pro through its OpenAI-format API) writes a short county smoke alert for one audience (pregnant people, outdoor
workers or older adults). It looks up the county's numbers with one tool. An automatic
evaluation (`run.py agent-eval`) checks 90 alerts (30 counties × 3 audiences) for numbers that match the data, a
grade 8 reading level or lower, the required sections, a unit on every PM2.5 value, no "0.0" (it says "no" or "0"),
a mention of the county's triple-burden or newly-exposed flag when it is set, and no causal or medical-advice wording.
**All 90 alerts passed every check**, with reading levels from grade 4.7 to 7.1 (median 5.6); each alert looked up
the right county with exactly one tool call. The flag check applied to 30 triple-burden and 33 newly-exposed alerts.
Before the unit, zero and flag rules were added to the prompt, only 8 of 90 alerts would have passed these checks.
Automatic checks catch wrong numbers and banned wording, not every awkward phrase. The site replays real runs from this evaluation.

## Limitations

- **Description, not cause.** No outcome is regressed on smoke, and no result should be read as a health effect.
- **County averages** hide differences within counties, especially large western counties.
- **Prevalence timing.** Asthma and COPD prevalence come from 2022 BRFSS (PLACES 2024 release), one year before the
  2023 smoke season. Chronic prevalence changes little year to year, and it is used only to count people at risk.
- **Modeled PM2.5.** Most county-days are estimated, and the model misses about a third of unhealthy days at held-out
  monitors. The conformal intervals and the `smoke_pm_days_possible` column show this uncertainty. The outside
  check against EPA's Downscaler covers 2018–2022 only.
- **HMS drawing changed in 2021.** NOAA analysts drew fewer, much larger light-smoke polygons from 2021, so counts of
  plume days alone are not comparable across years (`reports/hms_drawing_by_year.csv`). The PM2.5 requirement
  avoids this problem.
- **Scope.** Contiguous US, May–September only; Alaska, Hawaii and the territories are excluded.

## Related work

- McArdle CE, et al. [Asthma-associated emergency department visits during the Canadian wildfire smoke episodes,
  United States, April–August 2023](https://doi.org/10.15585/mmwr.mm7234a5). *MMWR* 2023;72(34):926–932.
  Measured health effects of the same smoke season with ED data; this repo only describes who was exposed.
- Meek HC, et al. [Asthma-associated emergency department visits during a wildfire smoke event, New York, June
  2023](https://doi.org/10.15585/mmwr.mm7234a6). *MMWR* 2023;72(34):933–935. The June 2023 episode behind this repo's
  New York and Maryland sanity check.
- Vargo J, et al. [Social vulnerability in US communities affected by wildfire smoke, 2011 to
  2021](https://doi.org/10.2105/AJPH.2023.307286). *Am J Public Health* 2023;113(7):759–767. Also pairs HMS smoke
  with social vulnerability; this repo adds a PM2.5 requirement, the 2023 season and a concentration index.
- Childs ML, et al. [Daily local-level estimates of ambient wildfire smoke PM2.5 for the contiguous
  US](https://doi.org/10.1021/acs.est.2c02934). *Environ Sci Technol* 2022;56(19):13607–13621. A modeled
  smoke-PM2.5 dataset; this repo uses a simpler monitor-based model and checks it against held-out monitors.
- Stowell JD, et al. [Asthma exacerbation due to climate change-induced wildfire smoke in the Western
  US](https://doi.org/10.1088/1748-9326/ac4138). *Environ Res Lett* 2022;17(1):014023. Projects smoke-related asthma
  visits; this repo looks back at one observed season and estimates no health effects.
- Rappold AG, et al. [Community vulnerability to health impacts of wildland fire smoke
  exposure](https://doi.org/10.1021/acs.est.6b06200). *Environ Sci Technol* 2017;51(12):6674–6682. Combines smoke
  exposure with county vulnerability; the triple-burden flag here follows the same idea with asthma prevalence and SVI.

## Reproduce

Windows, Python 3.13 (there is no `make`; `run.py` runs each stage):

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python run.py ingest       # downloads every source into data/raw (stops on any failed URL)
.venv/Scripts/python run.py transform
.venv/Scripts/python run.py validate     # writes reports/coverage_report.csv
.venv/Scripts/python run.py daily        # daily PM2.5 for every county-day + held-out-monitor experiment
.venv/Scripts/python run.py features     # data/processed/analysis.parquet (columns: docs/data_dictionary.md)
.venv/Scripts/python run.py analysis     # reports/*.csv and reports/figures/*.png
.venv/Scripts/python run.py agent-eval   # needs a DEEPSEEK_API_KEY environment variable
.venv/Scripts/python run.py site         # site/json/*.json for the static site
.venv/Scripts/python run.py summary      # site/summary.pdf (prints with Microsoft Edge)
```

On macOS or Linux, use `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt` and
`.venv/bin/python run.py <stage>`. For the `summary` stage, set `site.edge` in config.yaml to a local Edge or Chrome.

Every threshold, year and path is in [config.yaml](config.yaml). Checks: `.venv/Scripts/ruff check .` and
`.venv/Scripts/python -m pytest -q` (tests use small synthetic tables, no downloads). To preview the site:
`py -m http.server -d site`, then open http://localhost:8000.

## Project structure

```
config.yaml          every threshold, year, path and source URL
run.py               one command per stage
src/
  ingest/            download raw sources (M2)
  transform/         clean each source onto the county spine (M1, M2)
  validate/          schema, range and coverage checks; HMS drawing diagnostic (M3)
  models/            daily PM2.5 gap-fill, conformal intervals, season-mean check (M5)
  features/          county-year panel and analysis table, data dictionary (M4)
  core/equity.py     concentration index, curves, cluster bootstrap (M7)
  analysis/          plume validation, burden, equity, flags, figures, PLACES sensitivity (M5, M6, M10)
  agent/             alert agent and its evaluation (M11, M12)
  site/              JSON export for the static site and the one-page PDF (M14)
site/                the static site (HTML, CSS, JavaScript; data in site/json)
tests/               pytest, synthetic data only
reports/figures/     committed figures from the real data
docs/                data dictionary
```

## Modules

The toolkit is built from reusable modules; [PLAN.md](PLAN.md) section 3 describes each one's contract and the
other projects it could serve.

| ID | Module | Files |
|---|---|---|
| M1 | Geo spine: counties, FIPS, population-weighted centroids, Connecticut planning regions | `src/transform/counties.py`, `population.py`, `src/common.py` |
| M2 | Source adapters: HMS smoke, AirData PM2.5, PLACES, SVI | `src/ingest/download.py`, `src/transform/*.py` |
| M3 | Validation | `src/validate/` |
| M4 | Feature store and data dictionary | `src/features/build_table.py` |
| M5 | Exposure gap-fill, conformal intervals, plume validation | `src/models/`, `src/analysis/plume_validation.py` |
| M6 | Population at risk and burden | `src/analysis/burden.py` |
| M7 | Equity metrics | `src/core/equity.py` |
| M10 | Triple-burden and newly exposed flags | `src/analysis/burden.py` |
| M11 | AI agent | `src/agent/agent.py` |
| M12 | Evaluation harness | `src/agent/eval_alerts.py` |
| M14 | Site and report | `src/site/`, `site/` |

M8 (association models), M9 (forecasting) and M13 (human feedback kit) are planned for later projects. M8 is left
out of this one on purpose, because the study is descriptive.

## Data sources and licenses

All inputs are US federal government data, which are in the public domain. Raw files are downloaded by the pipeline
and are not stored in this repo.

| Source | Publisher |
|---|---|
| Hazard Mapping System (HMS) smoke polygons | NOAA NESDIS |
| AirData daily PM2.5 (parameter 88101) | US EPA |
| Daily county PM2.5 from the EPA Downscaler, 2018–2022 (cross-check only) | CDC Environmental Public Health Tracking / US EPA |
| PLACES county estimates, 2024 release | CDC |
| Social Vulnerability Index 2022 | CDC/ATSDR |
| 2020 tract centers of population; cartographic boundary files | US Census Bureau |

PLACES 2024 release, based on 2022 BRFSS, used because the 2025 release lacks 2023-based estimates for Kentucky and
Pennsylvania; prevalence counts people at risk, and a sensitivity check with the 2025 release is in
reports/places_sensitivity.csv.

Please cite the original sources when using derived outputs. CDC/ATSDR asks that SVI be cited as described on its
download page.

## License

Code: [MIT](LICENSE).

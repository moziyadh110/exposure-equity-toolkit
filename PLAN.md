# Public Health Data Toolkit — Modular Project Plan

**Idea:** build one reusable toolkit of modules instead of one-off projects. Every project is the same pattern:

> **places × time** + **exposures** + **people at risk** + **outcomes** → **analysis** → **AI agent** → **evaluation** → **human feedback**

The first project ("Who breathed the 2023 smoke?") takes about 1.5 days. Each later project for a different professor reuses most modules and only adds new data adapters and a project config, so it takes about half a day.

**Contents**
1. Design principles
2. Architecture
3. Module catalog (M1–M14)
4. Project spec: how a new project is defined
5. Recipes for other professors' research
6. Repo layout and how to add a module
7. Design guardrails checklist (run for every new project)
8. Instance 1: Who breathed the 2023 smoke?
9. Schedule, and day 2+
10. Pitching the toolkit in emails
11. Related work (Instance 1)

---

## 1. Design principles

1. **One spine.** Every table joins on a place key and a time key. Default: county `GEOID` (5-digit string) × `period` (year, month, week or day). Other spines: census tract, ZIP (ZCTA), sewershed, or **person × day** for individual studies.
2. **Adapters, not scripts.** Each dataset gets one adapter that downloads it and returns a clean table in a standard shape (section 6.2). Analyses never read raw files.
3. **Contracts.** Each module states what it takes in and puts out. A module that respects its contract can be swapped without touching others.
4. **Config, not code.** A project is a YAML spec: which geography, period, exposures, populations, outcomes, analyses and agent audiences. No thresholds or paths in code.
5. **Validation at every hand-off.** Schema, range and coverage checks run between layers.
6. **Honest by default.** A guardrails checklist (section 7) runs before analysis, and the agent's evaluation blocks unsupported numbers and causal claims.
7. **Readable over clever.** Professors read the repo. Short functions, docstrings, logged row counts.

---

## 2. Architecture

```
 SOURCES     NOAA · EPA · CDC PLACES · ATSDR SVI · Census · CMS · CDC WONDER · NWSS · your lab's data
                │
 M2 ADAPTERS    one per dataset: download → clean → standard table (GEOID, period, values, metadata)
                │
 M3 VALIDATE    schema, range and coverage checks at every hand-off
                │
 M1 SPINE ──►  M4 FEATURE STORE   DuckDB join on (place, period) → wide analysis table + data dictionary
                │
 ANALYSIS     M5 exposure gap-fill · M6 burden · M7 equity · M8 association/prediction
              M9 time series · M10 hotspots/clusters
                │
 SERVE        M11 AI agent (tools over the feature store) · M14 app + report
                │
 EVALUATE     M12 automatic checks (faithfulness, readability, banned claims, Q&A accuracy)
                │
 HUMANS       M13 feedback kit (protocol, codebook, LLM-assisted coding, kappa)
```

---

## 3. Module catalog

Status: **Built** = in the starter kit and tested on synthetic data. **Planned** = described here; build when a recipe needs it.

| ID | Module | What it does | Input → Output contract | Reusable for | Status / file |
|---|---|---|---|---|---|
| **M1** | Geo spine | Boundaries, FIPS handling, equal-area projection, centroids, **population-weighted centroids and tract population points**, crosswalks (e.g. Connecticut planning regions) | config geography → `GEOID, name, state, lat, lon, pop_lat, pop_lon, geometry` | Every place-based project; population weighting for any exposure polygon (smoke, flood zones, heat islands) | Built: `src/transform/counties.py`, `src/transform/population.py`, `src/common.py` |
| **M2** | Source adapters | Download + clean one dataset into the standard table | URL/file → `GEOID, period, <value columns>` + metadata | Any new dataset | Built: smoke (HMS), PM2.5 (AirData), PLACES, SVI. Planned: heat, Medicare, WONDER, NWSS, ACS |
| **M3** | Validation | Schema, range, uniqueness and cross-table coverage checks | any table → pass/fail + `coverage_report.csv` | Every project | Built: `src/validate/checks.py` |
| **M4** | Feature store | Join adapters on the spine; add baseline/comparison periods; write a data dictionary | adapter tables → `processed/<project>_analysis.parquet` | Every project | Built: `src/features/build_table.py` |
| **M5** | Exposure gap-fill | Turn point monitors into area estimates, **annual and daily** (nearest, IDW, XGBoost with same-day neighbour features); held-out-site experiment, random vs spatial CV; conformal intervals; validation of a proxy (satellite plumes) against monitors | sites (lat, lon, date, value) + covariates → area-day estimate ± interval | PM2.5, ozone, temperature stations, water quality sites, wastewater sites | Built: `src/models/daily_exposure.py` (with spatial CV and conformal intervals), `src/models/exposure_model.py`, `src/analysis/plume_validation.py` |
| **M6** | Population at risk & burden | People × exposure (e.g. adults with asthma × smoke days); totals by region and period; comparison with baseline | prevalence %, population, exposure → counts, person-days, ratios | Smoke, heat, flood, distance to care, any exposure | Built (smoke-specific): `src/analysis/burden.py` |
| **M7** | Equity metrics | Weighted means by quintile, concentration index, concentration curves, cluster bootstrap CIs | exposure, population weight, ranking variable → indices + CIs | Any "who bears it?" question | Built: `src/core/equity.py` |
| **M8** | Association & prediction | Regression with fixed effects and clustered SEs; XGBoost with spatial CV; SHAP; optional causal forest | analysis table + outcome → coefficients, CV scores, explanations | Outcomes that fit the design (section 7), e.g. Medicare ER rates, overdose rates | Planned (an earlier version was removed from Instance 1 on purpose) |
| **M9** | Time series & forecasting | Rolling-origin evaluation; seasonal-naive, gradient boosting with lags, small LSTM | (place, date, value) → forecasts + error table | Wastewater, syndromic ED counts, daily diaries | Planned |
| **M10** | Hotspots & clusters | Multi-criteria screening lists (e.g. triple burden); **change flags** (e.g. newly exposed: low baseline, high now); k-means risk profiles | analysis table → flagged places, cluster labels, maps | Outreach targeting, preparedness, any atlas | Built (triple-burden and newly-exposed in `burden.py`); clustering planned |
| **M11** | AI agent layer | Tool-calling agent: `get_profile(place)` over the feature store; optional read-only SQL tool; audience-specific output templates | feature store + field list + audiences → text | Alerts, briefs, Q&A over any atlas | Built: `src/agent/agent.py` (smoke fields) |
| **M12** | Evaluation harness | Numeric faithfulness, readability, format, banned phrases (e.g. causal claims); exact-match Q&A tests | agent outputs + tool outputs → pass rates CSV | Any LLM output | Built: `src/agent/eval_alerts.py` |
| **M13** | Human feedback kit | Protocol, codebook, human + LLM coding, Cohen's kappa, prompt revision log | responses → codes, agreement, changes | Any tool or message testing | Planned |
| **M14** | Site & report | Static site on GitHub Pages (county search, animated map and charts, recorded agent alerts), figure set, one-page summary | feature store + agent → `site/json/*.json`, figures, `site/summary.pdf` | Every project | Built: `src/site/export.py`, `src/site/summary.py`, `site/` |

---

## 4. Project spec: how a new project is defined

A project is one YAML file. Today the kit's `config.yaml` is the Instance 1 spec. When you add a second project, move it to `projects/smoke_2023.yaml` and add `projects/<new>.yaml` (see section 6.1).

```yaml
project: smoke_2023
question: >
  During the record 2023 smoke season, how much smoke fell on counties with the highest
  asthma/COPD burden and social vulnerability, compared with 2018–2022?
spine: {geography: county, scope: contiguous_us, period: year, year: 2023, baseline: [2018, 2022]}
adapters: [hms_smoke, airdata_pm25, tract_population, places, svi]   # M2
exposures:                                                  # what people are exposed to
  primary: smoke_pm_days                 # unhealthy smoke days: plume over most residents AND PM2.5 >= AQI 101
  sensitivity: [smoke_days_medium_plus, smoke_days_medium_plus_area, smoke_pm_days_possible]
populations:                                                # who is at risk (M6)
  asthma_adults: {count: adults, prevalence: asthma_crude}
  copd_adults:   {count: adults, prevalence: copd_crude}
rank_by: svi_overall                                        # equity ranking (M7)
outcomes: []                                                # none: descriptive design (section 7)
analyses: [daily_exposure, plume_validation, burden, equity, hotspots, newly_exposed]  # M5, M6, M7, M10
agent:                                                      # M11
  fields: [smoke_pm_days, smoke_pm_days_base, asthma_adults, svi_overall, newly_exposed]
  audiences: [pregnant people, outdoor workers, older adults]
  banned_claims: [causal]
evaluation: {faithfulness: true, max_grade: 8, n_places: 30}  # M12
```

---

## 5. Recipes for other professors' research

Each recipe reuses the core modules (M1, M3, M4, M7, M11–M14) and lists only what's new. Check each against section 7 before building.

| # | Project idea | New adapters | Main modules | Design notes | Faculty fit |
|---|---|---|---|---|---|
| R1 | **Who breathed the 2023 smoke?** (Instance 1) | HMS smoke, AirData PM2.5, PLACES, SVI | M5, M6, M7, M10 | Descriptive burden; prevalence counts people at risk | Stowell, Sapkota, Wilson, Pin Wang, Min Qi Wang |
| R2 | **Extreme heat and older adults / outdoor workers** | NOAA nClimGrid-Daily county temperatures | M6, M7, M10 | Burden = adults 65+ × days ≥ 90 °F; rank by SVI; compare with a baseline decade | Stowell, Sapkota, Roberts |
| R3 | **Medicare hospital use and exposure or access** | CMS Medicare Geographic Variation (county) | M8, M7 | ER visits and admissions per 1,000 are real utilization rates, so association models are reasonable (still ecological) | Chen, Thomas, Yue, Apathy |
| R4 | **Overdose deaths and treatment access** | CDC WONDER mortality (overdose codes) | M8, M10, M7 | Counts 1–9 suppressed: use multi-year pooling or larger areas; report suppression | Triplett, Arria, Mauri |
| R5 | **Birth outcomes and environmental exposure** | CDC WONDER natality | M5, M8 | County detail only for counties ≥ 100,000 people: analyze that subset and say so | Thoma, Steenland, Gourevitch, Stowell |
| R6 | **Wastewater early warning** | CDC NWSS (Maryland sewersheds) | M9, M11, M12 | Spine = sewershed × week; rolling-origin forecast evaluation; agent writes weekly briefs | Milton, Coleman, Amato |
| R7 | **Health equity atlas** | Census ACS (tract race/ethnicity → county segregation index) | M7, M10, M8 | Equity metrics on many outcomes; correct for multiple testing | Alcalá, Marsh, Thomas, Wilson |
| R8 | **Evaluating AI health messages** | None (reuse any feature store) | M11, M12, M13 | The research question is the agent itself: accuracy, readability, user understanding | Saperstein, Apathy, Kalan |
| R9 | **Daily-diary / EMA prediction** (individual data) | The lab's own data (with permission) | M3, M9, M8, M12 | Spine = person × day; split by person, not by row; privacy rules apply | Mereish, Triplett |

**Reuse estimate:** after Instance 1, R2 and R8 need about half a day each (one adapter or none). R3, R4, R5 and R7 need one adapter plus M8. R6 and R9 need M9 and a different spine, so plan a full day.

---

## 6. Repo layout and how to add a module

### 6.1 Target layout

```
toolkit/
├── projects/                 # one YAML spec per project (section 4)
│   ├── smoke_2023.yaml
│   └── heat_2023.yaml
├── src/
│   ├── core/                 # shared, project-agnostic
│   │   ├── geo.py            # M1 spine, FIPS, crosswalks
│   │   ├── validate.py       # M3
│   │   ├── store.py          # M4 feature store
│   │   ├── spatial.py        # M5 helpers (IDW, spatial CV groups)
│   │   ├── conformal.py      # M5 intervals
│   │   ├── equity.py         # M7  ← already here
│   │   └── evaluate.py       # M12 checks
│   ├── adapters/             # M2, one file per dataset: hms_smoke.py, airdata_pm25.py, places.py, svi.py, nclimgrid.py ...
│   ├── analysis/             # M5–M10 modules that read a project spec
│   ├── agent/                # M11 agent + templates
│   └── site/                 # M14 export for the static site (site/)
├── qualitative/              # M13
├── tests/
└── Makefile                  # make all PROJECT=smoke_2023
```

**Current kit vs target:** the kit is Instance 1 laid out by pipeline stage (`ingest/`, `transform/`, `models/`, `analysis/`), with `src/core/equity.py` already split out. Refactor into the target layout **when you start the second project**, not before; one working project beats a perfect framework.

### 6.2 Adapter contract

Every adapter is a small module with the same three functions:

```python
NAME = "nclimgrid_heat"
SPINE = ("county", "year")                    # place and period it returns

def download(cfg) -> None:
    """Fetch raw files into data/raw/<NAME>/. Skip files that already exist."""

def transform(cfg) -> pd.DataFrame:
    """Return one row per (GEOID, period) with documented value columns."""

SCHEMA = pa.DataFrameSchema({                 # used by M3
    "GEOID": pa.Column(str, pa.Check.str_matches(r"^\d{5}$")),
    "period": pa.Column(int),
    "hot_days_90f": pa.Column(int, pa.Check.in_range(0, 366)),
})
```

### 6.3 Adding a new project in 5 steps

1. **Run the guardrails checklist** (section 7) on the question. Rewrite the question if any item fails.
2. **Write the adapters** you don't have yet (section 6.2), plus a test with one known value.
3. **Write `projects/<name>.yaml`** (section 4).
4. **Run** `make all PROJECT=<name>`. Check the coverage report and sanity checks.
5. **Point the agent** at the new fields and audiences, run M12 evaluation, then do a small M13 feedback round.

---

## 7. Design guardrails checklist (run for every new project)

| Check | Question to ask | If it fails |
|---|---|---|
| Already answered? | Has a study with better data (daily, individual) answered this? | Reframe to what's new (period, place, equity, tool) |
| Outcome timing | Can this exposure period plausibly change this outcome? (A smoke season can't change asthma *prevalence*.) | Use the outcome as "people at risk," or find an acute outcome |
| Modeled outcome | Is the outcome itself a model estimate (e.g. PLACES)? | Don't regress it on its own model inputs; state the uncertainty |
| Overlap | Do the outcome and the modifier share inputs (e.g. PLACES and SVI both use poverty)? | Avoid interaction claims; describe instead |
| Suppression & coverage | Are small counts suppressed or areas missing (WONDER, natality)? | Pool years, use larger areas, analyze the covered subset and say so |
| Ecological | Are you assigning area values to individuals? | Say "counties with…", never "people who…" |
| Spatial leakage | Does validation use random splits on spatial data? | Use spatial block CV (M5) |
| Language | Does any output imply causation? | Add the phrase to M12's banned claims |
| Data rules | Any data-use agreement, IRB or privacy issue? | Stop and ask the professor before building |

---

## 8. Instance 1: Who breathed the 2023 smoke?

**Question:** During the record 2023 wildfire smoke season, how much **unhealthy smoke** fell on counties with the highest asthma/COPD burden and social vulnerability, and how did that differ from 2018–2022? Which counties were **newly exposed**? Can an AI agent turn county results into accurate, audience-specific alerts?

**Why this framing (guardrails in action):** the health effects of the 2023 smoke are already documented with daily ED data (section 11). PLACES prevalence is chronic and model-based, and shares inputs with SVI, so it counts **people at risk** rather than serving as an outcome.

**Headline measure:** *asthma smoke-days* = adults with asthma × **unhealthy smoke days**, where an unhealthy smoke day = a plume over most of the county's residents **and** daily PM2.5 ≥ 35.5 µg/m³ (AQI 101, "Unhealthy for Sensitive Groups"), May–September.

### 8.1 Data (M2 adapters)

| Dataset | Use | Access |
|---|---|---|
| NOAA HMS smoke polygons, 2023 + 2018–2022 | Daily plume coverage per county | `https://satepsanone.nesdis.noaa.gov/pub/FIRE/web/HMS/Smoke_Polygons/Shapefile/YYYY/MM/hms_smokeYYYYMMDD.zip` |
| Census 2020 tract centers of population | Population-weighted plume coverage; where each county's PM2.5 is predicted | `https://www2.census.gov/geo/docs/reference/cenpop2020/tract/CenPop2020_Mean_TR.txt` |
| EPA AirData daily PM2.5 (88101), 2023 + 2018–2022 | Monitor site-days for the daily model and plume validation | AirData pre-generated files, `daily_88101_YYYY.zip` |
| CDC PLACES county, 2024 release (2022 BRFSS) | Asthma, COPD: crude (counts) and age-adjusted (comparisons) | data.cdc.gov `fu4u-a9bh`. The 2025 release (`swc5-untb`) lacks 2023-based estimates for KY and PA; used only as a sensitivity check |
| CDC/ATSDR SVI 2022 county | Vulnerability ranks; adults = total − under 18; % aged 65+ | ATSDR SVI download page |
| Census `cb_2023_us_county_500k` | Spine (same boundaries for all years) | Census cartographic boundary files |

Downloads: 6 years × ~365 small HMS files plus 6 AirData files. Start `make ingest` first.

### 8.2 Exposure: from "smoke overhead" to "unhealthy smoke at ground level"

1. **Population-weighted plume coverage (M1, `transform/smoke_days.py`).** Each day, the share of a county's residents (2020 tract population centroids) under a plume. Smoke day = **≥ 50% of residents** under a plume. A large county with smoke only over empty land no longer counts. Area rule (≥ 25% of land) and centroid rule are kept as sensitivity checks.
2. **Daily PM2.5 for every county-day, May–September (M5, `models/daily_exposure.py`).**
   - Observed where the county has a monitor that day; otherwise gap-filled by XGBoost.
   - Features: same-day IDW and nearest-monitor values (from *other* sites), plume coverage that day, location, day of year, population density.
   - Predicted at each county's **population-weighted** centroid.
   - **Held-out-monitor experiment:** nearest vs IDW vs XGBoost, random vs spatial CV. Reports RMSE plus how many days ≥ 35.5 µg/m³ each method catches.
   - 90% split-conformal intervals from spatial out-of-fold residuals, with a separate width for each year and predicted-PM2.5 bin (< 12, 12–20, 20–35.5, 35.5–55, ≥ 55 µg/m³). One width per year covered only 4–21% of unhealthy days, because smoke-day errors are far larger than clean-day errors. `smoke_pm_days_possible` counts days where the upper bound crosses the threshold.
3. **Unhealthy smoke days** = plume over most residents (any density) **and** PM2.5 ≥ 35.5 µg/m³. Computed for 2023 and every baseline year.
4. **Plume validation (`analysis/plume_validation.py`).** At monitored counties, PM2.5 distribution by plume level (none, light, medium, heavy), plus agreement between "plume overhead" and "PM2.5 ≥ 35.5": sensitivity, precision, specificity, by year and region. This shows how often plumes are aloft, and why step 2 matters.
5. **Annual PM2.5 model (`models/exposure_model.py`)** stays as a simpler check and a sensitivity exposure.

### 8.3 Burden, equity and change (M6, M7, M10 — `analysis/burden.py`)

- **Burden:** asthma and COPD smoke-days by region and US total, 2023 vs baseline.
- **Equity:**
  - unhealthy smoke days per adult with asthma by SVI quintile (state-cluster bootstrap CIs)
  - concentration index 2023 vs baseline with CI, and concentration curves
  - sensitivity across exposure definitions (unhealthy smoke days, possible days, plume days under the population, area and centroid rules, PM2.5 days, annual PM2.5) and populations (asthma, COPD, all adults)
- **Triple-burden counties:** top 10% unhealthy smoke days + top 25% asthma (age-adjusted) + SVI ≥ 0.75.
- **Newly exposed counties:** bottom half of baseline unhealthy smoke days **and** top quarter in 2023. These are places with little experience of smoke, where alerts may matter most. Outputs: list, map, and adults with asthma living there, by region.
- **Deep learning?** Not needed: ~3,100 counties, tabular, mostly descriptive. Gradient boosting handles the daily gap-filling. DL fits better in R6 (wastewater forecasting).

### 8.4 Agent and evaluation (M11, M12, M13)

- Tool returns:
  - 2023 vs baseline unhealthy smoke days, plume days, ratio, percentile
  - PM2.5 (and whether it's estimated)
  - % and number of adults with asthma, % COPD, % aged 65+
  - SVI percentile, newly-exposed flag, triple-burden flag
- Format: HEADLINE / WHAT WE KNOW / WHAT YOU CAN DO / LIVE INFO (AirNow.gov).
- Rules:
  - grade 8 reading level or lower
  - names the data year and season
  - explains "unhealthy smoke day" in plain words
  - flags newly exposed counties as possibly less prepared
  - no medical advice
  - never says smoke caused asthma rates
- Evaluation on 30 counties × 3 audiences = 90 alerts: faithfulness, readability, format, no causal claims.
- Feedback: 3–5 readers; codebook includes CAUSAL; kappa between human and LLM coding.

### 8.5 Deliverables and limitations

- **Figures:**
  - 2023 unhealthy-smoke-days map and 2023-minus-baseline map
  - monitor PM2.5 by plume level (plume validation)
  - daily held-out-monitor experiment
  - SVI quintile chart and concentration curves
  - triple-burden and newly-exposed maps
- **Headline numbers:**
  - share of plume days that actually had unhealthy ground-level PM2.5
  - US asthma smoke-days, 2023 vs baseline
  - concentration index with CI
  - triple-burden and newly-exposed counts (and adults with asthma living there)
  - alert pass rates
- **Limitations:**
  - **Descriptive, not causal; ecological.**
  - **PLACES uncertainty** isn't carried into the counts.
  - **PLACES prevalence is from 2022 BRFSS,** one year before the smoke season (see the release sensitivity check).
  - **The gap-filled daily PM2.5** is least certain in rural areas and on days with few monitors (days with fewer than 20 reporting monitors are skipped). Intervals are shown, and `smoke_pm_days_possible` gives an upper bound.
  - **2020 tract populations** are used for all years.
  - **Plume density is analyst-drawn,** and any density counts toward an unhealthy smoke day only when PM2.5 confirms it.
  - **Season is May–September only,** and the baseline is one 5-year window.
  - **Adults only.**

## 9. Schedule, and day 2+

**Instance 1: about 1.5 days (about 13 hours)**

| Time | Block | Modules |
|---|---|---|
| Day 1, 0:00–0:30 | Env, config; start downloads (HMS + AirData for 6 years, tract centroids) | M2 |
| 0:30–2:30 | Transforms: PLACES, SVI, tract population, population-weighted smoke days (6 years), PM2.5 site-days | M1, M2 |
| 2:30–3:00 | Validation | M3 |
| 3:00–5:30 | Daily PM2.5 model + held-out-monitor experiment; unhealthy smoke days for all years | M5 |
| 5:30–6:30 | Plume validation; feature table; annual PM2.5 check | M5, M4 |
| 6:30–8:00 | Burden, equity, triple-burden, newly exposed, maps | M6, M7, M10 |
| Day 2, 0:00–1:30 | Agent, evaluation, app | M11, M12, M14 |
| 1:30–2:30 | Feedback + coding | M13 |
| 2:30–4:30 | README, figures, one-pager, demo | M14 |

**If time runs short:**
- use fewer baseline years
- set `daily_months` to June–August
- skip the site's alert replay and record the agent running in a terminal
- as a last resort, set `burden.exposure: smoke_days_medium_plus` and skip the daily model (you lose improvement #1)

**Day 2+ (each new recipe):**
1. Run the guardrails checklist (15 minutes).
2. Write adapters (1–2 hours).
3. Write the YAML spec.
4. Rerun the shared modules.
5. Retarget the agent and evaluation.
6. Write a short README section.

A good second project is **R2 (heat)**, which reuses the population weighting and newly-exposed logic directly, or **R8 (AI message evaluation)**: they show reuse with the least new code. Do the refactor into the target layout (section 6.1) at that point.

---

## 10. Pitching the toolkit in emails

- **Lead with the module that matches their work,** not the whole toolkit. Use the recipe table (section 5) to pick it.
- **Template:** "I built a reusable county-level public health data toolkit: standard data adapters, a validated feature store, spatial exposure modeling with held-out-site validation, equity metrics, and an LLM agent whose outputs are automatically checked for accuracy. The first project measures who was exposed to the record 2023 wildfire smoke. The same modules could support [recipe for their area, e.g. your work on X]. Repo: [link]."
- **For Stowell:** mention her Environmental Research Letters study projecting smoke-related asthma visits in the Western US. Instance 1 is a present-day, national exposure counterpart.
- **Offer something specific:** "I could adapt the pipeline to [their dataset] in a week." That turns a portfolio into an RA task.

---

## 11. Related work (Instance 1)

**Health effects of the 2023 smoke (daily ED data):**
- McArdle CE et al. *MMWR* 2023;72(34). US asthma ED visits 17% above expected on 19 smoke days.
- Meek HC et al. Notes from the Field, New York, June 2023. *MMWR* 2023;72(34).
- Canadian wildfire smoke and asthma syndrome ED visits in New York City. *JAMA* 2023;330(14):1385–1387.
- Impact of the 2023 wildfire smoke episodes in Ontario on asthma and other outcomes. *CMAJ* 2025;197(17):E465–E477.

**Smoke, vulnerability and equity:**
- Social vulnerability in US communities affected by wildfire smoke, 2011–2021. *AJPH* 2023.
- Rappold AG et al. Community vulnerability to health impacts of wildland fire smoke. *Environ Sci Technol* 2017.
- Awareness of wildfire smoke among US adults with and without asthma. *J Asthma* 2025;62(8).

**Exposure modeling:**
- Childs ML et al. Daily wildfire smoke PM2.5 for the contiguous US, 2006–2020. *Environ Sci Technol* 2022.

**UMD faculty:**
- Stowell JD et al. Asthma exacerbation due to climate change-induced wildfire smoke in the Western US. *Environ Res Lett* 2022.

**LLM agents and air quality:**
- Instructor–Worker multi-agent LLM system for air-quality health recommendations during the January 2025 Los Angeles wildfires. arXiv:2503.00566.

**Data methods:**
- CDC PLACES methodology (multilevel regression and poststratification). cdc.gov/places/methodology.

**Future work:** acute effects using daily ED or hospitalization data from a state health department, built on M5 and M9.

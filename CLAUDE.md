# CLAUDE.md

Design: [PLAN.md](PLAN.md). Instance 1 = "Who breathed the 2023 smoke?" (PLAN.md section 8).

## Rules
- Descriptive exposure-burden study. Never regress asthma/COPD prevalence on smoke; never word results as causal.
- Thresholds, years and paths go in `config.yaml`, not code.
- If the real data doesn't fit the plan, explain the problem and propose a fix before changing the design.
- Short, readable functions; log row counts. Professors read this repo.
- Never commit `data/`, `*.parquet`, `reports/*.csv`, `.env` or keys. Small PNGs in `reports/figures/` from real data are committed.
- Conventional Commits, small and logical, no Co-Authored-By lines. Run `ruff check .` and `pytest` before every commit.
- One branch + PR per stage; merge after review; update CHANGELOG.md on merge.

## Environment (Windows, no `make`)
- `py -3.13 -m venv .venv`, then `.venv/Scripts/python -m pip install -r requirements.txt`
- Checks: `.venv/Scripts/ruff check .` and `.venv/Scripts/python -m pytest -q`
- Pipeline: `.venv/Scripts/python run.py <stage>` (`ingest`, `transform`, `validate`, `daily`, `features`, `analysis`, `agent-eval`, `site`, `summary`); outputs in `data/interim/` and `data/processed/` (analysis table: `analysis.parquet`, columns in docs/data_dictionary.md)
- PLACES: 2024 release (`fu4u-a9bh`, 2022 BRFSS) for the main analysis; 2025 release only for `src/analysis/places_sensitivity.py` (no KY/PA asthma/COPD)

## Data notes
- HMS drew far fewer, much larger light polygons from 2021: never compare plume-only day counts across years on their
  own; use the PM2.5-confirmed unhealthy smoke day (reports/hms_drawing_by_year.csv).
- Connecticut: every county table uses planning regions 09110-09190; tracts and AirData sites are reassigned by location.

- Daily PM2.5: XGBoost ties IDW on RMSE under spatial CV but catches more unhealthy days; say so, don't oversell.
  Conformal widths vary by year x predicted-PM2.5 bin (one width per year missed most unhealthy days).

- Equity result: 2023 unhealthy smoke fell more on less vulnerable counties (concentration index about -0.20,
  Midwest/Northeast). Report it as found; it is a description of where smoke went, not of who is harmed.

## Stage checklist
Each stage: run it, report row counts and key numbers, fix problems, commit, stop for review.

1. [x] Environment
2. [x] Ingest: HMS smoke (2018–2023), AirData daily 88101, tract centroids, PLACES, SVI, county boundaries. Report missing HMS days per year. Stop on any failed URL.
3. [x] Transform: places, svi, population, smoke_days (all years), pm25 (all years)
4. [x] Validate: checks + coverage report; decide Connecticut (planning regions vs old counties)
5. [x] Daily exposure: held-out-monitor experiment, conformal widths, share of county-days gap-filled per year
6. [x] Features + annual model
7. [x] Analysis: plume validation, burden, equity, triple-burden, newly exposed. Sanity: MD and NY have unhealthy smoke days in June 2023
8. [ ] Agent: eval pass rates + 3 example alerts (DeepSeek; needs DEEPSEEK_API_KEY in the environment)
9. [x] Site: static page in `site/` (GitHub Pages), data from `run.py site`; preview with `py -m http.server -d site`
10. [x] README results, limitations, reproduce, structure, modules table
11. [x] Release v0.1.0 (agent pass rates to follow in a patch release)

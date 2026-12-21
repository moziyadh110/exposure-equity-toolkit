# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed
- README and site section 03 say that each region's own concentration index is a separate measure from the
  within-region part of the national split, and the two don't add up.

## [0.1.2] - 2026-12-20

### Added
- Regional equity (`reports/equity_by_region.csv`): the concentration index within each Census region, and the national
  index split exactly into between-region and within-region parts, with state-cluster bootstrap CIs. About 70% of
  the 2023 index (−0.14 of −0.20) is between regions; within regions it ranges from 0.03 (Northeast) to −0.33 (South).
- README: Related work section with six studies, and how to reproduce on macOS or Linux.

### Changed
- Alert evaluation adds three checks: a unit on every PM2.5 value, no "0.0", and a mention of the county's
  triple-burden or newly-exposed flag. The prompt asks for all three; rerun on DeepSeek V4 Pro: 90 of 90 alerts
  passed every check (median grade 5.6), up from 8 of 90 for the old alerts under the new checks.
- README and site section 03 report the within-region concentration index for all four Census regions,
  each with its 95% CI (the West was missing).
- One-page PDF adds the between/within-region split of the equity index and lists every alert check
  (PM2.5 units, plain zeros, the county's flags).
- Site, figures and one-page PDF use one "ember and slate" palette: ember for 2023 smoke, slate blue for the
  2018–2022 baseline, on warm paper. All data colors pass colorblind-safety checks in light and dark.

### Fixed
- Site reads correctly without JavaScript: `run.py site` writes the real numbers into `index.html`, and the scroll
  reveal only hides blocks once the script has loaded.
- Site layout: tighter, consistent spacing, smaller headings and a simpler hero; the alert replay no longer runs
  off phone screens.
- Site theme: the page follows a change in the system's light/dark setting even after the theme button was used,
  and zero-day counties are darker in light mode so the maps' outline and state borders show.
- County search suggests at most 8 counties as you type, instead of opening a list of all 3,109 counties.
- Related work: the Meek 2023 citation gives its pages, 933–935, like the McArdle entry.

## [0.1.1] - 2026-12-20

### Added
- PM2.5 cross-check (`src/analysis/pm25_crosscheck.py`, run in the analysis stage): daily county PM2.5 compared with
  EPA's Downscaler from CDC Tracking for 2018–2022 season days (`reports/pm25_crosscheck.csv`). On county-days without
  a monitor, r = 0.88 and RMSE 3.0 µg/m³; 83% of the Downscaler's unhealthy days are also unhealthy in ours.

### Changed
- The alert agent runs on DeepSeek V4 Pro through its OpenAI-format API instead of Claude Opus 5.5
  (key from `DEEPSEEK_API_KEY`). The tool, prompt and evaluation are unchanged; the `openai` package replaces
  `anthropic`.
- Agent evaluation run on DeepSeek V4 Pro: 90 of 90 alerts passed every check (median grade 5.5). The site's alerts
  section and the one-page summary now show these results.

## [0.1.0] - 2026-12-20

### Added
- Repo setup: .gitignore, MIT license, README with data sources note, ruff/pytest config, CI workflow.
- Environment: pinned core requirements, `config.yaml` project spec, `src/common.py` (config, paths, FIPS helper) with tests.
- CLAUDE.md with project rules and stage checklist.
- Ingest stage (`run.py ingest`): HMS smoke polygons May–September 2018–2023 (918/918 days), AirData daily PM2.5,
  2020 tract centroids, 2023 county boundaries, SVI 2022, PLACES 2024 and 2025 county releases.
- `drop_excluded_states` helper for the contiguous-US scope; PLACES adapter.
- PLACES release sensitivity check (`src/analysis/places_sensitivity.py`).
- Transform stage (`run.py transform`): 2023 county spine with population-weighted centroids, 2020 tract
  population points (Connecticut tracts reassigned to planning regions by location), SVI 2022, AirData PM2.5
  site-days, and daily population-weighted HMS plume coverage per county (2,854,062 county-days).
- Validate stage (`run.py validate`): 53 schema, range and coverage checks (`reports/coverage_report.csv`) and an
  HMS drawing-by-year diagnostic (`reports/hms_drawing_by_year.csv`).
- Daily exposure stage (`run.py daily`): PM2.5 for all 2,854,062 county-days (observed or XGBoost gap-filled,
  83-85% gap-filled), held-out-monitor experiment (nearest/IDW/XGBoost x random/spatial CV), and 90% conformal
  intervals with widths by year and predicted-PM2.5 bin.
- Features stage (`run.py features`): season-mean PM2.5 check model (IDW of site season means), county-year panel
  with every exposure definition (18,654 rows), one-row-per-county analysis table (3,109 x 40) and a generated
  data dictionary (`docs/data_dictionary.md`).
- Analysis stage (`run.py analysis`): plume validation against monitors, burden by region, SVI quintiles and
  concentration indices with state-cluster bootstrap CIs, triple-burden and newly exposed flags, a June 2023
  MD/NY sanity check, the PLACES 2025 headline rerun, and 7 figures in `reports/figures/`.
- Agent (`src/agent/agent.py`): Claude Opus 5.5 writes a county smoke alert for one audience from a
  `get_profile` tool over the analysis table, with server-side refusal fallbacks enabled.
- Alert evaluation (`run.py agent-eval`): 30 counties x 3 audiences, checked for numeric faithfulness, grade 8
  readability, format, required content, and banned causal or medical-advice wording. Each run's tool calls are
  saved so the site can replay them.
- Static site (`site/`, published by GitHub Pages): county search, animated county map, story charts, triple-burden
  and newly exposed map, model checks, and a replay of recorded agent alerts. `run.py site` exports its JSON data.
- One-page research summary (`run.py summary` → `site/summary.pdf`), printed with headless Edge from the same
  numbers as the site, and linked from it.
- README: results with figures, how much to trust the exposure numbers, limitations, how to reproduce, project
  structure and a modules table.

### Changed
- The static site replaces the planned Streamlit app (M14): it needs no server and no API key to view.
- County names use the Census full name ("Baltimore city", "Baltimore County") so alerts are unambiguous.
- Conformal intervals use a separate width per year and predicted-PM2.5 bin instead of one width per year, which
  covered only 4-21% of unhealthy days.
- PLACES uses the 2024 release (2022 BRFSS): the 2025 release has no asthma/COPD estimates for KY and PA.

### Fixed
- PLAN.md module table no longer lists files that do not exist (`spatial.py`, `qualitative/`).
- `config.yaml` is read as UTF-8 on Windows.

[Unreleased]: https://github.com/moziyadh110/exposure-equity-toolkit/compare/v0.1.2...HEAD
[0.1.2]: https://github.com/moziyadh110/exposure-equity-toolkit/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/moziyadh110/exposure-equity-toolkit/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/moziyadh110/exposure-equity-toolkit/releases/tag/v0.1.0

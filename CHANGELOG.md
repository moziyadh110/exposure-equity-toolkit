# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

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

### Changed
- PLACES uses the 2024 release (2022 BRFSS): the 2025 release has no asthma/COPD estimates for KY and PA.

### Fixed
- `config.yaml` is read as UTF-8 on Windows.

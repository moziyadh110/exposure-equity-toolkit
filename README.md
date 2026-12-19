# Exposure Equity Toolkit

A reusable county-level public health data toolkit. Instance 1: **Who breathed the 2023 smoke?** It measures how much
unhealthy wildfire smoke fell on US counties with the highest asthma/COPD burden and social vulnerability in 2023,
compared with 2018–2022. This is a descriptive exposure-burden study, not a causal one.

Design and module catalog: [PLAN.md](PLAN.md).

*Work in progress. Results will be added once the pipeline runs on real data.*

## Data sources and licenses

All inputs are US federal government data, which are in the public domain. Raw files are downloaded by the pipeline
and are not stored in this repo.

| Source | Publisher |
|---|---|
| Hazard Mapping System (HMS) smoke polygons | NOAA NESDIS |
| AirData daily PM2.5 (parameter 88101) | US EPA |
| PLACES county estimates | CDC |
| Social Vulnerability Index 2022 | CDC/ATSDR |
| 2020 tract centers of population; cartographic boundary files | US Census Bureau |

Please cite the original sources when using derived outputs. CDC/ATSDR asks that SVI be cited as described on its
download page.

## License

Code: [MIT](LICENSE).

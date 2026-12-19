"""Transform stage: raw files -> clean tables in data/interim/ (one parquet per table)."""

import logging

import pandas as pd

from src.common import load_config, path
from src.ingest.download import study_years
from src.transform import counties, places, pm25, population, smoke_days, svi

log = logging.getLogger(__name__)


def main(cfg: dict) -> None:
    out = lambda name: path(cfg, "interim", f"{name}.parquet")  # noqa: E731

    cty = counties.load(cfg)
    tracts = population.tracts(cfg, cty)
    cty = cty.merge(population.county_centroids(tracts), on="GEOID", how="left")
    cty.to_parquet(out("counties"))
    tracts.to_parquet(out("tracts"))

    for name, df in [("places", places.load(cfg)), ("svi", svi.load(cfg))]:
        df.to_parquet(out(name))
        log.info("%s: %d counties", name, len(df))

    pd.concat([pm25.load(cfg, y, cty) for y in study_years(cfg)], ignore_index=True).to_parquet(out("pm25_site_day"))
    smoke_days.build(cfg, cty, tracts).to_parquet(out("smoke_county_day"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

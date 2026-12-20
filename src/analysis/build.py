"""Analysis stage: plume validation, burden/equity/flags, PLACES sensitivity, PM2.5 cross-check, figures, headline."""

import logging

import pandas as pd

from src.analysis import burden, figures, places_sensitivity, plume_validation, pm25_crosscheck
from src.common import load_config, path

log = logging.getLogger(__name__)


def main(cfg: dict) -> pd.DataFrame:
    plume = plume_validation.main(cfg)
    head = burden.main(cfg)
    places_sensitivity.main(cfg)
    pm25_crosscheck.main(cfg)
    figures.main(cfg)
    extra = pd.DataFrame({"metric": list(plume), "value": list(plume.values())})
    headline = pd.concat([extra, head], ignore_index=True)
    headline.to_csv(path(cfg, "reports", "headline.csv"), index=False)
    log.info("Headline numbers:\n%s", headline.to_string(index=False))
    return headline


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main(load_config())

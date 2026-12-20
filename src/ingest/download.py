"""M2 ingest: download raw files into data/raw/<source>/.

Files that already exist are skipped, so the stage can be rerun after an interruption.
A missing HMS day (HTTP 404) is recorded and reported; any other failure stops the run.
"""

import calendar
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.common import baseline_years, load_config, path

log = logging.getLogger(__name__)

SESSION = requests.Session()
RETRY = Retry(total=4, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
SESSION.mount("https://", HTTPAdapter(max_retries=RETRY))


def fetch(url: str, dest: Path, params: dict | None = None) -> bool:
    """Download url to dest. Returns False on HTTP 404, True otherwise; raises on other errors."""
    if dest.exists():
        return True
    with SESSION.get(url, params=params, stream=True, timeout=300) as r:
        if r.status_code == 404:
            return False
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return True


def season_dates(year: int, months: list[int]) -> list[date]:
    """Every date in the given months of a year."""
    return [date(year, m, d) for m in months for d in range(1, calendar.monthrange(year, m)[1] + 1)]


def study_years(cfg: dict) -> list[int]:
    return baseline_years(cfg) + [cfg["spine"]["year"]]


def ingest_hms(cfg: dict) -> pd.DataFrame:
    """Daily HMS smoke polygons for the season, all years. Returns one row per missing day."""
    template = cfg["sources"]["hms_smoke"]
    missing = []
    for year in study_years(cfg):
        days = season_dates(year, cfg["season_months"])
        out_dir = path(cfg, "raw", "hms_smoke", str(year))

        def get(d: date) -> bool:
            url = template.format(year=d.year, month=d.month, day=d.day)
            return fetch(url, out_dir / f"hms_smoke{d:%Y%m%d}.zip")

        with ThreadPoolExecutor(max_workers=8) as pool:
            ok = list(pool.map(get, days))
        year_missing = [d for d, found in zip(days, ok) if not found]
        if len(year_missing) == len(days):
            raise RuntimeError(f"No HMS files found for {year}: check the URL template")
        log.info("HMS %d: %d of %d season days downloaded, %d missing", year, sum(ok), len(days), len(year_missing))
        missing += [{"date": d, "year": year} for d in year_missing]
    return pd.DataFrame(missing, columns=["date", "year"])


def ingest_places(cfg: dict, key: str) -> Path:
    """PLACES county estimates for the configured measures, via the data.cdc.gov query API."""
    src = cfg["sources"][key]
    measures = ",".join(f"'{m}'" for m in cfg["sources"]["places_measures"])
    dest = path(cfg, "raw", "places", f"places_{src['release']}.csv")
    params = {"$where": f"measureid in({measures})", "$limit": 50000, "$order": ":id"}
    fetch(src["url"], dest, params=params)
    rows = len(pd.read_csv(dest))
    if rows >= params["$limit"]:
        raise RuntimeError(f"{dest.name} hit the {params['$limit']}-row page limit: add paging")
    log.info("PLACES %s release: %d rows", src["release"], rows)
    return dest


def ingest_cdc_pm25(cfg: dict) -> list[Path]:
    """CDC/EPA Downscaler daily county PM2.5 for the season months of each study year the dataset covers."""
    src = cfg["sources"]["cdc_pm25"]
    months = " OR ".join(f"date like '%{calendar.month_abbr[m].upper()}%'" for m in cfg["season_months"])
    limit = 1_000_000  # one request per year (about 470k season rows)
    files = []
    for year in [y for y in study_years(cfg) if y <= src["covers_through"]]:
        dest = path(cfg, "raw", "cdc_pm25", f"cdc_pm25_{year}.csv")
        params = {"$select": "date,statefips,countyfips,pm25_pop_pred", "$where": f"year='{year}' AND ({months})",
                  "$limit": limit, "$order": ":id"}
        if not fetch(src["url"], dest, params=params):
            raise RuntimeError(f"404 for CDC PM2.5: {src['url']}")
        rows = len(pd.read_csv(dest))
        if rows == 0 or rows >= limit:
            raise RuntimeError(f"{dest.name}: {rows} rows, expected one season of counties")
        log.info("CDC Downscaler PM2.5 %d: %d county-days", year, rows)
        files.append(dest)
    return files


def main(cfg: dict) -> None:
    s = cfg["sources"]
    single = {
        "counties": s["counties"],
        "tract_centroids": s["tract_centroids"],
        "svi": s["svi"],
        **{f"airdata_pm25_{y}": s["airdata_pm25"].format(year=y) for y in study_years(cfg)},
    }
    for name, url in single.items():
        folder = name.split("_")[0] if name.startswith("airdata") else name
        dest = path(cfg, "raw", folder, url.rsplit("/", 1)[1])
        if not fetch(url, dest):
            raise RuntimeError(f"404 for {name}: {url}")
        log.info("%s: %s (%.1f MB)", name, dest.name, dest.stat().st_size / 1e6)

    ingest_places(cfg, "places")
    ingest_places(cfg, "places_2025")
    ingest_cdc_pm25(cfg)

    missing = ingest_hms(cfg)
    missing.to_csv(path(cfg, "raw", "hms_smoke", "missing_days.csv"), index=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    main(load_config())

"""Shared helpers: config loading, paths, FIPS codes."""

from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent

# State FIPS codes outside the contiguous US: AK, HI, and territories (AS, GU, MP, PR, VI).
NON_CONTIGUOUS_STATES = {"02", "15", "60", "66", "69", "72", "78"}


def load_config(path: Path = ROOT / "config.yaml") -> dict:
    """Read the project spec."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def path(cfg: dict, key: str, *parts: str) -> Path:
    """Absolute path for a config `paths` entry, creating the directory if needed."""
    base = ROOT / cfg["paths"][key]
    base.mkdir(parents=True, exist_ok=True)
    return base.joinpath(*parts)


def fips5(values: pd.Series) -> pd.Series:
    """County GEOID as a 5-digit string. Handles ints, floats read from CSV (1001.0) and unpadded strings."""
    s = values.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    if not s.str.fullmatch(r"\d{1,5}").all():
        raise ValueError(f"Non-numeric county FIPS codes: {s[~s.str.fullmatch(r'\d{1,5}')].unique()[:5]}")
    return s.str.zfill(5)


def baseline_years(cfg: dict) -> list[int]:
    """Baseline years as a list, e.g. [2018, ..., 2022]."""
    start, end = cfg["spine"]["baseline"]
    return list(range(start, end + 1))


def drop_excluded_states(df: pd.DataFrame, geoid: str = "GEOID") -> pd.DataFrame:
    """Keep the contiguous US (48 states + DC): drop AK, HI, territories and any non-county rows such as a US total."""
    state = df[geoid].str[:2]
    keep = df[geoid].str.fullmatch(r"\d{5}") & ~state.isin(NON_CONTIGUOUS_STATES)
    return df[keep]

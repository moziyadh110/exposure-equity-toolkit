"""M2 adapter: CDC/ATSDR SVI 2022 county -> GEOID, SVI ranks, population counts."""

import numpy as np
import pandas as pd

from src.common import drop_excluded_states, fips5, path


def tidy(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.replace(-999, np.nan)  # SVI's missing-value code
    out = pd.DataFrame({
        "GEOID": fips5(df["FIPS"]),
        "svi_overall": df["RPL_THEMES"],
        "svi_socioeconomic": df["RPL_THEME1"],
        "svi_household": df["RPL_THEME2"],
        "svi_minority": df["RPL_THEME3"],
        "svi_housing_transport": df["RPL_THEME4"],
        "total_pop": df["E_TOTPOP"],
        "adults": df["E_TOTPOP"] - df["E_AGE17"],
        "pct_65plus": df["EP_AGE65"],
    })
    return drop_excluded_states(out).reset_index(drop=True)


def load(cfg: dict) -> pd.DataFrame:
    return tidy(pd.read_csv(path(cfg, "raw", "svi", "SVI_2022_US_county.csv"), dtype={"FIPS": str}))

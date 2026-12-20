"""Pipeline entry point (stands in for make on Windows).

Usage: .venv/Scripts/python run.py <stage>
"""

import logging
import sys

from src.agent import eval_alerts
from src.analysis import build as analysis
from src.common import load_config
from src.features import build_table
from src.ingest import download
from src.models import daily_exposure, exposure_model
from src.site import export as site
from src.site import summary
from src.transform import build as transform
from src.validate import checks, hms_drawing

STAGES = {
    "ingest": download.main,
    "transform": transform.main,
    "validate": lambda cfg: (checks.main(cfg), hms_drawing.main(cfg)),
    "daily": daily_exposure.main,
    "features": lambda cfg: (exposure_model.main(cfg), build_table.main(cfg)),
    "analysis": analysis.main,
    "agent-eval": eval_alerts.main,
    "site": site.main,
    "summary": summary.main,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit(f"usage: python run.py {{{'|'.join(STAGES)}}}")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    STAGES[sys.argv[1]](load_config())

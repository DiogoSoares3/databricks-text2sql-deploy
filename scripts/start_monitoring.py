"""Schedule the registered judges as online scorers (native production monitoring).

This is Phase 5's *online* path — it replaced the hand-rolled, per-request
``schedule_evaluation``. ``register_judges`` publishes the judges (visibility,
versioning) without cost; this starts them so Databricks runs each on a sample
of the served endpoint's production traces server-side. Re-run after changing a
judge prompt or the sample rate.

Usage (from repo root, with a judge endpoint configured):
    cd api && uv run python ../scripts/start_monitoring.py
"""

from __future__ import annotations

import logging
import sys

import mlflow

from api.agent.registry import register_judges, start_monitoring
from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("start_monitoring")


def main() -> int:
    settings = get_settings()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_registry_uri(settings.mlflow_registry_uri)
    mlflow.set_experiment(settings.mlflow_experiment)
    register_judges(settings)
    start_monitoring(settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())

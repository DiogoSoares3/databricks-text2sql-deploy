"""Seed the MLflow Prompt Registry from repo-local prompt files (thin CLI wrapper).

The logic lives in ``api.agent.registry.register_prompts`` so it can be reused
by the app's opt-in startup hook. Idempotent: re-running creates new versions
when a template changed, no-ops when it didn't.

Usage (from repo root):
    docker compose run --rm api uv run python /scripts/register_prompts.py
"""

from __future__ import annotations

import logging
import os
import sys

import mlflow

from api.agent.registry import register_prompts

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("register_prompts")


def main() -> int:
    tracking_uri = os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000")
    mlflow.set_tracking_uri(tracking_uri)
    logger.info("registering prompts at %s", tracking_uri)
    register_prompts()
    return 0


if __name__ == "__main__":
    sys.exit(main())

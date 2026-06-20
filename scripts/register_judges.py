"""Register the three LLM judges in the MLflow **Judges tab** (thin CLI wrapper).

Open-source MLflow refuses to register custom ``@scorer`` code (arbitrary-code
execution on deserialization is a security risk), so the judges are registered
as **instruction-based judges** (``mlflow.genai.make_judge``): a prompt + model,
versioned server-side and visible in the Judges tab.

The instructions are **derived from the same registry prompt** the runtime
scorers use (``prompts:/text_to_sql.judge_*@production``) — so the Judges tab and
the online/offline scoring code share one source of truth. The conversion logic
lives in ``api.agent.registry.register_judges`` for reuse by the startup hook.

Registered for visibility/versioning only — **not** scheduled, so no online cost
until you explicitly start them. Re-run to publish a new version.

Usage (from repo root, with a judge endpoint configured):
    docker compose run --rm api uv run python /scripts/register_judges.py
"""

from __future__ import annotations

import logging
import sys

import mlflow

from api.agent.registry import register_judges
from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("register_judges")


def main() -> int:
    settings = get_settings()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    register_judges(settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Attach end-user feedback to a trace.

The client sends back the ``trace_id`` it received from ``/chat/`` along with a
thumbs up/down. We record it as an MLflow feedback assessment so it shows up on
the trace in the UI and can be searched/aggregated for quality monitoring.

``mlflow.log_feedback`` is a synchronous tracking call, so callers should run it
off the event loop (the router uses ``run_in_threadpool``).
"""

from __future__ import annotations

import mlflow
from mlflow.entities import AssessmentSource, AssessmentSourceType

from api.guards import redact_pii


def record_feedback(
    trace_id: str,
    positive: bool,
    comment: str | None = None,
    user_id: str | None = None,
) -> None:
    mlflow.log_feedback(
        trace_id=trace_id,
        name="user_thumbs",
        value=positive,
        source=AssessmentSource(
            source_type=AssessmentSourceType.HUMAN,
            source_id=user_id or "anonymous",
        ),
        rationale=redact_pii(comment) if comment else comment,
    )

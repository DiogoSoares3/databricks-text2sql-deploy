"""Curate a versioned Evaluation Dataset from registered traces.

The agent registers every ``/chat`` turn as an MLflow trace (question, SQL,
answer, judge scores, human thumbs, session id, conversation history). This
script turns a slice of those real interactions into a named, versioned
``mlflow.genai`` Evaluation Dataset that ``evaluate_agent.py`` re-runs the
current agent against.

**Conversation-level, anchored.** Rather than one record per turn (which
double-counts long conversations and overlaps their histories), we emit **one
record per session**, anchored on the turn that matters, with the prior turns
injected as history so follow-ups ("each of them") stay answerable:

    --anchor last-data        the session's final data turn          (general regression set)
    --anchor last-thumbs-down its last 👎 data turn; skip if none    (failure regression set)
    --anchor lowest-judge     its lowest-scoring judged data turn    (weakness regression set)

Each record:
    inputs       = {"question": ..., "history": [{role, content}, ...]}
    expectations = {"reference_sql": ..., "reference_answer": ...}
The reference values are what the system produced — a starting point an admin
can later correct into true ground truth. The slice + anchor are recorded as
dataset tags for provenance.

Examples (from repo root):
    # general set: each production session's final data turn, last 30 days
    docker compose run --rm api uv run python /scripts/build_dataset.py \
        --dataset text-to-sql-eval --env production --lookback-hours 720

    # failure set: sessions that ended (or were flagged) on a thumbs-down
    docker compose run --rm api uv run python /scripts/build_dataset.py \
        --dataset text-to-sql-regressions --anchor last-thumbs-down
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
from dataclasses import dataclass
from typing import Any

import mlflow

from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("build_dataset")

_SESSION_KEY = "mlflow.trace.session"


@dataclass
class Turn:
    session: str
    question: str
    sql: str
    answer: str
    history: list[dict[str, str]]
    scores: dict[str, float]  # judge_* and user_thumbs


def _span_output(trace: Any, span_name: str, field: str) -> str:
    spans = trace.search_spans(name=span_name)
    if not spans or not isinstance(spans[0].outputs, dict):
        return ""
    return str(spans[0].outputs.get(field) or "")


def _history(trace: Any) -> list[dict[str, str]]:
    """The conversation history this turn ran with (the turns *before* it)."""
    spans = trace.search_spans(name="classify_intent")
    if not spans or not isinstance(spans[0].inputs, dict):
        return []
    state = spans[0].inputs.get("state", spans[0].inputs)
    raw = state.get("history") if isinstance(state, dict) else None
    return [
        {"role": h["role"], "content": h["content"]}
        for h in (raw or [])
        if isinstance(h, dict) and h.get("role") and h.get("content")
    ]


def _scores(trace: Any) -> dict[str, float]:
    out: dict[str, float] = {}
    for a in trace.info.assessments or []:
        fb = getattr(a, "feedback", None)
        if fb is not None and isinstance(fb.value, (int, float)):
            out[a.name] = float(fb.value)
    return out


def _to_turn(trace: Any) -> Turn | None:
    """A data turn (produced SQL) as a Turn, or None if it's not one."""
    sql = _span_output(trace, "generate_sql", "sql")
    root = trace.search_spans(name="text_to_sql_agent")
    question = (root[0].inputs or {}).get("question", "") if root else ""
    if not sql or not question:
        return None
    session = (trace.info.trace_metadata or {}).get(_SESSION_KEY) or f"_solo:{trace.info.trace_id}"
    answer = (root[0].outputs or {}).get("answer", "") if root else ""
    return Turn(session, question, sql, answer, _history(trace), _scores(trace))


def _anchor(turns: list[Turn], mode: str) -> Turn | None:
    """Pick the anchor turn for a session (turns are chronological). Returns None
    to skip the session when the mode finds no matching turn."""
    if mode == "last-data":
        return turns[-1]
    if mode == "last-thumbs-down":
        downs = [t for t in turns if t.scores.get("user_thumbs") == 0.0]
        return downs[-1] if downs else None
    if mode == "lowest-judge":
        judged = [t for t in turns if any(k.startswith("judge_") for k in t.scores)]
        if not judged:
            return None
        return min(
            judged, key=lambda t: min(v for k, v in t.scores.items() if k.startswith("judge_"))
        )
    raise ValueError(f"unknown anchor mode: {mode}")


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--dataset", required=True, help="Evaluation Dataset name (created if absent)")
    p.add_argument("--anchor", default="last-data",
                   choices=["last-data", "last-thumbs-down", "lowest-judge"],
                   help="Which turn of each session to evaluate (history before it is injected)")
    p.add_argument("--env", default=None, help="Filter on the trace's environment tag")
    p.add_argument("--lookback-hours", type=float, default=None,
                   help="Only traces newer than N hours")
    p.add_argument("--limit", type=int, default=1000, help="Max traces to scan (newest first)")
    args = p.parse_args()

    settings = get_settings()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    exp = mlflow.get_experiment_by_name(settings.mlflow_experiment)
    if exp is None:
        logger.error("experiment %s not found", settings.mlflow_experiment)
        return 1

    clauses = ["attributes.status = 'OK'"]
    if args.env:
        clauses.append(f"tags.environment = '{args.env}'")
    if args.lookback_hours:
        since = dt.datetime.now(dt.UTC) - dt.timedelta(hours=args.lookback_hours)
        clauses.append(f"attributes.timestamp_ms > {int(since.timestamp() * 1000)}")
    filter_string = " AND ".join(clauses)

    # Chronological so each session's turn list is in order (anchor reads the tail).
    traces = mlflow.search_traces(
        locations=[exp.experiment_id],
        filter_string=filter_string,
        max_results=args.limit,
        order_by=["attributes.timestamp_ms ASC"],
        return_type="list",
    )

    sessions: dict[str, list[Turn]] = {}
    for t in traces:
        turn = _to_turn(t)
        if turn is not None:
            sessions.setdefault(turn.session, []).append(turn)
    logger.info("scanned %d traces -> %d sessions with data turns", len(traces), len(sessions))

    records: list[dict[str, Any]] = []
    for turns in sessions.values():
        anchor = _anchor(turns, args.anchor)
        if anchor is None:
            continue
        records.append({
            "inputs": {"question": anchor.question, "history": anchor.history},
            "expectations": {"reference_sql": anchor.sql, "reference_answer": anchor.answer},
        })

    if not records:
        logger.warning("no sessions matched anchor=%s — dataset not modified", args.anchor)
        return 0

    try:
        dataset = mlflow.genai.get_dataset(name=args.dataset)
    except Exception:
        dataset = mlflow.genai.create_dataset(name=args.dataset, experiment_id=exp.experiment_id)
    dataset.merge_records(records)
    stored = len(dataset.to_df())

    mlflow.genai.set_dataset_tags(dataset_id=dataset.dataset_id, tags={
        "anchor": args.anchor,
        "filter_env": args.env or "(any)",
        "filter_lookback_hours": str(args.lookback_hours or "(all)"),
        "last_built_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "last_built_records": str(stored),
    })
    logger.info("anchored %d session(s); dataset %s now holds %d record(s)",
                len(records), args.dataset, stored)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

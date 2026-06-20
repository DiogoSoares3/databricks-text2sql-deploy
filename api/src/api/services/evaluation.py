"""LLM-as-judge quality, shared by online monitoring and offline evaluation.

The same three reference-free rubrics back two call sites:

- **Online** (``schedule_evaluation``): after a data turn completes, score it
  fire-and-forget (``asyncio.create_task``) and log each verdict as an MLflow
  feedback assessment on the turn's live trace. Never adds request latency.
- **Offline** (``make_judge_scorers``): the same rubrics wrapped as
  ``mlflow.genai`` scorers so ``mlflow.genai.evaluate()`` can grade a curated,
  versioned Evaluation Dataset and produce an Evaluation Run. See
  ``scripts/evaluate_agent.py``.

Both paths share one rubric-application core (``_render_judge`` + ``JUDGE_METRICS``),
so a change to a judge prompt or scale takes effect in both at once.

The judge calls a Databricks Foundation Model API serving endpoint
(``judge_llm_endpoint``, e.g. ``databricks-qwen35-122b-a10b``). When the endpoint
name is unset the online feature is disabled — the agent runs unchanged, unscored.

Three reference-free metrics (no ground-truth labels, not blocked by dirty
gold data):
- faithfulness     — answer uses only numbers present in the result rows
- answer_relevance — answer addresses the question
- sql_correctness  — SQL computes what the question asks, given the schema
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast

import mlflow
from mlflow.entities import AssessmentSource, AssessmentSourceType, Feedback
from mlflow.genai import scorer
from mlflow.genai.scorers import Scorer
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from api.agent.outputs import Verdict
from api.agent.prompts import fetch_prompt, render_prompt
from api.config import Settings
from api.models.chat import ChatTurn
from api.services.databricks_auth import resolve_token, serving_base_url

logger = logging.getLogger(__name__)

# Keep references to in-flight tasks so they are not garbage-collected mid-run.
_tasks: set[asyncio.Task] = set()


@dataclass
class EvalContext:
    question: str
    sql: str
    schema_context: str
    rows: str
    answer: str
    history: str = "(sem histórico)"


def format_history(history: Iterable[ChatTurn | dict[str, str]] | None) -> str:
    """Render conversation turns for a judge prompt. Accepts ChatTurn objects
    (online) or ``{role, content}`` dicts (offline dataset records) so a judge
    can resolve follow-up references ("essas", "delas") the agent already saw."""
    lines = []
    for h in history or []:
        role = h.get("role") if isinstance(h, dict) else getattr(h, "role", None)
        content = h.get("content") if isinstance(h, dict) else getattr(h, "content", None)
        if role and content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines) or "(sem histórico)"


# (feedback name, prompt name, fields drawn from EvalContext)
JUDGE_METRICS = (
    ("faithfulness", "text_to_sql.judge_faithfulness", ("rows", "answer")),
    ("answer_relevance", "text_to_sql.judge_answer_relevance", ("history", "question", "answer")),
    (
        "sql_correctness",
        "text_to_sql.judge_sql_correctness",
        ("history", "schema_context", "question", "sql"),
    ),
)

JUDGE_PROMPTS = tuple(prompt for _, prompt, _ in JUDGE_METRICS)


def _build_agent(settings: Settings) -> Agent[None, Verdict]:
    model = OpenAIChatModel(
        settings.judge.llm_endpoint,
        provider=OpenAIProvider(
            base_url=serving_base_url(settings.databricks_host),
            api_key=resolve_token(settings.databricks_host, settings.databricks_token),
        ),
    )
    model_settings: ModelSettings | None = (
        {"temperature": settings.judge.temperature}
        if settings.judge.temperature is not None
        else None
    )

    return cast(
        "Agent[None, Verdict]",
        Agent(model, output_type=Verdict, model_settings=model_settings),
    )


def _feedback_rationale(verdict: Verdict) -> str:
    """One rationale string for MLflow Feedback (which has no array slots): the
    sentence plus the structured strengths/weaknesses that ground the score."""
    parts = [verdict.rationale]
    if verdict.strengths:
        parts.append("✓ " + "; ".join(verdict.strengths))
    if verdict.weaknesses:
        parts.append("✗ " + "; ".join(verdict.weaknesses))
    return "  ".join(parts)[:1000]


def _render_judge(ctx: EvalContext, prompt_name: str, fields: tuple[str, ...]) -> tuple[str, str]:
    """Render one rubric into a ``(system, user)`` pair. Single source of truth
    for how an ``EvalContext`` maps onto a judge prompt — shared by both paths.

    Pinned to ``@production``: the judge is the measuring instrument, so it must
    stay fixed even when ``PROMPT_ALIAS`` points the agent at a candidate prompt."""
    return render_prompt(
        fetch_prompt(prompt_name, alias="production"),
        **{f: getattr(ctx, f) for f in fields},
    )


async def _judge_one(
    agent: Agent[None, Verdict], ctx: EvalContext, prompt_name: str, fields: tuple[str, ...]
) -> Verdict:
    system, user = _render_judge(ctx, prompt_name, fields)
    result = await agent.run(user, instructions=system or None)
    return result.output


async def evaluate_turn(settings: Settings, trace_id: str, ctx: EvalContext) -> None:
    agent = _build_agent(settings)
    try:
        with mlflow.start_span(name="judge_evaluation", span_type="LLM") as span:
            span.set_inputs({"trace_id": trace_id, "question": ctx.question})
            verdicts = await asyncio.gather(
                *(_judge_one(agent, ctx, p, f) for _, p, f in JUDGE_METRICS),
                return_exceptions=True,
            )
            scores: dict[str, float] = {}
            for (name, _, _), verdict in zip(JUDGE_METRICS, verdicts, strict=True):
                if isinstance(verdict, BaseException):
                    logger.warning("judge %s failed: %s", name, verdict)
                    continue
                scores[name] = float(verdict.score)
                mlflow.log_feedback(
                    trace_id=trace_id,
                    name=f"judge_{name}",
                    value=float(verdict.score),
                    source=AssessmentSource(
                        source_type=AssessmentSourceType.LLM_JUDGE,
                        source_id=settings.judge.llm_endpoint,
                    ),
                    rationale=_feedback_rationale(verdict),
                )
            span.set_outputs(scores)
    except Exception as exc:  # judging is best-effort observability
        logger.warning("judge evaluation failed for %s: %s", trace_id, exc)


def schedule_evaluation(settings: Settings, trace_id: str | None, ctx: EvalContext) -> None:
    """Sampled, fire-and-forget scheduling. No-op when judging is disabled."""
    if not settings.judge.enabled or not trace_id:
        return
    if random.random() >= settings.judge.sample_rate:
        return
    task = asyncio.create_task(evaluate_turn(settings, trace_id, ctx))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


# ── Offline evaluation ───────────────────────────────────────────────────────
# The same rubrics wrapped as mlflow.genai scorers for batch evaluation; a scorer
# grades the record's inputs + the harness outputs on the same 1-5 scale.


def _ctx_from_record(inputs: dict[str, Any] | None, outputs: dict[str, Any] | None) -> EvalContext:
    inputs, outputs = inputs or {}, outputs or {}
    return EvalContext(
        question=inputs.get("question") or outputs.get("question", ""),
        sql=outputs.get("sql", ""),
        schema_context=outputs.get("schema_context", ""),
        rows=outputs.get("rows", ""),
        answer=outputs.get("answer", ""),
        history=format_history(inputs.get("history")),
    )


def make_judge_scorers(settings: Settings) -> list[Scorer]:
    """Build the three rubrics as ``mlflow.genai`` scorers for ``evaluate()``.

    Names match the online assessments (``judge_faithfulness`` …) so an
    Evaluation Run's metrics line up with production trace feedback. Each scorer
    runs the judge synchronously (``run_sync``) — ``evaluate`` drives scorers on
    a plain thread with no running event loop.
    """
    agent = _build_agent(settings)
    threshold = settings.judge.pass_threshold

    def pass_rate(scores: list[int | float]) -> float:
        """Fraction of turns scoring at/above the pass threshold — the CI gate."""
        return sum(s >= threshold for s in scores) / len(scores) if scores else 0.0

    def _make(name: str, prompt_name: str, fields: tuple[str, ...]) -> Scorer:
        def _fn(inputs: dict[str, Any], outputs: dict[str, Any]) -> Feedback | None:
            ctx = _ctx_from_record(inputs, outputs)
            if not ctx.sql:  # non-data turn: nothing to judge
                return None
            system, user = _render_judge(ctx, prompt_name, fields)
            verdict = agent.run_sync(user, instructions=system or None).output
            return Feedback(value=float(verdict.score), rationale=_feedback_rationale(verdict))

        # mean for the headline; min + p90 expose worst-case and tail; pass_rate
        # is the gate — a single average hides the failing turns CI cares about.
        return scorer(_fn, name=f"judge_{name}", aggregations=["mean", "min", "p90", pass_rate])

    return [_make(name, prompt_name, fields) for name, prompt_name, fields in JUDGE_METRICS]

"""Service entry point: run the agent and map its state to a ``ChatResponse``."""

from __future__ import annotations

import logging

import mlflow

from api.agent.graph import CompiledAgent
from api.agent.llm import LLMUnavailableError
from api.agent.state import AgentState
from api.config import Settings
from api.guards import redact_pii
from api.models.chat import ChatResponse, ChatTurn
from api.services.evaluation import EvalContext, format_history, schedule_evaluation

_DEGRADED_ANSWER = (
    "Estou temporariamente sem acesso ao modelo de linguagem. Tente novamente em instantes."
)

logger = logging.getLogger(__name__)


async def answer(
    agent: CompiledAgent,
    question: str,
    history: list[ChatTurn],
    *,
    session_id: str,
    user_id: str,
    settings: Settings,
) -> ChatResponse:
    question = redact_pii(question)
    history = [turn.model_copy(update={"content": redact_pii(turn.content)}) for turn in history]
    state = AgentState(question=question, history=history)
    with mlflow.start_span(name="text_to_sql_agent", span_type="AGENT") as span:
        span.set_inputs({"question": question})
        mlflow.update_current_trace(
            session_id=session_id,
            user=user_id,
            tags={
                "environment": settings.app_env,
                "app_version": settings.app_version,
            },
        )
        try:
            final = await agent.ainvoke(state)
        except LLMUnavailableError as exc:
            logger.warning("agent degraded — LLM unavailable: %s", exc)
            span.set_outputs({"degraded": True})
            return ChatResponse(
                answer=_DEGRADED_ANSWER, chart=None, sql=None, trace_id=span.trace_id
            )
        response = ChatResponse(
            answer=final.answer,
            chart=final.chart,
            sql=final.sql or None,
            trace_id=span.trace_id,
        )
        span.set_outputs(
            {
                "intent": final.intent,
                "sql": response.sql,
                "answer": response.answer,
                "has_chart": response.chart is not None,
            }
        )

        if final.intent == "data" and final.sql and not final.sql_errors:
            schedule_evaluation(
                settings,
                response.trace_id,
                EvalContext(
                    question=question,
                    sql=final.sql,
                    schema_context=final.schema_context,
                    rows=final.row_summary,
                    answer=response.answer,
                    history=format_history(history),
                ),
            )
        return response

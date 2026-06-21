"""MLflow ChatAgent wrapping the pydantic_graph text-to-SQL agent for Model Serving.

This is the serving seam that replaces FastAPI's ``/chat`` route: Model Serving
calls ``predict`` with the chat message list, we run the *same* compiled
pydantic_graph agent, and return its answer as an assistant message with the
``sql``/``chart``/``intent``/``trace_id`` in ``custom_outputs``.

The runtime (warehouse client + LLM client + schema catalog) is built once,
lazily, and reused across requests — building it per call would reopen the
warehouse client and re-introspect the schema every turn. ``predict`` is sync,
so each call drives the async graph with ``asyncio.run``.
"""

from __future__ import annotations

from uuid import uuid4

import mlflow
from mlflow.pyfunc import ChatAgent
from mlflow.types.agent import ChatAgentMessage, ChatAgentResponse, ChatContext

from api.agent.llm import LLMUnavailableError
from api.agent.runtime import Runtime, build_runtime
from api.agent.state import AgentState
from api.config import Settings, get_settings
from api.guards import redact_pii
from api.models.chat import ChatTurn

_DEGRADED_ANSWER = (
    "Estou temporariamente sem acesso ao modelo de linguagem. Tente novamente em instantes."
)


def _split_messages(messages: list[ChatAgentMessage]) -> tuple[str, list[ChatTurn]]:
    """Last user message → question; the prior user/assistant turns → history.

    Mirrors what the FastAPI ``/chat`` route received as ``question`` + ``history``;
    PII is redacted at the source so every span/prompt sees the masked text.
    """
    question = ""
    history: list[ChatTurn] = []
    for msg in messages:
        if msg.role not in ("user", "assistant") or not msg.content:
            continue
        role = "user" if msg.role == "user" else "assistant"
        if role == "user":
            question = msg.content
        history.append(ChatTurn(role=role, content=redact_pii(msg.content)))
    # The anchor question is the final user turn; history is everything before it.
    history = history[:-1] if history and history[-1].role == "user" else history
    return redact_pii(question), history


class Text2SqlChatAgent(ChatAgent):
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._runtime: Runtime | None = None

    def _ensure_runtime(self) -> Runtime:
        if self._runtime is None:
            import asyncio

            self._runtime = asyncio.run(build_runtime(self._settings))
        return self._runtime

    def predict(
        self,
        messages: list[ChatAgentMessage],
        context: ChatContext | None = None,
        custom_inputs: dict[str, object] | None = None,
    ) -> ChatAgentResponse:
        import asyncio

        question, history = _split_messages(messages)
        runtime = self._ensure_runtime()
        state = AgentState(question=question, history=history)

        with mlflow.start_span(name="text_to_sql_agent", span_type="AGENT") as span:
            span.set_inputs({"question": question})
            if context is not None:
                mlflow.update_current_trace(
                    session_id=context.conversation_id, user=context.user_id
                )
            try:
                final = asyncio.run(runtime.agent.ainvoke(state))
            except LLMUnavailableError:
                span.set_outputs({"degraded": True})
                return self._response(_DEGRADED_ANSWER, sql=None, chart=None, intent=None,
                                      trace_id=span.trace_id)
            span.set_outputs(
                {"intent": final.intent, "sql": final.sql, "answer": final.answer}
            )
            return self._response(
                final.answer,
                sql=final.sql or None,
                chart=final.chart,
                intent=final.intent,
                trace_id=span.trace_id,
            )

    @staticmethod
    def _response(
        answer: str,
        *,
        sql: str | None,
        chart: str | None,
        intent: str | None,
        trace_id: str | None,
    ) -> ChatAgentResponse:
        return ChatAgentResponse(
            messages=[ChatAgentMessage(role="assistant", content=answer or "", id=uuid4().hex)],
            custom_outputs={"sql": sql, "chart": chart, "intent": intent, "trace_id": trace_id},
        )

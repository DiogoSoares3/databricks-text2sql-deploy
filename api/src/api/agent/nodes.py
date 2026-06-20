"""The agent's nodes as typed pydantic_graph ``BaseNode`` classes."""

from __future__ import annotations

import asyncio
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from typing import Any, ClassVar

import mlflow
from pydantic_graph import BaseNode, End, GraphRunContext

from api.agent.charting import pick_spec, render
from api.agent.deps import AgentDeps
from api.agent.llm import LLMUnavailableError
from api.agent.outputs import IntentResult, SqlQuery
from api.agent.prompts import fetch_prompt, format_recent_history, render_prompt
from api.agent.sql_guard import guard
from api.agent.state import AgentState

logger = logging.getLogger(__name__)

Ctx = GraphRunContext[AgentState, AgentDeps]


class AgentNode(BaseNode[AgentState, AgentDeps, None]):
    node_id: ClassVar[str]
    span_type: ClassVar[str] = "CHAIN"

    @classmethod
    @cache
    def get_node_id(cls) -> str:
        return cls.node_id


@contextmanager
def _span(node: AgentNode):
    with mlflow.start_span(name=node.node_id, span_type=node.span_type):
        yield


@dataclass
class ClassifyIntent(AgentNode):
    node_id: ClassVar[str] = "classify_intent"

    async def run(self, ctx: Ctx) -> RetrieveSchema | ComposeAnswer:
        with _span(self):
            st = ctx.state
            if not ctx.deps.llm.is_live:
                st.intent = "out_of_scope"
                st.intent_reason = "llm_not_configured"
                return ComposeAnswer()

            system, user = render_prompt(
                fetch_prompt("text_to_sql.classify_intent"),
                history=format_recent_history(st.history, ctx.deps.settings.history_max_turns),
                question=st.question,
            )
            result = await ctx.deps.llm.run(
                ctx.deps.settings.llm.endpoint_small,
                system=system,
                user=user,
                output_type=IntentResult,
            )
            st.intent = result.intent
            return RetrieveSchema() if result.intent == "data" else ComposeAnswer()


@dataclass
class RetrieveSchema(AgentNode):
    node_id: ClassVar[str] = "retrieve_schema"
    span_type: ClassVar[str] = "RETRIEVER"

    async def run(self, ctx: Ctx) -> GenerateSql | ComposeAnswer:
        with _span(self):
            st = ctx.state
            catalog = ctx.deps.schema_catalog_provider()
            st.schema_context = catalog.as_prompt_context()
            if catalog.is_empty:
                st.intent = "out_of_scope"
                st.intent_reason = "gold_layer_empty"
                return ComposeAnswer()
            return GenerateSql()


@dataclass
class GenerateSql(AgentNode):
    node_id: ClassVar[str] = "generate_sql"

    async def run(self, ctx: Ctx) -> ValidateSql:
        with _span(self):
            st = ctx.state
            system, user = render_prompt(
                fetch_prompt("text_to_sql.generate_sql"),
                schema_context=st.schema_context,
                history=format_recent_history(st.history, ctx.deps.settings.history_max_turns),
                question=st.question,
            )
            result = await ctx.deps.llm.run(
                ctx.deps.settings.llm.endpoint_sql,
                system=system,
                user=user,
                output_type=SqlQuery,
            )
            st.sql = result.sql.strip()
            st.sql_errors = []
            return ValidateSql()


@dataclass
class ValidateSql(AgentNode):
    node_id: ClassVar[str] = "validate_sql"

    async def run(self, ctx: Ctx) -> ExecuteSql | RepairSql | ComposeAnswer:
        with _span(self):
            st = ctx.state
            result = guard(st.sql, default_limit=ctx.deps.settings.sql_default_limit)
            st.sql = result.sql
            st.sql_errors = list(result.errors)
            if not st.sql_errors:
                return ExecuteSql()
            if st.repair_attempts < ctx.deps.settings.max_repair_attempts:
                return RepairSql()
            return ComposeAnswer()


@dataclass
class RepairSql(AgentNode):
    node_id: ClassVar[str] = "repair_sql"

    async def run(self, ctx: Ctx) -> ValidateSql:
        with _span(self):
            st = ctx.state
            attempts = st.repair_attempts + 1
            errors = "\n".join(f"- {e}" for e in st.sql_errors)
            system, user = render_prompt(
                fetch_prompt("text_to_sql.repair_sql"),
                schema_context=st.schema_context,
                sql=st.sql,
                errors=errors,
            )
            result = await ctx.deps.llm.run(
                ctx.deps.settings.llm.endpoint_sql,
                system=system,
                user=user,
                output_type=SqlQuery,
            )
            st.sql = result.sql.strip()
            st.repair_attempts = attempts
            st.sql_errors = []
            return ValidateSql()


_MAX_ROWS_FOR_LLM = 50


def _summarize_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "(consulta retornou 0 linhas)"
    head = rows[:_MAX_ROWS_FOR_LLM]
    columns = list(head[0].keys())
    lines = ["| " + " | ".join(columns) + " |"]
    lines.append("|" + "|".join(["---"] * len(columns)) + "|")
    for row in head:
        lines.append("| " + " | ".join(str(row[c]) for c in columns) + " |")
    if len(rows) > _MAX_ROWS_FOR_LLM:
        lines.append(f"... ({len(rows) - _MAX_ROWS_FOR_LLM} linhas adicionais omitidas)")
    return "\n".join(lines)


@dataclass
class ExecuteSql(AgentNode):
    node_id: ClassVar[str] = "execute_sql"
    span_type: ClassVar[str] = "TOOL"

    async def run(self, ctx: Ctx) -> DecideChart | ComposeAnswer:
        with _span(self):
            st = ctx.state
            sql = st.sql
            if ctx.deps.settings.explain_gate_enabled:
                try:
                    cost = await ctx.deps.db.estimate_cost(sql)
                except Exception as exc:
                    logger.warning("cost estimate failed, skipping gate: %s", exc)
                    cost = 0.0
                if cost > ctx.deps.settings.max_query_cost:
                    logger.warning("query rejected by cost gate: estimated cost %.0f", cost)
                    st.sql_errors = [f"query too expensive (estimated cost {cost:.0f})"]
                    st.rows = []
                    return ComposeAnswer()
            try:
                rows = await ctx.deps.db.execute_query(sql)
            except Exception as exc:
                logger.warning("sql execution failed: %s", exc)
                st.sql_errors = [f"execution failed: {exc}"]
                st.rows = []
                return ComposeAnswer()
            st.rows = rows
            st.row_summary = _summarize_rows(rows)
            return DecideChart()


@dataclass
class DecideChart(AgentNode):
    node_id: ClassVar[str] = "decide_chart"

    async def run(self, ctx: Ctx) -> RenderChart | ComposeAnswer:
        with _span(self):
            st = ctx.state
            st.chart_spec = pick_spec(st.rows)
            return RenderChart() if st.chart_spec is not None else ComposeAnswer()


@dataclass
class RenderChart(AgentNode):
    node_id: ClassVar[str] = "render_chart"
    span_type: ClassVar[str] = "TOOL"

    async def run(self, ctx: Ctx) -> ComposeAnswer:
        with _span(self):
            st = ctx.state
            spec = st.chart_spec
            if spec is None:
                st.chart = None
                return ComposeAnswer()
            try:
                st.chart = await asyncio.to_thread(render, st.rows, spec)
            except Exception as exc:
                logger.warning("chart render failed (%s): %s", spec, exc)
                st.chart = None
            return ComposeAnswer()


_FALLBACK_LLM_OFF = (
    "O agente ainda não tem um provedor de LLM configurado (LLM_ENABLED "
    "desativado). Esta resposta é canned; quando estiver ativo o "
    "agente consultará os dados reais."
)
_FALLBACK_GOLD_EMPTY = (
    "A camada gold ainda não possui tabelas — o pipeline dbt precisa "
    "executar antes que eu consiga responder com dados reais."
)
_FALLBACK_CHITCHAT = (
    "Olá! Sou o agente de análise de dados de educação do Espírito Santo. "
    "Pergunte sobre matrículas, IDEB, distribuição por rede, etc."
)
_FALLBACK_OUT_OF_SCOPE = "Não tenho dados para responder essa pergunta com a camada gold atual."


def _non_data_answer(state: AgentState) -> str:
    if state.intent_reason == "llm_not_configured":
        return _FALLBACK_LLM_OFF
    if state.intent_reason == "gold_layer_empty":
        return _FALLBACK_GOLD_EMPTY
    if state.intent == "chitchat":
        return _FALLBACK_CHITCHAT
    return _FALLBACK_OUT_OF_SCOPE


@dataclass
class ComposeAnswer(AgentNode):
    node_id: ClassVar[str] = "compose_answer"

    async def run(self, ctx: Ctx) -> End[None]:
        with _span(self):
            st = ctx.state
            if st.intent != "data":
                st.answer = _non_data_answer(st)
                return End(None)

            if st.sql_errors:
                tail = st.sql_errors[-1] if st.sql_errors else "erro desconhecido"
                st.answer = (
                    "Não consegui responder com dados reais — a consulta falhou: "
                    f"{tail}. Tente reformular a pergunta."
                )
                return End(None)

            system, user = render_prompt(
                fetch_prompt("text_to_sql.compose_answer"),
                question=st.question,
                sql=st.sql,
                rows=st.row_summary,
            )
            try:
                answer = await ctx.deps.llm.run(
                    ctx.deps.settings.llm.endpoint_small, system=system, user=user
                )
            except LLMUnavailableError:
                st.answer = (
                    "Não consegui redigir o resumo agora, mas aqui estão os dados:"
                    f"\n\n{st.row_summary}"
                )
                return End(None)
            st.answer = answer.strip()
            return End(None)


ENTRY_NODE = ClassifyIntent

ALL_NODES = (
    ClassifyIntent,
    RetrieveSchema,
    GenerateSql,
    ValidateSql,
    RepairSql,
    ExecuteSql,
    DecideChart,
    RenderChart,
    ComposeAnswer,
)

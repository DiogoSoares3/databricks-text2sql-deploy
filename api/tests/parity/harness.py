"""Behavior-parity harness: pin what the agent does on deterministic scenarios."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import mlflow

mlflow.tracing.disable()

from api.agent.deps import AgentDeps  # noqa: E402
from api.agent.graph import build_graph  # noqa: E402
from api.agent.schema_catalog import ColumnInfo, SchemaCatalog, TableInfo  # noqa: E402
from api.agent.state import AgentState  # noqa: E402
from api.config import Settings  # noqa: E402

NON_EMPTY_CATALOG = SchemaCatalog(
    tables=(
        TableInfo(
            name="gold_matricula",
            description="Matrículas por ano",
            columns=(
                ColumnInfo("ano", "integer", "ano letivo"),
                ColumnInfo("total", "bigint", "total de matrículas"),
                ColumnInfo("rede", "text", "rede de ensino"),
            ),
        ),
    )
)
EMPTY_CATALOG = SchemaCatalog()


def make_settings(**overrides: Any) -> Settings:
    base = {
        "database_url": "postgresql://x",
        "api_reader_dsn": "postgresql://api_reader@db/gold",
        "llm": {"enabled": True},
        "max_repair_attempts": 2,
    }
    return Settings(_env_file=None, **{**base, **overrides})


class FakeLLMClient:
    def __init__(self, *, intent: str, sqls: list[str], answer: str) -> None:
        self.is_live = True
        self._intent = intent
        self._sqls = list(sqls)
        self._answer = answer

    async def run(self, endpoint: str, *, system: str, user: str, output_type: type = str) -> Any:
        from api.agent.outputs import IntentResult, SqlQuery

        if output_type is IntentResult:
            return IntentResult(intent=self._intent)  # type: ignore[arg-type]
        if output_type is SqlQuery:
            return SqlQuery(sql=self._sqls.pop(0))
        return self._answer


@dataclass
class Scenario:
    name: str
    intent: str
    sqls: list[str]
    answer: str = "Resposta redigida pelo LLM."
    catalog: SchemaCatalog = field(default_factory=lambda: NON_EMPTY_CATALOG)
    db_rows: list[dict] = field(default_factory=list)
    db_raises: bool = False


@dataclass(frozen=True)
class Snapshot:
    intent: str | None
    sql: str
    answer: str
    chart_present: bool
    path: tuple[str, ...]


class FakeDatabase:
    def __init__(self, scenario: Scenario) -> None:
        self._scenario = scenario

    async def estimate_cost(self, _sql: str) -> float:
        return 0.0

    async def execute_query(self, _sql: str) -> list[dict]:
        if self._scenario.db_raises:
            raise RuntimeError("simulated execution failure")
        return self._scenario.db_rows


def _build_deps(scenario: Scenario) -> AgentDeps:
    llm = FakeLLMClient(intent=scenario.intent, sqls=scenario.sqls, answer=scenario.answer)
    return AgentDeps(
        settings=make_settings(),
        db=FakeDatabase(scenario),
        schema_catalog_provider=lambda: scenario.catalog,
        llm=llm,
    )


_NODE_NAMES = frozenset(
    {
        "classify_intent",
        "retrieve_schema",
        "generate_sql",
        "validate_sql",
        "repair_sql",
        "execute_sql",
        "decide_chart",
        "render_chart",
        "compose_answer",
    }
)


async def run_scenario(scenario: Scenario, monkeypatch: Any) -> Snapshot:
    deps = _build_deps(scenario)
    agent = build_graph(deps)

    state = AgentState(question="pergunta de teste", history=[])
    raw_path = await agent.run_with_path(state)
    path = [name for name in raw_path if name in _NODE_NAMES]

    return Snapshot(
        intent=state.intent,
        sql=state.sql,
        answer=state.answer,
        chart_present=state.chart is not None,
        path=tuple(path),
    )

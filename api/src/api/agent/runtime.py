"""Single factory for wiring the agent runtime, shared by the app and eval."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import asyncpg

from api.agent.deps import AgentDeps
from api.agent.graph import CompiledAgent, build_graph
from api.agent.llm import LLMClient
from api.agent.schema_catalog import SchemaCatalog, build_schema_catalog
from api.config import Settings
from api.services.database import Database, build_pool


@dataclass
class Runtime:
    pool: asyncpg.Pool
    schema_catalog: SchemaCatalog
    deps: AgentDeps
    agent: CompiledAgent


async def build_runtime(
    settings: Settings,
    *,
    schema_catalog_provider: Callable[[], SchemaCatalog] | None = None,
) -> Runtime:
    pool = await build_pool(settings.api_reader_dsn, settings.sql_statement_timeout_ms)
    catalog = await build_schema_catalog(pool, settings.dbt_manifest_path)
    llm = LLMClient(settings=settings)
    provider = schema_catalog_provider or (lambda: catalog)
    deps = AgentDeps(
        settings=settings,
        db=Database(pool=pool, settings=settings),
        schema_catalog_provider=provider,
        llm=llm,
    )
    agent = build_graph(deps)
    return Runtime(pool=pool, schema_catalog=catalog, deps=deps, agent=agent)

"""Single factory for wiring the agent runtime, shared by the app and eval."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from api.agent.deps import AgentDeps
from api.agent.graph import CompiledAgent, build_graph
from api.agent.llm import LLMClient
from api.agent.schema_catalog import SchemaCatalog, build_schema_catalog
from api.config import Settings
from api.services.database import Database
from api.services.databricks_sql import DatabricksSqlClient, build_client


@dataclass
class Runtime:
    client: DatabricksSqlClient
    schema_catalog: SchemaCatalog
    deps: AgentDeps
    agent: CompiledAgent


async def build_runtime(
    settings: Settings,
    *,
    schema_catalog_provider: Callable[[], SchemaCatalog] | None = None,
) -> Runtime:
    client = build_client(
        host=settings.databricks_host,
        warehouse_id=settings.databricks_warehouse_id,
        catalog=settings.databricks_catalog,
        token=settings.databricks_token,
    )
    catalog = await build_schema_catalog(client, settings.dbt_manifest_path)
    llm = LLMClient(settings=settings)
    provider = schema_catalog_provider or (lambda: catalog)
    deps = AgentDeps(
        settings=settings,
        db=Database(client=client, settings=settings),
        schema_catalog_provider=provider,
        llm=llm,
    )
    agent = build_graph(deps)
    return Runtime(client=client, schema_catalog=catalog, deps=deps, agent=agent)

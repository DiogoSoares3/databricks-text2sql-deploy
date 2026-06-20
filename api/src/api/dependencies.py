from typing import TYPE_CHECKING, Annotated

import asyncpg
from fastapi import Depends, Request

from api.config import Settings, get_settings

if TYPE_CHECKING:
    from api.agent.graph import CompiledAgent
    from api.agent.schema_catalog import SchemaCatalog

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_db_pool(request: Request) -> asyncpg.Pool:
    return request.app.state.db_pool


def get_agent(request: Request) -> "CompiledAgent":
    return request.app.state.agent


def get_schema_catalog(request: Request) -> "SchemaCatalog":
    return request.app.state.schema_catalog


DbPoolDep = Annotated[asyncpg.Pool, Depends(get_db_pool)]
AgentDep = Annotated["CompiledAgent", Depends(get_agent)]
SchemaCatalogDep = Annotated["SchemaCatalog", Depends(get_schema_catalog)]

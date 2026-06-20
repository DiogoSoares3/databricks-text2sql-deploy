from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request

from api.config import Settings, get_settings

if TYPE_CHECKING:
    from api.agent.graph import CompiledAgent
    from api.agent.schema_catalog import SchemaCatalog
    from api.services.databricks_sql import DatabricksSqlClient

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_db_client(request: Request) -> "DatabricksSqlClient":
    return request.app.state.db_client


def get_agent(request: Request) -> "CompiledAgent":
    return request.app.state.agent


def get_schema_catalog(request: Request) -> "SchemaCatalog":
    return request.app.state.schema_catalog


DbClientDep = Annotated["DatabricksSqlClient", Depends(get_db_client)]
AgentDep = Annotated["CompiledAgent", Depends(get_agent)]
SchemaCatalogDep = Annotated["SchemaCatalog", Depends(get_schema_catalog)]

"""Shared deps reachable from every node via ``ctx.deps``.

Nodes don't take FastAPI dependencies directly — the graph is compiled once at
startup, so the surrounding container hands it everything it needs here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from api.agent.ports import DatabasePort, LLMPort
from api.agent.schema_catalog import SchemaCatalog
from api.config import Settings


@dataclass
class AgentDeps:
    settings: Settings
    db: DatabasePort
    schema_catalog_provider: Callable[[], SchemaCatalog]
    llm: LLMPort

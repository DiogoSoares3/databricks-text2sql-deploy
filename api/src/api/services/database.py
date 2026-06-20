"""Read-only gold-schema access for the agent, over a Databricks SQL Warehouse.

The query path is ``DatabricksSqlClient`` (Statement Execution API). This module
adds the resilience harness — an absolute-TTL cache, connection retry, and a
breaker — around it, matching the LLM client's transient/fatal split: a syntax
error (``QueryExecutionError``) is deterministic and never retried, while a
transport failure (``TransientDBError``) is retried and tracked by the breaker.

Read-only is enforced two ways, as before: ``sql_guard`` (SELECT-only, gold-only)
is the first line; the warehouse identity's Unity Catalog grants (``SELECT`` on
``gold`` only, for the serving service principal) are the second.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pyresilience import CacheConfig, CircuitBreakerConfig, RetryConfig, resilient

from api.config import Settings
from api.services.databricks_sql import DatabricksSqlClient, TransientDBError

_RETRYABLE_DB: tuple[type[BaseException], ...] = (TransientDBError,)

_Executor = Callable[[DatabricksSqlClient, str], Awaitable[list[dict[str, Any]]]]


async def _fetch(client: DatabricksSqlClient, sql: str) -> list[dict[str, Any]]:
    return await client.fetch(sql)


def _build_executor(settings: Settings) -> _Executor:
    """Wrap the raw fetch with cache (absolute TTL, keyed on client+sql),
    transport-only retry, and a lightweight breaker — built once from settings."""
    db = settings.db
    decorator = resilient(
        cache=CacheConfig(ttl=db.cache_ttl_seconds, max_size=db.cache_max_size),
        retry=RetryConfig(max_attempts=db.retry_max_attempts, delay=0.5, retry_on=_RETRYABLE_DB),
        circuit_breaker=CircuitBreakerConfig(
            failure_threshold=db.circuit_failure_threshold,
            recovery_timeout=db.circuit_recovery_seconds,
            error_types=_RETRYABLE_DB,
        ),
    )
    return decorator(_fetch)


@dataclass
class Database:
    """Read-only gold-schema data access bound to one SQL-Warehouse client.

    The resilient executor (cache + transport-retry + breaker) is built once at
    construction, so its cache/breaker state is shared across the app's lifetime
    through the single instance held on ``app.state``.
    """

    client: DatabricksSqlClient
    settings: Settings
    _execute: _Executor = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.settings.db.resilience_enabled:
            self._execute = _build_executor(self.settings)
        else:
            self._execute = _fetch

    async def execute_query(self, sql: str) -> list[dict[str, Any]]:
        return await self._execute(self.client, sql)

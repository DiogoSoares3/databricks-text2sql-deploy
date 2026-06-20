"""Async PostgreSQL access for the text-to-SQL agent.

The pool connects as a read-only role (``api_reader``) so that even if the
agent generates a destructive statement the database refuses it. The SQL guard
in ``agent/sql_guard.py`` is the first line of defence; this role is the second.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import asyncpg
import asyncpg.exceptions as pg_exc
from pyresilience import CacheConfig, CircuitBreakerConfig, RetryConfig, resilient

from api.config import Settings

_RETRYABLE_DB: tuple[type[BaseException], ...] = (
    pg_exc.PostgresConnectionError,
    pg_exc.InterfaceError,
    pg_exc.CannotConnectNowError,
    pg_exc.TooManyConnectionsError,
)

_Executor = Callable[[asyncpg.Pool, str], Awaitable[list[dict[str, Any]]]]


async def _fetch(pool: asyncpg.Pool, sql: str) -> list[dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(sql)
        return [dict(row) for row in rows]


def _build_executor(settings: Settings) -> _Executor:
    """Wrap the raw fetch with cache (absolute TTL, keyed on pool+sql),
    connection-only retry, and a lightweight breaker — built once from settings."""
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


async def build_pool(dsn: str, statement_timeout_ms: int) -> asyncpg.Pool:
    async def _init(conn: asyncpg.Connection) -> None:
        await conn.execute(f"SET statement_timeout = {int(statement_timeout_ms)}")
        await conn.execute("SET default_transaction_read_only = on")

    return await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=8, init=_init)


@dataclass
class Database:
    """Read-only gold-schema data access bound to one pool.

    The resilient executor (cache + connection-retry + breaker) is built once at
    construction from settings, so its cache/breaker state is shared across the
    app's lifetime through the single instance held on ``app.state``.
    """

    pool: asyncpg.Pool
    settings: Settings
    _execute: _Executor = field(init=False, repr=False)

    def __post_init__(self) -> None:
        resilient_enabled = self.settings.db.resilience_enabled
        self._execute = _build_executor(self.settings) if resilient_enabled else _fetch

    async def execute_query(self, sql: str) -> list[dict[str, Any]]:
        return await self._execute(self.pool, sql)

    async def estimate_cost(self, sql: str) -> float:
        """Planner-estimated total cost of ``sql`` via EXPLAIN — no execution.

        ``sql`` is already validated/normalized by ``sql_guard`` (single gold-only
        SELECT), so interpolating it into EXPLAIN is safe (EXPLAIN cannot take the
        statement as a bind parameter).
        """
        async with self.pool.acquire() as conn:
            raw = await conn.fetchval(f"EXPLAIN (FORMAT JSON) {sql}")
        plan = json.loads(raw) if isinstance(raw, str) else raw
        return float(plan[0]["Plan"]["Total Cost"])

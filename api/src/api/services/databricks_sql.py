"""Thin async wrapper over the Databricks SQL Statement Execution API.

Replaces direct asyncpg access: the agent reads ``gold`` from a serverless SQL
Warehouse instead of Postgres. The Statement Execution API needs no driver in the
serving container — a plain REST call through the Databricks SDK, run off the event
loop with ``asyncio.to_thread``.

The API returns every value as a string in ``result.data_array`` with the column
types in ``manifest.schema.columns``; ``_cast_row`` maps them back to Python types
so downstream charting/JSON behaves like the old asyncpg path. A FAILED statement
raises ``QueryExecutionError`` (deterministic — never retried); transport failures
raise ``TransientDBError`` (retried + tracked by the breaker, mirroring the LLM client).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

logger = logging.getLogger(__name__)

_TERMINAL = {
    StatementState.SUCCEEDED,
    StatementState.FAILED,
    StatementState.CANCELED,
    StatementState.CLOSED,
}

# Integer-ish and float-ish Databricks type names (manifest ``type_name``).
_INT_TYPES = frozenset({"BYTE", "SHORT", "INT", "INTEGER", "LONG", "BIGINT"})
_FLOAT_TYPES = frozenset({"FLOAT", "DOUBLE", "DECIMAL", "NUMERIC"})


class QueryExecutionError(Exception):
    """The warehouse rejected the statement (syntax/semantic error). Not retryable."""


class TransientDBError(Exception):
    """A transport/availability failure reaching the warehouse. Retryable."""


def _cast(value: str | None, type_name: str) -> Any:
    if value is None:
        return None
    if type_name in _INT_TYPES:
        try:
            return int(value)
        except ValueError:
            return value
    if type_name in _FLOAT_TYPES:
        try:
            return float(value)
        except ValueError:
            return value
    if type_name == "BOOLEAN":
        return value.lower() == "true"
    return value  # STRING/DATE/TIMESTAMP/etc. stay as strings (JSON-serializable)


@dataclass
class DatabricksSqlClient:
    workspace: WorkspaceClient
    warehouse_id: str
    catalog: str
    poll_timeout_seconds: float = 55.0

    def _run(self, sql: str) -> list[dict[str, Any]]:
        try:
            resp = self.workspace.statement_execution.execute_statement(
                statement=sql,
                warehouse_id=self.warehouse_id,
                catalog=self.catalog,
                wait_timeout="50s",
            )
            deadline = time.monotonic() + self.poll_timeout_seconds
            while resp.status and resp.status.state not in _TERMINAL:
                if not resp.statement_id:
                    raise TransientDBError("statement is pending but has no id to poll")
                if time.monotonic() > deadline:
                    raise TransientDBError("statement did not finish before poll timeout")
                time.sleep(1.0)
                resp = self.workspace.statement_execution.get_statement(resp.statement_id)
        except (QueryExecutionError, TransientDBError):
            raise
        except Exception as exc:  # SDK transport / auth / network failure
            raise TransientDBError(str(exc)) from exc

        state = resp.status.state if resp.status else None
        if state != StatementState.SUCCEEDED:
            detail = resp.status.error.message if resp.status and resp.status.error else state
            raise QueryExecutionError(f"query failed ({state}): {detail}")

        return _rows(resp)

    async def fetch(self, sql: str) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._run, sql)


def _rows(resp: Any) -> list[dict[str, Any]]:
    manifest = resp.manifest
    result = resp.result
    if not manifest or not manifest.schema or not manifest.schema.columns:
        return []
    columns = [(c.name, (c.type_name.value if c.type_name else "STRING")) for c in
               manifest.schema.columns]
    data = (result.data_array if result and result.data_array else []) or []
    return [
        {
            name: _cast(value, type_name)
            for (name, type_name), value in zip(columns, row, strict=False)
        }
        for row in data
    ]


def build_client(
    *, host: str, warehouse_id: str, catalog: str, token: str | None
) -> DatabricksSqlClient:
    workspace = WorkspaceClient(host=host, token=token) if token else WorkspaceClient(host=host)
    return DatabricksSqlClient(workspace=workspace, warehouse_id=warehouse_id, catalog=catalog)

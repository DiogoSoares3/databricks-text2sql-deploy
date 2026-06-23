"""Hybrid schema catalog: live Unity Catalog introspection + dbt manifest descriptions.

Built at startup and rebuilt on a TTL by ``main.lifespan`` (``Settings.schema_refresh_seconds``).
Provides ``as_prompt_context()`` which renders the gold tables as a compact
markdown block for the SQL-gen node.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from api.agent.sql_guard import GOLD_SCHEMA
from api.services.databricks_sql import DatabricksSqlClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    data_type: str
    description: str = ""


@dataclass(frozen=True)
class TableInfo:
    name: str
    description: str
    columns: tuple[ColumnInfo, ...]


@dataclass
class SchemaCatalog:
    tables: tuple[TableInfo, ...] = field(default_factory=tuple)

    @property
    def is_empty(self) -> bool:
        return len(self.tables) == 0

    def as_prompt_context(self) -> str:
        if self.is_empty:
            return "(no tables available in the gold schema)"
        blocks: list[str] = []
        for table in self.tables:
            header = f"### gold.{table.name}"
            if table.description:
                header += f" — {table.description}"
            cols = "\n".join(
                f"- `{c.name}` ({c.data_type})" + (f" — {c.description}" if c.description else "")
                for c in table.columns
            )
            blocks.append(f"{header}\n{cols}")
        return "\n\n".join(blocks)


async def _introspect(client: DatabricksSqlClient) -> dict[str, list[ColumnInfo]]:
    """List the gold tables + columns over the SQL warehouse (``SHOW TABLES`` +
    ``DESCRIBE``). This path needs only ``USE CATALOG``/``USE SCHEMA``/``SELECT``
    on ``gold`` — the grants the serving identity holds. We avoid both the SQL
    ``information_schema`` (backed by the reserved ``system`` catalog) and the UC
    REST API (the model-serving token is resource-scoped and lacks catalog browse)."""
    table_rows = await client.fetch(f"SHOW TABLES IN {client.catalog}.{GOLD_SCHEMA}")
    out: dict[str, list[ColumnInfo]] = {}
    for tr in table_rows:
        name = str(tr.get("tableName") or "")
        if not name or tr.get("isTemporary"):
            continue
        described = await client.fetch(f"DESCRIBE TABLE {client.catalog}.{GOLD_SCHEMA}.{name}")
        cols: list[ColumnInfo] = []
        for d in described:
            col = str(d.get("col_name") or "").strip()
            if not col or col.startswith("#"):  # partition/metadata section — stop
                break
            cols.append(ColumnInfo(name=col, data_type=str(d.get("data_type") or "")))
        out[name] = cols
    return out


def _load_dbt_descriptions(manifest_path: str) -> dict[str, dict]:
    """Returns {table_name: {"description": str, "columns": {col: desc}}}."""
    path = Path(manifest_path)
    if not path.exists():
        logger.info("dbt manifest not found at %s — skipping descriptions", manifest_path)
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("failed to read dbt manifest at %s: %s", manifest_path, exc)
        return {}

    out: dict[str, dict] = {}
    for node in data.get("nodes", {}).values():
        if node.get("resource_type") != "model" or node.get("schema") != GOLD_SCHEMA:
            continue
        name = node.get("alias") or node.get("name")
        columns = {
            col_name: col.get("description", "")
            for col_name, col in node.get("columns", {}).items()
        }
        out[name] = {"description": node.get("description", ""), "columns": columns}
    return out


async def build_schema_catalog(
    client: DatabricksSqlClient, manifest_path: str
) -> SchemaCatalog:
    introspected = await _introspect(client)
    dbt_meta = _load_dbt_descriptions(manifest_path)

    tables: list[TableInfo] = []
    for table_name, cols in sorted(introspected.items()):
        meta = dbt_meta.get(table_name, {})
        col_descriptions: dict[str, str] = meta.get("columns", {})
        columns = tuple(
            ColumnInfo(
                name=c.name,
                data_type=c.data_type,
                description=col_descriptions.get(c.name, ""),
            )
            for c in cols
        )
        tables.append(
            TableInfo(
                name=table_name,
                description=meta.get("description", ""),
                columns=columns,
            )
        )

    catalog = SchemaCatalog(tables=tuple(tables))
    logger.info("schema catalog built (%d gold tables)", len(catalog.tables))
    return catalog

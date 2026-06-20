"""Hybrid schema catalog: live Unity Catalog introspection + dbt manifest descriptions.

Built once at startup and refreshed on a TTL. Provides ``as_prompt_context()``
which renders the gold tables as a compact markdown block for the SQL-gen node.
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
    sql = f"""
        SELECT table_name, column_name, data_type
        FROM {client.catalog}.information_schema.columns
        WHERE table_schema = '{GOLD_SCHEMA}'
        ORDER BY table_name, ordinal_position
    """
    rows = await client.fetch(sql)
    out: dict[str, list[ColumnInfo]] = {}
    for row in rows:
        out.setdefault(row["table_name"], []).append(
            ColumnInfo(name=row["column_name"], data_type=row["data_type"])
        )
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

"""Unit tests for the schema catalog: dbt-manifest parse, merge, prompt rendering."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from api.agent.schema_catalog import (
    ColumnInfo,
    SchemaCatalog,
    TableInfo,
    _load_dbt_descriptions,
    build_schema_catalog,
)


def test_load_dbt_descriptions_filters_gold_models(tmp_path: Path) -> None:
    manifest = {
        "nodes": {
            "model.p.gold_matricula": {
                "resource_type": "model",
                "schema": "gold",
                "alias": "gold_matricula",
                "description": "Matrículas por ano",
                "columns": {"ano": {"description": "ano letivo"}},
            },
            "model.p.silver_x": {
                "resource_type": "model",
                "schema": "silver",
                "name": "silver_x",
                "columns": {},
            },
        }
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))

    out = _load_dbt_descriptions(str(path))
    assert set(out) == {"gold_matricula"}
    assert out["gold_matricula"]["description"] == "Matrículas por ano"
    assert out["gold_matricula"]["columns"]["ano"] == "ano letivo"


def test_load_dbt_descriptions_missing_file_returns_empty() -> None:
    assert _load_dbt_descriptions("/nonexistent/manifest.json") == {}


def test_as_prompt_context_empty() -> None:
    assert "no tables" in SchemaCatalog().as_prompt_context()


def test_as_prompt_context_renders_tables_and_columns() -> None:
    catalog = SchemaCatalog(
        tables=(
            TableInfo(
                name="gold_matricula",
                description="Matrículas",
                columns=(ColumnInfo("ano", "integer", "ano letivo"),),
            ),
        )
    )
    ctx = catalog.as_prompt_context()
    assert "### gold.gold_matricula — Matrículas" in ctx
    assert "`ano` (integer) — ano letivo" in ctx


class _FakeConn:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    async def fetch(self, _sql: str) -> list[dict]:
        return self._rows


class _FakePool:
    """Minimal asyncpg.Pool stand-in: only ``acquire()`` is exercised."""

    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    @asynccontextmanager
    async def acquire(self):
        yield _FakeConn(self._rows)


async def test_build_schema_catalog_merges_introspection_with_dbt(tmp_path: Path) -> None:
    rows = [
        {"table_name": "gold_matricula", "column_name": "ano", "data_type": "integer"},
        {"table_name": "gold_matricula", "column_name": "total", "data_type": "bigint"},
    ]
    manifest = {
        "nodes": {
            "model.p.gold_matricula": {
                "resource_type": "model",
                "schema": "gold",
                "alias": "gold_matricula",
                "description": "Matrículas",
                "columns": {"ano": {"description": "ano letivo"}},
            }
        }
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))

    catalog = await build_schema_catalog(_FakePool(rows), str(path))

    assert len(catalog.tables) == 1
    table = catalog.tables[0]
    assert table.description == "Matrículas"
    cols = {c.name: c for c in table.columns}
    assert cols["ano"].description == "ano letivo"
    assert cols["total"].description == ""

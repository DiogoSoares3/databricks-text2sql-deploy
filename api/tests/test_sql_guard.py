"""Unit tests for the deterministic SQL guard."""

from __future__ import annotations

import pytest

from api.agent.sql_guard import SQL_DEFAULT_LIMIT, guard


def test_valid_select_passes_and_keeps_existing_limit() -> None:
    result = guard("SELECT ano, total FROM gold.gold_matricula LIMIT 10")
    assert result.ok
    assert "LIMIT 10" in result.sql.upper()


def test_missing_limit_is_injected() -> None:
    result = guard("SELECT ano FROM gold.gold_matricula")
    assert result.ok
    assert f"LIMIT {SQL_DEFAULT_LIMIT}" in result.sql.upper()


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO gold.t (a) VALUES (1)",
        "UPDATE gold.t SET a = 1",
        "DELETE FROM gold.t",
        "DROP TABLE gold.t",
        "CREATE TABLE gold.t (a int)",
        "TRUNCATE gold.t",
    ],
)
def test_non_select_statements_are_rejected(sql: str) -> None:
    assert not guard(sql).ok


def test_multiple_statements_rejected() -> None:
    result = guard("SELECT 1 FROM gold.t; SELECT 2 FROM gold.t")
    assert not result.ok
    assert "exactly one statement" in result.errors[0]


def test_non_gold_schema_rejected() -> None:
    result = guard("SELECT * FROM bronze.raw_matricula")
    assert not result.ok
    assert any("gold." in e for e in result.errors)


def test_unqualified_table_rejected() -> None:
    result = guard("SELECT * FROM matricula")
    assert not result.ok


def test_table_less_select_rejected() -> None:
    result = guard("SELECT pg_sleep(9)")
    assert not result.ok
    assert any("at least one" in e for e in result.errors)


def test_unparseable_sql_returns_parse_error() -> None:
    result = guard("SELECT FROM WHERE )(")
    assert not result.ok

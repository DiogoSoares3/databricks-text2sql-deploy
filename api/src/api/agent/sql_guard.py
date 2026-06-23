"""Deterministic SQL safety + normalization for the text-to-SQL agent.

The agent's database role is read-only, but the guard is the first defence:
it parses with sqlglot, enforces SELECT-only against the ``gold`` schema, and
injects a LIMIT if one is missing.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# The only schema the agent may read — the elt/ → api/ contract (see root
# CLAUDE.md). Imported by schema_catalog (introspection) and config (as the
# sql_default_limit default), so both share this module's single definition.
GOLD_SCHEMA = "gold"
SQL_DEFAULT_LIMIT = 1000

_FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.TruncateTable,
    exp.Command,
)


@dataclass(frozen=True)
class GuardResult:
    sql: str
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def guard(raw_sql: str, default_limit: int = SQL_DEFAULT_LIMIT) -> GuardResult:
    errors: list[str] = []

    try:
        statements = sqlglot.parse(raw_sql, dialect="databricks")
    except sqlglot.errors.ParseError as exc:
        return GuardResult(sql=raw_sql, errors=(f"sql parse error: {exc}",))

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        return GuardResult(
            sql=raw_sql,
            errors=(f"expected exactly one statement, got {len(statements)}",),
        )

    tree = statements[0]
    if not isinstance(tree, exp.Select):
        errors.append(f"root statement must be SELECT, got {type(tree).__name__}")

    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            errors.append(f"forbidden statement type: {type(node).__name__}")

    tables = list(tree.find_all(exp.Table))

    if not tables:
        errors.append(f"query must read from at least one `{GOLD_SCHEMA}.` table")

    for table in tables:
        schema = table.args.get("db") or table.args.get("catalog")
        schema_name = schema.name if schema else None
        if schema_name != GOLD_SCHEMA:
            table_sql = table.sql(dialect="databricks")
            errors.append(f"table `{table_sql}` must be qualified with `{GOLD_SCHEMA}.`")

    if errors:
        return GuardResult(sql=raw_sql, errors=tuple(errors))

    if not tree.args.get("limit"):
        tree = tree.limit(default_limit)

    return GuardResult(sql=tree.sql(dialect="databricks"), errors=())

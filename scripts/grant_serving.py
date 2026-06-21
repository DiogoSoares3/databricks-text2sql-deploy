"""Grant the agent's serving service principal read access to ``gold``.

Model Serving runs the agent under an automatically-provisioned **service
principal** (not the endpoint creator). The logged ``resources`` let it *use* the
SQL warehouse, but querying ``gold`` still needs Unity Catalog grants — this is
the ``api_reader`` SELECT-on-gold grant deferred since Phase 2, now bound to the
real serving identity.

The principal is auto-discovered from the warehouse query history (the SP's first
call fails with INSUFFICIENT_PERMISSIONS until this runs), or pass ``--principal``
explicitly. Read-only by design: USE CATALOG + USE SCHEMA + SELECT on ``gold``,
nothing on ``bronze``/``silver``.

Run (from repo root, after deploy_serving.py and one endpoint query):
    cd api && uv run python ../scripts/grant_serving.py
    cd api && uv run python ../scripts/grant_serving.py --principal <application-id>
"""

from __future__ import annotations

import argparse
import logging
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("grant_serving")


def _run(w: WorkspaceClient, warehouse_id: str, sql: str) -> tuple[str, list[list[str]]]:
    r = w.statement_execution.execute_statement(warehouse_id=warehouse_id, statement=sql,
                                                wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status.error else str(r.status.state))
    rows = r.result.data_array if r.result else None
    return str(r.status.state), [list(row) for row in rows or []]


def _discover_principal(w: WorkspaceClient, warehouse_id: str) -> str | None:
    """The SP whose recent statement failed for lack of catalog access."""
    sql = """SELECT executed_by FROM system.query.history
    WHERE start_time > current_timestamp() - INTERVAL 24 HOURS
      AND (error_message ILIKE '%USE CATALOG%' OR error_message ILIKE '%BROWSE%')
    ORDER BY start_time DESC LIMIT 1"""
    try:
        _, rows = _run(w, warehouse_id, sql)
        return rows[0][0] if rows else None
    except Exception as exc:
        logger.warning("could not query history for the serving principal: %s", exc)
        return None


def _probe(w: WorkspaceClient, endpoint: str) -> None:
    """Send one request so the (rotating) serving SP runs a statement and — when
    it still lacks grants — fails, surfacing its id in query history. Needed in CI:
    right after a deploy there is no prior failed query to discover from."""
    try:
        w.api_client.do("POST", f"/serving-endpoints/{endpoint}/invocations",
                        body={"messages": [{"role": "user", "content": "ping"}]})
    except Exception as exc:  # expected before grants exist
        logger.info("probe to %s failed as expected (used only to surface the SP): %s",
                    endpoint, str(exc).splitlines()[0][:80])


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=settings.databricks_catalog)
    parser.add_argument("--principal", default=None,
                        help="Serving SP application id (auto-discovered from history if omitted)")
    parser.add_argument("--endpoint", default=None,
                        help="Endpoint to probe when no principal found")
    args = parser.parse_args()

    w = WorkspaceClient()
    wid = settings.databricks_warehouse_id
    principal = args.principal or _discover_principal(w, wid)
    if not principal:
        # Fresh deploy: no failed query to discover from yet. Probe the endpoint
        # (its SP fails for lack of grants), then re-discover from the new failure.
        env = args.catalog.removeprefix("text2sql_") or "dev"
        endpoint = args.endpoint or f"text2sql-agent-{env}"
        logger.info("no principal in history — probing %s to surface it", endpoint)
        _probe(w, endpoint)
        time.sleep(20)
        principal = _discover_principal(w, wid)
    if not principal:
        logger.error("no serving principal found — deploy the endpoint first, or pass --principal")
        return 1

    logger.info("granting read access on %s.gold to `%s`", args.catalog, principal)
    for stmt in (
        f"GRANT USE CATALOG ON CATALOG {args.catalog} TO `{principal}`",
        # BROWSE lets the agent enumerate gold tables (SHOW TABLES) without data access.
        f"GRANT BROWSE ON CATALOG {args.catalog} TO `{principal}`",
        f"GRANT USE SCHEMA ON SCHEMA {args.catalog}.gold TO `{principal}`",
        f"GRANT SELECT ON SCHEMA {args.catalog}.gold TO `{principal}`",
    ):
        _run(w, wid, stmt)
        logger.info("ok: %s", stmt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

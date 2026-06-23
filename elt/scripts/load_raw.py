"""Load raw CSVs into the bronze layer of a Unity Catalog medallion.

Mirrors the medallion contract: each CSV becomes a bronze Delta table with the
source columns as-is (all strings — silver does the typing), plus `_source_file`
and `_loaded_at`. Files are staged to a UC Volume and ingested with `read_files`
on the serverless SQL Warehouse; large files are sampled (header + first N rows)
to stay within Free-Edition limits.

Auth comes from the Databricks SDK's unified resolution (the CLI's OAuth session
or DATABRICKS_HOST/DATABRICKS_TOKEN). Idempotent: CREATE OR REPLACE per table.

Env:
  DBT_CATALOG               target catalog (default text2sql_dev)
  DATABRICKS_WAREHOUSE_ID   serverless SQL Warehouse id (default the dev warehouse)
  SAMPLE_MAX_ROWS           row cap applied to files above SAMPLE_THRESHOLD_MB (default 100000)
  SAMPLE_THRESHOLD_MB       only files larger than this are sampled (default 100)
"""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

RAW_DATA_DIR = Path(__file__).parent.parent / "data" / "raw"

CATALOG = os.environ.get("DBT_CATALOG", "text2sql_dev")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "REDACTED_WAREHOUSE_ID")
BRONZE_SCHEMA = "bronze"
VOLUME = "raw"
SAMPLE_MAX_ROWS = int(os.environ.get("SAMPLE_MAX_ROWS", "100000"))
SAMPLE_THRESHOLD_BYTES = int(os.environ.get("SAMPLE_THRESHOLD_MB", "100")) * 1024 * 1024

VOLUME_ROOT = f"/Volumes/{CATALOG}/{BRONZE_SCHEMA}/{VOLUME}"


def _run_sql(w: WorkspaceClient, statement: str) -> None:
    resp = w.statement_execution.execute_statement(
        statement=statement, warehouse_id=WAREHOUSE_ID, wait_timeout="50s"
    )
    state = resp.status.state if resp.status else None
    if state != StatementState.SUCCEEDED:
        detail = resp.status.error.message if resp.status and resp.status.error else state
        raise RuntimeError(f"statement failed ({state}): {detail}")


def _staged_bytes(csv_path: Path) -> bytes:
    """Full file bytes, or a byte-exact sample (header + first N rows) for large files."""
    if csv_path.stat().st_size <= SAMPLE_THRESHOLD_BYTES:
        return csv_path.read_bytes()
    logger.info("  amostrando %s (> %d MB) para %s linhas",
                csv_path.name, SAMPLE_THRESHOLD_BYTES // (1024 * 1024), f"{SAMPLE_MAX_ROWS:,}")
    lines: list[bytes] = []
    with csv_path.open("rb") as fh:
        for i, line in enumerate(fh):
            if i > SAMPLE_MAX_ROWS:  # 1 header + SAMPLE_MAX_ROWS data rows
                break
            lines.append(line)
    return b"".join(lines)


def load_csv_to_bronze(w: WorkspaceClient, csv_path: Path, table_name: str) -> None:
    target = f"{VOLUME_ROOT}/{csv_path.name}"
    logger.info("Carregando %s → %s.%s.%s", csv_path.name, CATALOG, BRONZE_SCHEMA, table_name)

    w.files.upload(target, io.BytesIO(_staged_bytes(csv_path)), overwrite=True)

    _run_sql(w, (
        f"CREATE OR REPLACE TABLE {CATALOG}.{BRONZE_SCHEMA}.{table_name} AS "
        f"SELECT *, '{csv_path.name}' AS _source_file, current_timestamp() AS _loaded_at "
        f"FROM read_files('{target}', format => 'csv', sep => ';', header => true, "
        f"inferColumnTypes => false, encoding => 'UTF-8')"
    ))


def main() -> None:
    csv_files = sorted(RAW_DATA_DIR.glob("*.csv"))
    if not csv_files:
        logger.warning("Nenhum CSV encontrado em %s", RAW_DATA_DIR)
        return

    w = WorkspaceClient()
    logger.info("Catálogo %s | warehouse %s", CATALOG, WAREHOUSE_ID)
    _run_sql(w, f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{BRONZE_SCHEMA}")
    _run_sql(w, f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{BRONZE_SCHEMA}.{VOLUME}")

    for csv_path in csv_files:
        table_name = csv_path.stem.lower().replace("-", "_")
        load_csv_to_bronze(w, csv_path, table_name)

    logger.info("=== VERIFICAÇÃO FINAL ===")
    for csv_path in csv_files:
        table_name = csv_path.stem.lower().replace("-", "_")
        resp = w.statement_execution.execute_statement(
            statement=f"SELECT count(*) FROM {CATALOG}.{BRONZE_SCHEMA}.{table_name}",
            warehouse_id=WAREHOUSE_ID, wait_timeout="50s",
        )
        count = resp.result.data_array[0][0] if resp.result and resp.result.data_array else "?"
        logger.info("  %s.%s: %s linhas", BRONZE_SCHEMA, table_name, count)

    logger.info("✅ Ingestão bronze concluída!")


if __name__ == "__main__":
    main()

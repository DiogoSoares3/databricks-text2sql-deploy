
import os
import logging
from datetime import datetime, timezone
from pathlib import Path

import polars as pl
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

RAW_DATA_DIR = Path(__file__).parent.parent / "data" / "raw"


def load_csv_to_bronze(csv_path: Path, table_name: str, database_url: str) -> None:
    logger.info("Lendo %s...", csv_path.name)
    df = pl.read_csv(
        csv_path,
        separator=';',
        encoding='utf-8-sig',
        ignore_errors=True,
        infer_schema_length=0,
    )
    logger.info("  → %s linhas | %d colunas", f"{len(df):,}", df.width)

    df = df.with_columns(
        pl.lit(csv_path.name).alias("_source_file"),
        pl.lit(datetime.now(timezone.utc)).alias("_loaded_at"),
    )

    engine = create_engine(database_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS bronze"))

            df.write_database(
                table_name=f"bronze.{table_name}",
                connection=conn,
                if_table_exists='replace',
            )

        logger.info("  ✅ bronze.%s carregada! (%s linhas)", table_name, f"{len(df):,}")
    except Exception:
        logger.exception("Falha ao carregar %s em bronze.%s", csv_path.name, table_name)
        raise
    finally:
        engine.dispose()


def main() -> None:
    database_url = os.environ["DATABASE_URL"]
    logger.info("Iniciando carga de %s", RAW_DATA_DIR)

    csv_files = list(RAW_DATA_DIR.glob("*.csv"))
    if not csv_files:
        logger.warning("Nenhum CSV encontrado em %s", RAW_DATA_DIR)
        return

    for csv_path in csv_files:
        table_name = csv_path.stem.lower().replace("-", "_") 
        logger.info("Carregando %s → bronze.%s", csv_path.name, table_name)
        load_csv_to_bronze(csv_path, table_name, database_url)

    engine = create_engine(database_url)
    logger.info("=== VERIFICAÇÃO FINAL ===")
    with engine.connect() as conn:
        for csv_path in csv_files:
            table_name = csv_path.stem.lower().replace("-", "_")  
            count = conn.execute(
                text(f"SELECT COUNT(*) FROM bronze.{table_name}")
            ).fetchone()[0]
            logger.info("  bronze.%s: %s linhas", table_name, f"{count:,}")
    engine.dispose()

    logger.info("✅ Ingestão bronze concluída!")


if __name__ == "__main__":
    main()


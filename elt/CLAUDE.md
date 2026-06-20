# CLAUDE.md — ELT Pipeline

Guidelines for the ELT project: Python data loading + dbt transforms on Databricks (Unity Catalog medallion).

> Migrated from PostgreSQL to **Databricks** (`databricks-impl` branch). See
> `docs/databricks-migration-plan.md`. The medallion lives in a per-environment
> Unity Catalog catalog (`text2sql_{dev,hml,prod}`), built on a serverless SQL
> Warehouse; the catalog is the env boundary, schema names stay `bronze`/`silver`/`gold`.

## Stack

- Python managed with `uv`. Run the loader via `uv run python scripts/load_raw.py`.
- dbt Core with the **`databricks`** adapter (`dbt-databricks`). Run with `--project-dir dbt_es --profiles-dir dbt_es`; the target catalog comes from `DBT_CATALOG` and auth from `DATABRICKS_TOKEN` (mint a short-lived OAuth token with `databricks auth token`).
- Unity Catalog with three schemas per catalog: `bronze`, `silver`, `gold`. Spark SQL dialect (backtick identifiers, `to_date(..., 'dd/MM/yyyy')`, 3-arg `regexp_replace`, `::int`/`::decimal`/`::double` casts).

## Medallion Architecture

- **bronze**: raw data as-is, ingested by `load_raw.py` — CSVs are staged to a UC Volume (`<catalog>.bronze.raw`) and loaded with `read_files` (all columns as strings), plus `_source_file` and `_loaded_at`. Large files are sampled (header + first N rows). No transformations.
- **silver**: cleaned, typed, deduplicated. One model per bronze table. Always use `{{ ref() }}` — never raw table names.
- **gold**: business-level views combining silver models. These are queried by the FastAPI agent. Default materialization is `view`; only override to `table` if query performance requires it.

## Raw Loading (`scripts/`)

- `load_raw.py` stages CSVs from `data/raw/` to a UC Volume and creates bronze Delta tables with `read_files` (all columns as strings — silver does the typing). Auth via the Databricks SDK's unified resolution (CLI OAuth or `DATABRICKS_HOST`/`DATABRICKS_TOKEN`); catalog/warehouse from `DBT_CATALOG`/`DATABRICKS_WAREHOUSE_ID`.
- Never write per-column DDL for bronze — `read_files` infers columns from the CSV header.
- Idempotent: `CREATE OR REPLACE TABLE` per file. Running it twice produces the same result.
- Large files (> `SAMPLE_THRESHOLD_MB`) are sampled to `SAMPLE_MAX_ROWS` rows to stay within Free-Edition limits.
- `data/raw/` is gitignored. Place raw CSVs there manually before running the loader.

## dbt Conventions

- Model naming: `bronze_<source>_<table>`, `silver_<domain>_<entity>`, `gold_<business_concept>`.
- Every model must have a YAML entry in `_bronze.yml` / `_silver.yml` / `_gold.yml` with at minimum a `description` and documented primary key column.
- Tests: add `not_null` and `unique` on all primary keys at minimum. Add `accepted_values` and `relationships` as the data is understood.
- Reusable SQL patterns belong in `macros/`, not copy-pasted across models.
- `dbt_project.yml` sets per-layer materialization defaults. Do not override at the model level without a clear reason.
- Schema names are controlled via the `generate_schema_name` macro in `macros/`. Never hardcode schema names as string literals in model SQL.
- `profiles.yml` uses `env_var()` for all credentials — it is safe to commit.

## Do Not

- Put business logic in `load_raw.py` — it loads only.
- Use `seeds/` for large external datasets. Seeds are for small, version-controlled lookup tables only.
- Reference bronze or silver tables directly from gold without `{{ ref() }}`.

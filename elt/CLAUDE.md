# CLAUDE.md — ELT Pipeline

Guidelines for the ELT project: Python data loading scripts + dbt transforms on PostgreSQL.

## Stack

- Python managed with `uv`. Run scripts via `uv run python scripts/load_raw.py`.
- dbt Core with postgres adapter. All dbt commands run from the repo root via `make dbt-run`, or manually with `--project-dir dbt_es --profiles-dir dbt_es`.
- PostgreSQL with three schemas: `bronze`, `silver`, `gold`.

## Medallion Architecture

- **bronze**: raw data as-is, loaded by Python scripts. Tables mirror source CSV columns exactly, plus a `_loaded_at TIMESTAMPTZ` column. No transformations.
- **silver**: cleaned, typed, deduplicated. One model per bronze table. Always use `{{ ref() }}` — never raw table names.
- **gold**: business-level views combining silver models. These are queried by the FastAPI agent. Default materialization is `view`; only override to `table` if query performance requires it.

## Raw Loading (`scripts/`)

- `load_raw.py` reads CSVs from `data/raw/` and bulk-loads them to the `bronze` schema using pandas `to_sql` or psycopg2 COPY.
- Never write SQL DDL manually for bronze tables — infer schema from the CSV.
- Connection string from env var `DATABASE_URL`. Never hardcode credentials.
- Idempotent: truncate-then-load, not append. Running it twice must produce the same result.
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

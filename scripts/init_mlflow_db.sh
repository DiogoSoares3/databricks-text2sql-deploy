#!/bin/bash
# Creates a dedicated database + login role for MLflow's backend store,
# kept separate from the grupo1 database used by dbt (bronze/silver/gold).
# Mounted into the postgres container at /docker-entrypoint-initdb.d/.
set -euo pipefail

: "${MLFLOW_DB_USER:=mlflow}"
: "${MLFLOW_DB_PASSWORD:=mlflow}"
: "${MLFLOW_DB_NAME:=mlflow}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE "${MLFLOW_DB_USER}" WITH LOGIN PASSWORD '${MLFLOW_DB_PASSWORD}';
    CREATE DATABASE "${MLFLOW_DB_NAME}" OWNER "${MLFLOW_DB_USER}";
EOSQL

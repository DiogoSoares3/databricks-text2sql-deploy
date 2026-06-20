FROM python:3.11-slim

WORKDIR /app

# git is required by dbt at runtime
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Install dependencies (cached layer)
COPY pyproject.toml .
RUN uv sync

# Copy project
COPY . .

# Default: load raw data then run all dbt models
CMD ["sh", "-c", "uv run python scripts/load_raw.py && uv run dbt deps --project-dir dbt_es --profiles-dir dbt_es && uv run dbt run --project-dir dbt_es --profiles-dir dbt_es"]

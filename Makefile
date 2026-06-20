.PHONY: up up-infra up-elt up-api up-frontend down logs logs-api logs-elt logs-mlflow \
        load-raw dbt-deps dbt-run dbt-test dbt-docs register-prompts register-judges build-eval-dataset eval api-dev api-test trace-smoke frontend-dev help

COMPOSE = docker compose

# ── Full stack ───────────────────────────────────────────────────────────────
up:
	$(COMPOSE) --profile infra --profile elt --profile api --profile frontend up --build -d

# ── Subset stacks ────────────────────────────────────────────────────────────
up-infra:
	$(COMPOSE) --profile infra up -d

up-elt:
	$(COMPOSE) --profile elt up --build -d

up-api:
	$(COMPOSE) --profile infra --profile api up --build -d

up-frontend:
	$(COMPOSE) --profile infra --profile api --profile frontend up --build -d

# ── Teardown ─────────────────────────────────────────────────────────────────
down:
	$(COMPOSE) --profile infra --profile elt --profile api --profile frontend down

# ── Observability ────────────────────────────────────────────────────────────
logs:
	$(COMPOSE) logs -f

logs-api:
	$(COMPOSE) logs -f api

logs-elt:
	$(COMPOSE) logs -f elt

logs-mlflow:
	$(COMPOSE) logs -f mlflow

# ── ELT commands ─────────────────────────────────────────────────────────────
load-raw:
	$(COMPOSE) run --rm elt uv run python scripts/load_raw.py

dbt-deps:
	$(COMPOSE) run --rm elt uv run dbt deps --project-dir dbt_es --profiles-dir dbt_es

dbt-run: dbt-deps
	$(COMPOSE) run --rm elt uv run dbt run --project-dir dbt_es --profiles-dir dbt_es

dbt-test:
	$(COMPOSE) run --rm elt uv run dbt test --project-dir dbt_es --profiles-dir dbt_es

dbt-docs:
	$(COMPOSE) run --rm elt uv run dbt docs generate --project-dir dbt_es --profiles-dir dbt_es
	$(COMPOSE) run --rm -p 8080:8080 elt uv run dbt docs serve --host 0.0.0.0 --project-dir dbt_es --profiles-dir dbt_es

# ── Agent / MLflow ───────────────────────────────────────────────────────────
# Seed the Prompt Registry, then re-derive the Judges tab from it — judges are
# built from prompts:/...@production, so prompts must register first.
register-prompts:
	$(COMPOSE) run --rm api uv run python /scripts/register_prompts.py
	$(MAKE) register-judges

# Register the LLM judges in the MLflow Judges tab (versioned, visibility only —
# not scheduled, so no online cost). Derived from the registered judge prompts;
# skips cleanly if no JUDGE_LLM_ENDPOINT is set. Re-run to publish a new version.
register-judges:
	$(COMPOSE) run --rm -e OPENAI_API_KEY=$${GATEWAY_API_KEY:-unused} api uv run python /scripts/register_judges.py

DATASET ?= text-to-sql-eval

# Curate a versioned Evaluation Dataset from registered traces (one record per
# session, anchored). Pass options through ARGS, e.g. ARGS="--anchor last-thumbs-down"
build-eval-dataset:
	$(COMPOSE) run --rm api uv run python /scripts/build_dataset.py --dataset $(DATASET) $(ARGS)

# Optional A/B overrides — only injected when set, so plain `make eval` is
# unchanged. Vary ONE per run (model endpoint or prompt alias), keep the dataset
# fixed, then compare the two Evaluation Runs in the MLflow UI.
#   make eval LLM_ENDPOINT_SQL=sql-llm-gpt5-mini   # A/B the SQL-generation model
#   make eval PROMPT_ALIAS=candidate               # A/B a candidate prompt
AB_ENV = $(if $(LLM_ENDPOINT_SQL),-e LLM_ENDPOINT_SQL=$(LLM_ENDPOINT_SQL)) \
         $(if $(LLM_ENDPOINT_SMALL),-e LLM_ENDPOINT_SMALL=$(LLM_ENDPOINT_SMALL)) \
         $(if $(PROMPT_ALIAS),-e PROMPT_ALIAS=$(PROMPT_ALIAS))

# Offline evaluation: re-run the agent over the curated dataset + judge scorers,
# producing an MLflow Evaluation Run. Needs an LLM + judge endpoint configured.
eval:
	$(COMPOSE) run --rm -e LLM_ENABLED=true \
		-e MLFLOW_ENABLE_ASYNC_TRACE_LOGGING=false \
		-e GIT_COMMIT=$$(git rev-parse HEAD 2>/dev/null || echo unknown) \
		$(AB_ENV) \
		api uv run python /scripts/evaluate_agent.py --dataset $(DATASET)

# ── Local dev (no Docker, faster iteration) ──────────────────────────────────
api-dev:
	cd api && PYTHONPATH=src uv run uvicorn api.main:app --reload --port 8000

api-test:
	cd api && PYTHONPATH=src uv run pytest

trace-smoke:
	python3 scripts/trace_smoke_test.py

frontend-dev:
	cd frontend && npm run dev

# ── Help ─────────────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  up              Full stack (infra + elt + api + frontend + postgres)"
	@echo "  up-infra        Postgres + MinIO + MLflow (data/observability plane)"
	@echo "  up-elt          ELT + postgres only"
	@echo "  up-api          API + infra"
	@echo "  up-frontend     Frontend + API + infra + postgres"
	@echo "  down            Stop all containers"
	@echo "  logs            Follow all logs"
	@echo "  logs-api        Follow API logs"
	@echo "  logs-elt        Follow ELT logs"
	@echo "  logs-mlflow     Follow MLflow logs"
	@echo "  load-raw        Run raw CSV loader script"
	@echo "  dbt-deps        Install dbt package dependencies"
	@echo "  dbt-run         Install dbt deps then run all dbt models"
	@echo "  dbt-test        Run all dbt tests"
	@echo "  dbt-docs        Generate and serve dbt docs on :8080"
	@echo "  register-prompts  Seed Prompt Registry from agent/prompts/*.md (+ register judges)"
	@echo "  register-judges   Register/version the LLM judges in the MLflow Judges tab"
	@echo "  build-eval-dataset  Curate a versioned eval dataset from traces (ARGS, e.g. --anchor last-thumbs-down)"
	@echo "  eval            Run offline LLM-as-judge evaluation (A/B: LLM_ENDPOINT_SQL=... or PROMPT_ALIAS=...)"
	@echo "  api-dev         Run API locally with hot reload (no Docker)"
	@echo "  api-test        Run the API test suite (pytest, no Docker)"
	@echo "  trace-smoke     Drive a multi-turn /chat session and print MLflow trace links"
	@echo "  frontend-dev    Run frontend locally (no Docker)"
	@echo ""

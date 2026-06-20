# CLAUDE.md — FastAPI Text-to-SQL Agent

Guidelines for the API project: FastAPI service that translates natural language to SQL and queries the gold layer.

> **Migration in progress (`databricks-impl`):** this agent is being repackaged as an
> MLflow `ChatAgent` on Databricks Model Serving — `LLMClient` → Foundation Model APIs,
> asyncpg → SQL Warehouse (Statement Execution API), `sql_guard` → `databricks` dialect,
> online judging → Lakehouse Monitoring. The pydantic_graph engine is kept. See
> `docs/databricks-migration-plan.md` for the full mapping and phase plan.

## Stack

- Python managed with `uv`. Start locally: `uv run uvicorn api.main:app --reload --port 8000`.
- FastAPI with Pydantic v2 for request/response validation.
- Gold-layer access via the Databricks SQL **Statement Execution API** (`services/databricks_sql.py`, async-wrapped), against a serverless SQL Warehouse in the per-env Unity Catalog. Read-only is enforced by `sql_guard` + the serving identity's UC grants (`SELECT` on `gold`).
- Configuration via `pydantic-settings` reading from environment variables.
- pydantic_graph (`GraphBuilder`) for agent orchestration; PydanticAI for typed LLM structured outputs; `mlflow.pydantic_ai.autolog()` for tracing.
- LLM calls go through the MLflow AI Gateway (OpenAI-compatible base URL).

## Project Layout

- `src/api/` — installable package, prevents accidental relative import issues.
- `routers/` — HTTP layer only: path, method, status codes, request/response types. No business logic here.
- `services/` — entry points called by routers. `sql_agent.answer()` invokes the agent; `chat_mock.py` is the canned fallback toggled by `USE_MOCK_AGENT`.
- `agent/` — pydantic_graph state machine and its helpers.
  - `graph.py` — `build_graph(deps)` registers the `BaseNode` classes with a `GraphBuilder` (edges inferred from each node's return-type union) and returns a `CompiledAgent` (`ainvoke(state)->state`). `runtime.py` wires the full agent runtime (pool→catalog→LLM→graph), shared by the app lifespan and the eval harness.
  - `state.py` — `AgentState` dataclass; one typed instance is mutated in place through the graph.
  - `deps.py` — `AgentDeps` passed to every node via `ctx.deps` (settings, pool, schema-catalog provider, LLM client).
  - `nodes.py` — the 9 nodes as `BaseNode[AgentState, AgentDeps]` subclasses; each `run(ctx)` mutates `ctx.state` and **returns the next node instance** (`End` to finish). Routing is the return type — no string tokens.
  - `sql_guard.py` — deterministic sqlglot-based safety: SELECT-only, gold-schema-only, LIMIT injection.
  - `schema_catalog.py` — hybrid `information_schema` introspection + dbt manifest descriptions.
  - `charting.py` — `bar` / `horizontal_bar` / `line` / `scatter` PNG renderers; mock shares the base64 helper.
  - `llm.py` — `LLMClient` (PydanticAI pointed at the gateway); `outputs.py` — structured output schemas (`IntentResult`/`SqlQuery`/`Verdict`).
  - `prompts.py` + `prompts/*.md` — fetch from MLflow Prompt Registry with repo-file fallback.
- `models/` — Pydantic schemas for request bodies, responses, and errors. No logic — pure data shapes.
- `config.py` — single `Settings` class. Instantiate once via `get_settings()` dependency.
- `dependencies.py` — FastAPI `Depends()` providers: `SettingsDep`, `DbPoolDep`, `AgentDep`, `SchemaCatalogDep`. App-state-backed providers read from `app.state` populated in the lifespan.

## Conventions

- Every endpoint must declare a `response_model`. Never return raw dicts from endpoints.
- HTTP status codes: 200 OK for success, 422 Unprocessable Entity for validation (handled by FastAPI automatically), 500 for unhandled errors.
- All database calls are async. No synchronous database access inside request handlers.
- Errors return a consistent `{ "detail": "..." }` shape using the `ErrorResponse` model.
- Use Python `logging` module, not `print`. Configure log level in `main.py`.
- The SQL agent must only execute queries against the `gold` schema — never allow arbitrary schema access from user input. `sql_guard` enforces this; the read-only `api_reader` role is the second line of defence.
- Agent nodes are `BaseNode[AgentState, AgentDeps]` subclasses: `run(ctx)` reads `ctx.deps`, mutates `ctx.state`, and returns the next node instance (or `End`). Adding/redirecting an edge is a change to a `run` return-type union — keep it typed, no string routing.
- Keep prompts in `agent/prompts/*.md` (frontmatter `name:` + `description:`). `register_prompts.py` seeds the MLflow Prompt Registry from these files; the agent reads `prompts:/<name>@production` at request time with repo-file fallback.
- LLM-touching nodes call through `LLMClient.run(endpoint_name, system=, user=, output_type=)` — never instantiate provider SDKs directly. Adding a new provider is a change to the MLflow AI Gateway UI endpoint, not a code change.

## Do Not

- Put SQL strings or database calls in router files.
- Import from `services/` inside `models/` — models are pure data shapes.
- Use the synchronous `requests` library inside an async handler — use `httpx.AsyncClient`.
- Store mutable state on the `app` object directly — use `app.state` with typed attributes or dependency injection.
- Add direct LLM SDK calls inside node bodies — route everything through `LLMClient` so the gateway stays the single point of provider configuration.

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Behavioral guidelines to reduce common LLM coding mistakes. Each sub-project has its own `CLAUDE.md` with domain-specific conventions — read it before working in that directory.

## ⚠️ Active Refactor: Databricks Migration (`databricks-impl` branch)

This project is being migrated from the self-hosted stack described below (FastAPI +
Postgres + self-hosted MLflow AI Gateway + Docker Compose) into a **Databricks-native**
solution deployed via **Databricks Asset Bundles**, built on Free Edition as a learning
lab but parameterized for a client's paid workspace. **Read `docs/databricks-migration-plan.md`
before doing migration work** — it holds the locked decisions, component mapping, and the
phased plan (currently: planning complete, resume at Phase 0). The sections below still
describe the *current* (pre-migration) implementation and remain accurate until each phase
lands. Commits on this branch use **no `Co-Authored-By` trailer**.

## Mono Repo Structure

| Directory    | Purpose                                      |
|--------------|----------------------------------------------|
| `elt/`       | ELT pipeline: raw loading + dbt transforms   |
| `api/`       | FastAPI text-to-SQL agent                    |
| `frontend/`  | React + Vite chatbot UI                      |

- Python projects use `uv` for package management.
- Services run via Docker Compose with profiles; use `Makefile` targets to start them — any new service must be added to both, keep the Makefile lean.
- Shared PostgreSQL instance on port 5432 with three schemas: `bronze`, `silver`, `gold`.
- The `gold` schema is the contract between `elt/` and `api/` — treat it as a public API.

## Commands

```bash
# Full stack
make up              # start all services (elt + api + frontend + postgres)
make down            # stop everything
make logs            # follow all logs

# Subset stacks
make up-infra        # postgres + minio + mlflow (tracking + AI Gateway)
make up-elt          # ELT + postgres only
make up-api          # API + infra
make up-frontend     # frontend + API + infra

# Agent / MLflow
make register-prompts  # seed MLflow Prompt Registry from agent/prompts/*.md
make logs-mlflow       # follow MLflow tracking server logs

# ELT
make load-raw        # load raw CSVs from elt/data/raw/ into bronze schema
make dbt-run         # run all dbt models (bronze → silver → gold)
make dbt-test        # run dbt tests
make dbt-docs        # generate + serve dbt docs on :8080

# Local dev (no Docker)
make api-dev         # uvicorn with --reload on :8000
make frontend-dev    # Vite dev server on :5173
```

Service ports: postgres `:5432`, api `:8000`, frontend `:5173`, mlflow `:5000` (tracking + AI Gateway), minio `:9000`/`:9001`.

## Architecture & Data Flow

```
CSVs (elt/data/raw/)
  └─ load_raw.py ──► bronze schema (raw, typed as-is)
                        └─ dbt silver models ──► silver schema (cleaned, typed)
                                                    └─ dbt gold models ──► gold schema (business views)
                                                                              └─ FastAPI /chat ──► frontend
```

**ELT layer** (`elt/`): Python loader writes CSVs to `bronze`; dbt transforms to `silver` (deduplicated/typed) then `gold` (business-level views). Schema names are injected by the `generate_schema_name` macro — never hardcode schema strings.

**API layer** (`api/`): FastAPI app with a single active router (`/chat`). Request/response flows through `routers/chat.py` → `services/sql_agent.py` → a pydantic_graph (`GraphBuilder`) state machine under `agent/`. The graph has 9 nodes (classify_intent → retrieve_schema → generate_sql ⇄ validate_sql ⇄ repair_sql → execute_sql → decide_chart → render_chart → compose_answer). LLM calls go through PydanticAI (typed structured outputs) pointed at the MLflow AI Gateway; tracing via `mlflow.pydantic_ai.autolog()`. When `LLM_ENABLED` is false the agent short-circuits to a canned response so the graph still runs end-to-end. Set `USE_MOCK_AGENT=true` to fall back to the legacy keyword-matched `services/chat_mock.py` for frontend dev without LLM cost. Configuration via `get_settings()` (`config.py`); database access via asyncpg through `dependencies.py`, connecting as the read-only `api_reader` role.

**Frontend** (`frontend/`): React chatbot UI ("Oráculo"). `ChatPage.tsx` manages all conversation state in `localStorage`. **The frontend is not yet wired to the real API** — `handleSendMessage` appends hardcoded `assistantReplyTemplates` locally and does not call `src/services/api.ts`. The `api.ts` service also targets `/api/query/` which does not match the actual `/chat/` endpoint, and `QueryResponse` in `src/types/index.ts` (`{ question, sql, results }`) does not match the real `ChatResponse` shape (`{ answer, chart, sql }`).

## Current Implementation Status

| Component              | Status                                                                     |
|------------------------|----------------------------------------------------------------------------|
| Bronze loader          | Implemented (`load_raw.py`) — needs CSVs in `elt/data/raw/`               |
| Silver/gold dbt models | Not yet written (model files are empty stubs)                              |
| API `/chat` endpoint   | Wired to pydantic_graph agent; falls back to canned responses unless `LLM_ENABLED=true` |
| pydantic_graph agent   | Scaffolded — 9 nodes, sql_guard, schema catalog, charting, prompts        |
| MLflow infra           | Tracking server + AI Gateway (UI-managed endpoints) + Prompt Registry wired |
| Frontend ↔ API wiring  | Not connected — chat uses local state; `api.ts` endpoint/types are stale  |

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

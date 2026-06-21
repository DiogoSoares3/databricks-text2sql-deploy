# Databricks Migration Plan

Refactor of the text-to-SQL project from a self-hosted stack (FastAPI + Postgres +
self-hosted MLflow AI Gateway + Docker Compose) into a **Databricks-native**
solution deployed via **Databricks Asset Bundles (DABs)**. Worked on the
`databricks-impl` branch.

Framing: we are Data & AI consultants delivering to a client. The build happens
on **Databricks Free Edition** as a *learning lab*, but every catalog name,
endpoint, and config is parameterized through DABs targets so that pointing at a
client's paid workspace is a variables/targets change, not a rewrite.

## Locked decisions

| # | Decision | Choice |
|---|---|---|
| 1 | Target environment | Free Edition **learning lab**; architect FOR paid via DABs targets |
| 2 | Serving topology | Agent repackaged as an **MLflow `ChatAgent`** logged to Unity Catalog → **Model Serving endpoint**; thin UI App calls it |
| 3 | Query layer | `gold` = **UC Delta tables** queried via serverless **SQL Warehouse** (Statement Execution API preferred over the connector — no driver in the serving container). `sql_guard` re-dialected to `databricks`; EXPLAIN cost-gate replaced by Warehouse statement timeout + enforced `LIMIT`; `api_reader` role → **UC service principal** with `SELECT` grants on `gold` only |
| 4 | LLM backend | Native **Foundation Model APIs** (FMAPI). **Final assignment** (Phase 3): SQL-gen → `databricks-llama-4-maverick`, intent/compose → `databricks-gemma-3-12b`, judge → `databricks-meta-llama-3-3-70b-instruct`. **Constraint discovered:** Claude/Gemini are rate-limited to 0 on Free Edition, AND **reasoning models** (`gpt-oss-*`, `qwen35-122b`) return structured `content` arrays that PydanticAI's OpenAI client rejects — so all three roles must be **non-reasoning instruct** models. `LLMClient` points at `{host}/serving-endpoints` (OpenAI-compatible); auth via SDK token. Fallback: external `openai-chat` (`gpt-5-mini`) |
| 5 | Online eval | Native **Lakehouse Monitoring for GenAI** (Agent Evaluation): judges run on sampled inference-table traces, off the request path. Hand-rolled `schedule_evaluation` fire-and-forget is **deleted** |
| 6 | Offline eval | **Kept**: `make_judge_scorers` + `mlflow.genai.evaluate()` over a versioned UC Evaluation Dataset, run as a **CI merge gate** (pass_rate threshold) |
| 7 | A/B testing | **Both layers** — prompt-alias (`PROMPT_ALIAS`, offline pre-merge) + **endpoint traffic-split** canary across served-model versions (online) |
| 8 | Environments | **3 UC catalogs** `dev`/`hml`/`prod` (each with bronze/silver/gold), one DABs target each. **1 serving endpoint**; promotion via UC model aliases (`@challenger`→`@champion`) + traffic-split (conserves Free-Edition serving quota; flip to 3 endpoints on a client is a targets change). **⚠️ Pending:** only the `workspace` catalog exists today — if catalog *creation* is blocked on Free Edition, fall back to 3 schema-namespaces inside `workspace` (e.g. `workspace.{dev,hml,prod}_{bronze,silver,gold}`), still one DABs variable per target |
| 9 | CI/CD | **GitHub Actions + DABs**. feature→`bundle deploy -t dev`; PR→dbt tests + offline `evaluate()` gate + parity tests→deploy hml; git tag→promote prod (alias swap + traffic ramp) |
| 10 | Resilience harness | **Keep** LLM circuit-breaker+retry (FMAPI 429s are real on Free Edition) and DB query cache; **drop** the per-request timeout (endpoint timeout covers it). Re-point at Databricks endpoints |
| 11 | UI | **Streamlit** thin Databricks App calling the serving endpoint. React "Oráculo" deferred/retired (it was never wired to the API anyway) |
| 12 | Medallion scope | **Full medallion per env**: each of `text2sql_{dev,hml,prod}` holds its own `bronze`/`silver`/`gold`; dbt builds all three (one per DABs target) so transform changes are validated in `dev.gold` before reaching `prod.gold`. The **agent reads only its env's `gold`** — `bronze`/`silver` are dbt build dependencies the agent never queries (`sql_guard` enforces gold-only; `api_reader` SP gets `SELECT` on `gold` only) |

## Phase 0 recon findings (2026-06-20)

Workspace `7474645097812327` (`REDACTED_EMAIL`), Free Edition.

| Unknown | Result |
|---|---|
| **Databricks Apps** | ✅ Available (`apps list` returns empty table, no permission error) — decision #11 holds |
| **FMAPI models** | ✅ Rich inventory READY: `databricks-claude-opus-4-8`, `gpt-oss-120b/20b`, `qwen35-122b-a10b` (verified 200 — the CLI unmarshal error is a Go-SDK display bug on reasoning outputs, not a failure), `qwen3-next-80b`, `llama-4-maverick`, `llama-3.3-70b`, `gemma-3-12b`, `llama-3.1-8b`, embeddings (`gte-large`, `bge-large`). ⚠️ `databricks-gemini-3-5-flash` is **rate-limited to 0** (disabled). External endpoint `openai-chat`→`gpt-5-mini` exists (own key) as fallback |
| **Serving quota** | 0 custom served-model endpoints, 0 apps today → headroom for ≥1 custom endpoint (confirm in Phase 4) |
| **SQL Warehouse** | ✅ `Serverless Starter Warehouse` id **`REDACTED_WAREHOUSE_ID`** (auto-starts on query). Statement Execution API to be confirmed with real id |

**Round 2 results:**
- **Statement Execution API ✅** — `SELECT 1` via warehouse `REDACTED_WAREHOUSE_ID` SUCCEEDED. Note: rows return as **strings** in `data_array`; cast using `manifest.schema.columns[].type_name` (Phase 2 row-mapping detail).
- **`databricks-claude-opus-4-8` ❌ rate-limited to 0** (same as Gemini) — **premium hosted models are disabled on Free Edition**. Native FMAPI plan stands but with **open-weight** models only (Claude/Gemini are a paid-workspace upgrade). `qwen35-122b-a10b` confirmed working (HTTP 200).
- **Catalog creation ⚠️** — bare `catalogs create` fails: Free Edition uses **Default Storage**, no storage root passed. UI can create on default storage; testing whether SQL `CREATE CATALOG` / `CREATE SCHEMA workspace.*` works headless (DABs/CI needs a non-UI path).

**Still pending (round 3):** probe `gpt-oss-120b` (SQL-gen) + `gemma-3-12b` (small) for rate-limit-0; test SQL `CREATE CATALOG` (path A) vs `CREATE SCHEMA workspace.*` (path B) to lock decision #8.

Revised model assignment (decision #4, open-weight only): SQL-gen → `databricks-gpt-oss-120b` (pending probe; else `qwen35-122b`); intent/compose → `databricks-gemma-3-12b` (pending; else `gpt-oss-20b`); judge → `databricks-qwen35-122b-a10b` (confirmed, independent from SQL-gen). External `openai-chat` (`gpt-5-mini`) remains the always-on fallback.

## Component mapping (current → Databricks)

| Current | Becomes | Notes |
|---|---|---|
| FastAPI `/chat` + `services/sql_agent.answer()` | `ChatAgent.predict()` wrapping the **same pydantic_graph** | new serving seam; `predict` does `asyncio.run(graph)` |
| pydantic_graph + nodes + state | **Kept unchanged** as the internal engine | — |
| `agent/llm.py` `LLMClient` → MLflow AI Gateway | Same client, `base_url` → Databricks serving endpoint | OpenAI-compatible |
| `services/database.py` asyncpg / `api_reader` | Sync SQL-Warehouse client (Statement API) wrapped in `to_thread`; UC grants | DB resilience cache kept |
| `agent/sql_guard.py` (postgres dialect) | sqlglot `databricks` dialect; gold = `<catalog>.gold` | keep SELECT-only + gold-only + LIMIT injection |
| EXPLAIN cost-gate (`execute_sql` node + `estimate_cost`) | Warehouse statement timeout + enforced `LIMIT` | delete cost-gate code |
| `services/evaluation.py` `schedule_evaluation` | **Deleted** → Lakehouse Monitor with registered judges | online path |
| `register_judges` / `make_judge_scorers` | **Kept**; judges→monitor + offline `evaluate()` | — |
| `agent/prompts.py` MLflow registry | UC-namespaced prompts `prompts:/<catalog>.<schema>.<name>@alias` | repo-file fallback kept |
| self-hosted MLflow + MinIO | Managed **MLflow 3** + UC Volumes; `configure_object_store` deleted | — |
| dbt postgres bronze/silver/gold | **dbt-databricks**; `generate_schema_name` → catalog/schema per target | — |
| React frontend | **Deferred**; Streamlit App | — |
| Docker Compose / Makefile | **DABs** `databricks.yml` + GitHub Actions | — |

## Target repo structure

```
databricks.yml                  # bundle: variables, 3 targets (dev/hml/prod)
resources/
  jobs.yml                      # dbt-run, log+register-agent, offline-eval-gate, monitor-refresh
  serving.yml                   # endpoint + served-model (alias-driven, traffic-split)
  monitoring.yml                # Lakehouse Monitor for GenAI (judges)
  app.yml                       # Streamlit App (best-effort)
src/agent/                      # pydantic_graph kept; ChatAgent wrapper added
src/agent/serving/chat_agent.py # MLflow ChatAgent entrypoint (logs to UC)
elt/                            # dbt-databricks project
app/streamlit_app.py
.github/workflows/cicd.yml
```

## Phased plan (each phase independently verifiable)

- **Phase 0 — Recon & skeleton.** Verify the 4 unknowns. `databricks bundle init`; define 3 targets + variables (catalog, endpoint, warehouse id, model names). *Verify:* `bundle validate` passes; `bundle deploy -t dev` creates empty catalogs.
- **Phase 1 — Data/medallion.** Port dbt to `dbt-databricks`; bronze loader → UC Volume + Delta; `generate_schema_name` → per-target catalog. *Verify:* `dbt build -t dev` produces `dev.gold.*`; `dbt test` green.
- **Phase 2 — Query layer.** Swap `Database` to Statement Execution API; re-dialect `sql_guard`; drop cost-gate → timeout/LIMIT; UC service-principal grants on `gold` only. *Verify:* adapted `test_sql_guard` green; agent reads `dev.gold` end-to-end.
- **Phase 3 — LLM backend.** Point `LLMClient` at FMAPI endpoints; assign the 3 model roles; keep retry/breaker. *Verify:* a node round-trips a typed output against a real endpoint.
- **Phase 4 — Agent as served model.** `ChatAgent` wrapper; `mlflow.pyfunc.log_model` → register to UC; deploy endpoint via `serving.yml`; confirm trace autolog. *Verify:* endpoint `invocations` returns answer+sql+trace; trace visible in MLflow.
- **Phase 5 — Evals.** Register judges; attach Lakehouse Monitor (online); offline `evaluate()` job over a UC Evaluation Dataset built from traces. *Verify:* monitor table populates; `evaluate()` emits pass_rate.
- **Phase 6 — CI/CD + A/B promotion.** GitHub Actions: branch→dev, PR→eval gate→hml, tag→prod alias swap; document canary traffic-split + prompt-alias flows. *Verify:* a PR runs the gate; a tag promotes `@champion`.
- **Phase 7 — Streamlit App** (best-effort per Phase 0). *Verify:* App chats against prod endpoint.

## Status

**Phase 0 complete** (2026-06-20). Recon closed (all 4 unknowns resolved above);
`databricks.yml` skeleton with three targets + variables validates on all targets;
catalogs `text2sql_{dev,hml,prod}` bootstrapped; `resources/schemas.yml` defines the
bundle-managed `bronze`/`silver`/`gold`; `bundle deploy -t dev` created the clean
schemas in `text2sql_dev`.

Notable Phase 0 decisions:
- **`dev` target uses no `mode`** (not `mode: development`): the dev-mode per-developer
  name prefix (`dev_<user>_gold`) breaks the medallion contract. Env isolation is the
  catalog, not a name prefix. Schedule-pausing in dev, if wanted later, goes through
  `presets.trigger_pause_status` explicitly.
- **Destructive-deploy policy:** `--auto-approve` is fine for `dev` (and dev in CI); on
  `hml`/`prod` a destructive plan (UC schema/volume drop) must be human-reviewed.

**Phase 1 complete** (2026-06-20, commit `ce79261`). ELT ported to `dbt-databricks` on
Unity Catalog: profiles → databricks adapter (catalog from `DBT_CATALOG`); 5 silver
models re-dialected to Spark SQL (backticks, `dd/MM/yyyy`, 3-arg `regexp_replace`,
`::int`/`::decimal`/`::double`); `mapa` drops non-integer-`Id` rows (Databricks casts
bad values to NULL vs Postgres erroring); `load_raw.py` rewritten as a Databricks SDK
loader (stage CSVs → UC Volume `<catalog>.bronze.raw` → `read_files` Delta tables, large
files sampled). Verified against `text2sql_dev`: bronze loaded, `dbt build` PASS=37
WARN=3 ERROR=0, gold = 5 populated views.

**Phase 2 complete** (2026-06-20, commit `65cbb50`). Agent data layer ported to the SQL
Warehouse Statement Execution API: new `services/databricks_sql.py` (async-wrapped client
with manifest-typed casting, `QueryExecutionError` vs retryable `TransientDBError`);
`Database` keeps the resilience harness minus `estimate_cost`; `sql_guard` re-dialected to
`databricks`; EXPLAIN cost-gate removed from `execute_sql`; `schema_catalog` introspects
`<catalog>.information_schema`; config swapped Postgres DSNs → `databricks_host/warehouse_id/catalog/token`.
ruff+ty clean, 56 tests pass, live-verified against `text2sql_dev`. (The `api_reader` SP
grant is deferred to Phase 4 with the serving identity.)

**Phase 3 complete** (2026-06-20). `LLMClient` + judge agent re-pointed from the MLflow
AI Gateway to Databricks serving endpoints (`{host}/serving-endpoints`); new
`services/databricks_auth.py` (`serving_base_url` + SDK token resolution); dropped
`mlflow_gateway_uri`/`gateway_api_key`/`judge.gateway_uri` config. **Discovered reasoning
models are incompatible** with PydanticAI's OpenAI parser → models reassigned to
non-reasoning instruct (maverick/gemma/llama-3.3-70b). Verified **full pipeline live**
against `text2sql_dev`: intent→SQL→execute→chart→answer all correct on a real question.

**Phase 4 complete** (`f720c3b`). pydantic_graph agent packaged as an MLflow `ChatAgent`
(`agent/serving/`), logged with scoped `resources` and registered to
`text2sql_dev.default.agent` `@champion`; endpoint `text2sql-agent-dev` deployed and
**live-verified** (returns answer+SQL against gold). MLflow migrated off the self-hosted
server + MinIO to managed (tracking=`databricks`, registry=`databricks-uc`, path experiment).
Key Free-Edition findings: the serving service principal **rotates per deploy** and needs an
explicit least-privilege grant (`scripts/grant_serving.py`: USE CATALOG + BROWSE + USE SCHEMA
+ SELECT on gold, SP auto-discovered from query history); `information_schema` is backed by the
reserved `system` catalog (ungrantable) so introspection moved to `SHOW TABLES`/`DESCRIBE` over
the warehouse.

**Phase 5 complete** (`1880785`). Online `schedule_evaluation` deleted → native scheduled
scorers (`registry.start_monitoring`); offline `evaluate()` kept as the CI gate
(`evaluate_agent.py` now sets the UC registry uri). Free Edition does **not** support serving
inference tables, so serving traces are no-ops and the online monitor has nothing to score
*here* — code-complete, a config flip on the client's paid workspace. Offline gate is functional.

**Phase 6 complete** (`df1856d`). GitHub Actions (`.github/workflows/cicd.yml` + a composite
deploy action): PR→main runs quality + bundle validate (all targets) + a **hard offline eval
gate** (`evaluate_agent.py --min-pass-rate`, evaluating the committed `scripts/eval_seed.json`
directly so it runs on a plain runner — mlflow.genai UC datasets need Spark/Connect compute);
push branch→dev, push main→dbt build/test + hml, tag `v*`→prod. Auth is env-based (PAT or SP
M2M, CLI auto-detects). `grant_serving.py` now self-probes so the rotating serving SP is
discoverable right after deploy. `serving.yml` moved to `resources/reference/` (serving is
script-managed on Free Edition). Gate verified live end-to-end (8 questions, 3 judges).

**To activate CI, the user must**: create a PAT (`databricks tokens create`) and add GitHub
secrets `DATABRICKS_HOST` + `DATABRICKS_TOKEN` (repo Settings → Secrets → Actions; `gh` not
installed). The workflow lives on `databricks-impl`; it activates on PRs once merged to `main`.

**Phase 7 complete** (`f467f03`). Streamlit Databricks App (`app/streamlit_app.py` + `app.yaml`
+ `requirements.txt`; bundle `apps` resource in `resources/app.yml`, granted CAN_QUERY on
`text2sql-agent-<target>`). Chat over the serving endpoint's `/invocations` API (renders answer
+ SQL + chart, decoding the `data:image/png;base64,...` data URL), session-grouped traces, and
guarded 👍/👎 → `mlflow.log_feedback`. Verified: a chart question over the live dev endpoint
returns a valid PNG the app decodes; bundle validates on all targets. **The first App create is
user-gated**: `databricks bundle deploy -t dev`.

**Migration complete (Phases 0–7).** Remaining is operational: the user activates CI (push
`databricks-impl` / open the PR to `main`) and deploys the App. Known Free-Edition limits
(documented): serving inference tables + trace capture unsupported (online monitoring is a
paid-workspace flip); the serving SP rotates per deploy (handled by `grant_serving.py`).

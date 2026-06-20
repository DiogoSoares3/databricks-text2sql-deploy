# grupo-1

Mono repository for the Espírito Santo public data platform: ELT pipeline, text-to-SQL agent API, and chatbot frontend.

## Projects

| Directory      | Stack                         | Purpose                                        |
|----------------|-------------------------------|------------------------------------------------|
| `elt/`         | Python, dbt, PostgreSQL       | Medallion ELT pipeline (bronze → silver → gold)|
| `api/`         | Python, FastAPI               | Text-to-SQL agent querying the gold layer      |
| `frontend/`    | React, TypeScript, Vite       | Chatbot UI ("Oráculo") + data visualizations   |
| `notebooks/`   | Python, Jupyter               | Exploratory data analysis                      |

## Quick Start

```bash
cp .env.example .env
make up        # starts all services
```

## Developer Workflows

```bash
make up-elt         # ELT + postgres (data engineers)
make up-api         # API + postgres (backend developers)
make up-frontend    # Frontend + API + postgres (frontend developers)
make down           # stop everything
make help           # list all targets
```

## ELT Pipeline

Place raw CSV files in `elt/data/raw/` before running the loader. The directory is gitignored — files must be added manually.

```bash
make load-raw    # load raw CSVs into bronze schema
make dbt-run     # run dbt models (bronze → silver → gold)
make dbt-test    # run dbt tests
make dbt-docs    # generate + serve dbt docs on :8080
```

**Raw sources** (place in `elt/data/raw/`):

| File | Bronze table | Description |
|------|-------------|-------------|
| `dadosescola.csv` | `dadosescola` | School registry |
| `dadosmatricula.csv` | `dadosmatricula` | Enrollment data |
| `dadosrendimento.csv` | `dadosrendimento` | Academic performance |
| `mapaeducacao.csv` | `mapaeducacao` | School geolocation |
| `despesas-2026_1semestre.csv` | `despesas_2026_1semestre` | Public expenditure (2026 H1) |

**Data architecture:**

```
elt/data/raw/ (CSVs)
  └─ load_raw.py ──► bronze (raw)
                       └─ dbt silver ──► silver (cleaned, typed)
                                           └─ dbt gold ──► gold (business views)
                                                             └─ FastAPI /chat ──► frontend
```

**Silver schema** — 5 tables, fully implemented:

| Table | Key columns | Join keys |
|-------|-------------|-----------|
| `silver.escola` | `id_escola`, `inep`, `municipio`, `ano`, `tipo_ensino`, `situacao` | `id_escola`, `inep` |
| `silver.matricula` | `total_matriculados`, `vagas_ofertadas`, `modalidade`, `turno`, `serie` | `id_escola`, `inep` |
| `silver.rendimento` | `total_aprovados`, `total_reprovados`, `total_abandonos` | `id_escola`, `inep` |
| `silver.mapa` | `coord_x`, `coord_y`, `cod_escola`, `municipio` | `cod_escola` |
| `silver.despesas` | `valor_pago`, `funcao`, `subfuncao`, `orgao`, `favorecido`, `data` | *(sem link direto a escola)* |

> **Note on `despesas`:** each row is one budget transaction. The link to education is via `funcao`/`subfuncao`/`orgao` — there is no `id_escola` or `municipio` field. Queries like "spending on education" must filter by `funcao ILIKE '%educa%'`.

## Notebooks (EDA)

Exploratory analysis lives in `notebooks/`. Run with:

```bash
cd notebooks
uv sync
uv run jupyter notebook
```

| Notebook | Content |
|----------|---------|
| `01_visao_geral.ipynb` | Row counts, null rates, temporal coverage for all 5 silver tables |
| `02_despesas.ipynb` | Spending by function/organ/beneficiary; identifies education budget codes |
| `03_escolas.ipynb` | School distribution by municipality, type, status, and address quality |
| `04_matriculas.ipynb` | Enrollment by municipality, modality, shift, grade; capacity utilization |
| `05_rendimento.ipynb` | Approval/dropout/failure rates by school, municipality, and modality |
| `06_chaves_e_joins.ipynb` | Join key validation, coverage analysis, and example SQL queries for text-to-SQL |

## Implementation Status

| Component | Status |
|-----------|--------|
| Bronze loader (`load_raw.py`) | Done — loads CSVs to `bronze` schema |
| Silver dbt models | Done — 5 tables cleaned and typed |
| Gold dbt models | Not started |
| API `/chat` endpoint | Mocked — keyword-matched responses + PNG charts |
| Real SQL agent (`sql_agent.py`) | Stub — raises `NotImplementedError` |
| Frontend ↔ API wiring | Not connected — UI uses local hardcoded replies |

## Services

| Service  | Port | Docker profile |
|----------|------|----------------|
| postgres | 5432 | always on      |
| api      | 8000 | api            |
| frontend | 5173 | frontend       |

## LLM Provider (MLflow AI Gateway)

The agent is **provider-agnostic**: it only references gateway endpoint *names*
(`sql-llm-openai`, `small-llm-openai`), never a provider or model. Swapping
provider/model is a config change, never a code change. LLM calls go through
[PydanticAI](https://ai.pydantic.dev/) (typed, validated structured outputs)
pointed at the single MLflow **AI Gateway** at `http://localhost:5000`.

### Set up an endpoint (one-time, in the UI)

Endpoints are created and managed in the AI Gateway UI — there is no committed
gateway config. Following the
[MLflow AI Gateway quickstart](https://mlflow.org/docs/latest/genai/governance/ai-gateway/quickstart/):

1. `make up-infra` (starts the MLflow server + gateway on `:5000`).
2. In the UI → **Settings → LLM Connections**: add a connection (provider + API key).
3. In the UI → **Endpoints**: create an endpoint (name + model) linked to that
   connection. Create the names the agent expects: `sql-llm-openai` and
   `small-llm-openai` (or any names, then point the agent at them — next step).

Endpoints + connections persist in the MLflow DB. They are **not
version-controlled**, so they don't reproduce on a fresh deploy — that's the
cost of UI-managed, runtime-editable models.

### Point the agent at your endpoints

```bash
LLM_ENABLED=true                          # enable live calls (default false = canned dev mode)
MLFLOW_GATEWAY_URI=http://mlflow:5000/gateway/mlflow   # the UI gateway (default)
LLM_ENDPOINT_SQL=<endpoint-name-from-the-ui>
LLM_ENDPOINT_SMALL=<endpoint-name-from-the-ui>
```

Restart the api. Without `LLM_ENABLED=true` (or `USE_MOCK_AGENT=true`) the agent
runs end-to-end on canned/mock responses — no gateway endpoint required for dev.

## LLM-as-judge quality monitoring (optional)

Each data turn can be scored by reference-free LLM judges — **faithfulness**
(answer uses only the returned rows), **answer relevance**, and **SQL
correctness** (does the query compute what was asked). Scores are logged as
MLflow feedback assessments on the turn's trace, alongside any human thumbs.

Scoring runs off the request path (fire-and-forget) and is **disabled by
default**. To enable it, an admin creates a judge endpoint in the MLflow AI
Gateway UI (ideally a stronger model than the agent's, to avoid self-bias) and
sets its name in `.env`:

```bash
JUDGE_LLM_ENDPOINT=<endpoint-name-from-the-ui>        # empty = scoring off
JUDGE_GATEWAY_URI=http://mlflow:5000/gateway/mlflow   # override if the path differs
JUDGE_SAMPLE_RATE=1.0                                 # lower to sample under load
```

When `JUDGE_LLM_ENDPOINT` is empty the agent runs exactly as before, just
unscored. Judge rubrics live in `agent/prompts/judge_*.md` and are versioned in
the Prompt Registry like the other prompts.

## Requirements

- Docker + Docker Compose v2
- `uv` (Python package manager) for local development
- Node 20+ for local frontend development

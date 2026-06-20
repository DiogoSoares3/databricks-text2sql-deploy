# Arquitetura — visão geral

Visão de alto nível do projeto: serviços e como se comunicam. Os detalhes do
agente (guardrails, resiliência, máquina de estados e fluxograma da requisição)
estão em [`api/docs/api_architecture.md`](../api/docs/api_architecture.md); o
grafo detalhado dos nós está em
[`api/docs/agent_graph.mmd`](../api/docs/agent_graph.mmd).

```mermaid
---
title: Visão geral da arquitetura
---
flowchart TD

    CSV[/"CSVs<br/>elt/data/raw/"/]

    subgraph ELT["ELT Pipeline (container: elt)"]
        LOADER["load_raw.py"]
        DBT["dbt Core<br/>bronze → silver → gold"]
    end

    subgraph PG["PostgreSQL :5432"]
        BRONZE_S[("bronze")]
        SILVER_S[("silver")]
        GOLD_S[("gold")]
        MLFLOW_DB[("mlflow DB")]
    end

    subgraph INFRA["Observabilidade / Storage"]
        subgraph MLF["MLflow :5000"]
            TRACKING["Tracking Server<br/>+ Prompt/Judge Registry<br/>+ AI Gateway (sql-llm · small-llm · llm-judge)"]
        end
        subgraph MINIO["MinIO S3 :9000"]
            S3[("mlflow-artifacts")]
        end
    end

    OPENAI[/"Provedor LLM<br/>(OpenAI via gateway)"/]

    subgraph API["FastAPI :8000"]
        AGENT["LangGraph Agent — Text-to-SQL + Charting<br/>guardrails entrada/saída · resiliência LLM/BD · LLM-judge online"]
        EVAL["Avaliação offline<br/>build_dataset → evaluate_agent → Evaluation Run"]
    end

    subgraph FE["Frontend React/Vite :5173"]
        CHAT["Agente Oráculo<br/>⚠️ ainda não conectado à API"]
    end

    %% ELT
    CSV --> LOADER
    LOADER -->|"carga raw"| BRONZE_S
    BRONZE_S --> DBT
    DBT -->|"silver"| SILVER_S
    SILVER_S --> DBT
    DBT -->|"gold"| GOLD_S

    %% MLflow infra
    TRACKING -->|"backend"| MLFLOW_DB
    TRACKING -->|"artefatos"| S3

    %% API ↔ infra
    TRACKING -->|"prompts + judges"| AGENT
    AGENT -->|"traces + feedback (thumbs/judge)"| TRACKING
    AGENT -->|"chamadas LLM (AI Gateway)"| TRACKING
    TRACKING -.->|"proxy"| OPENAI
    GOLD_S -->|"api_reader (read-only)"| AGENT
    TRACKING -->|"traces curados"| EVAL
    EVAL -->|"Evaluation Run"| TRACKING

    %% Frontend → API
    CHAT -.->|"⚠️ pendente"| AGENT
```

Notas sobre o estado atual (vs. legado):

- A **AI Gateway** roda no próprio servidor MLflow (`:5000/gateway/mlflow`),
  não como serviço separado.
- O agente agora tem **guardrails** (entrada/saída), **resiliência** (LLM/BD) e
  **avaliação LLM-judge** (online + offline).
- O **frontend ainda não está conectado** ao endpoint `/chat/` real.

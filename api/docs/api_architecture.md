# API — guardrails, resiliência e avaliação

Visão do agente FastAPI text-to-SQL como **caixa-preta**: o ciclo de
entrada/saída, o harness de resiliência e guardrails em volta dele, e a
plataforma MLflow (gateway + avaliação online/offline). O grafo **detalhado**
dos 9 nós do pydantic_graph está em [`agent_graph.mmd`](agent_graph.mmd).

```mermaid
flowchart TD
    USER(["Usuário / Frontend"])

    %% ── Ciclo da requisição (agente é caixa-preta) ──
    USER -->|"pergunta · session_id"| IN{"Guardrails de entrada<br/>tamanho · injeção · PII"}
    IN -->|"rejeita · HTTP 422 / 400"| USER
    IN -->|"aprovado"| AGENT
    AGENT["🅰 Agente pydantic_graph — CAIXA-PRETA<br/>text-to-SQL + charting<br/>(ver agent_graph.mmd)"]
    AGENT -->|"answer · chart · sql · trace_id"| USER
    USER -. "histórico vira entrada do próximo turno" .-> IN

    %% ── Harness de acesso aos dados ──
    AGENT <--> OG{{"Guardrails de saída SQL<br/>sql_guard · EXPLAIN cost-gate"}}
    OG <--> RDB{{"Resiliência BD<br/>cache · retry · breaker"}}
    RDB <--> GOLD[("gold · api_reader<br/>read-only")]

    %% ── Harness de LLM ──
    AGENT <--> RLLM{{"Resiliência LLM<br/>timeout · retry · breaker · fallback"}}

    %% ── Plataforma MLflow ──
    subgraph MLF["🟦 MLflow"]
        GW["AI Gateway<br/>small-llm · sql-llm · llm-judge"]
        REG[("Prompt / Judge Registry<br/>@production")]
        TRK[("Tracking<br/>traces · feedback · scores")]

        subgraph ONLINE["Avaliação ONLINE (produção)"]
            JUDGE["judges amostrados · assíncrono<br/>faithfulness · answer_relevance · sql_correctness"]
        end

        subgraph OFFLINE["Avaliação OFFLINE (regressão)"]
            BUILD["build_dataset<br/>traces → dataset versionado"]
            EVAL["evaluate_agent<br/>re-executa agente + judges"]
            RUN[("Evaluation Run<br/>mean · min · p90 · pass-gate")]
        end

        TRK --> JUDGE --> TRK
        TRK --> BUILD --> EVAL --> RUN
        REG --> JUDGE
        REG --> EVAL
    end

    %% ── Travessias entre o agente e o MLflow ──
    RLLM <--> GW
    GW -->|"proxy OpenAI-compatible"| LLM[/"Provedor LLM externo<br/>(OpenAI)"/]
    AGENT -->|"trace"| TRK
    USER -. "👍 / 👎 (/chat/feedback)" .-> TRK
    REG -. "prompts versionados" .-> AGENT
```

**Como ler:**

- **Losango** = decisão com desvio (guardrails de entrada → aprova ou rejeita
  direto ao usuário).
- **Hexágonos** = harness de resiliência/guardrails que envolve cada dependência
  externa (LLM e banco), sem expor o interior do agente.
- **Caixa MLflow** = gateway (que faz proxy para o provedor externo) + os dois
  fluxos de avaliação: **online** (judges amostrados sobre os traces de
  produção) e **offline** (traces curados → dataset versionado → Evaluation Run
  com pass-gate). O **Registry** alimenta tanto o agente quanto os judges com os
  mesmos prompts versionados.

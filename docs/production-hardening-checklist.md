# Production Hardening Checklist

Deferred work for the public-launch hardening of the text-to-SQL agent. The MVP
ships deterministic guardrails + resilience around the LLM and DB boundaries
(see `api/src/api/guards.py`, `sql_guard.py`, `services/database.py`,
`agent/llm.py`). The items below were **consciously deferred** for the
client-validation MVP (single instance, controlled stakeholders, no auth) and
become relevant when the platform is exposed to the untrusted public
(gov.br-authenticated, LGPD in scope).

## Threat model shift

The MVP is a controlled stakeholder demo. Public launch assumes **untrusted,
adversarial users**: prompt injection, resource-exhaustion queries, LLM/cost
abuse, oversized input. The strongest existing controls remain `sql_guard`
(gold-only, SELECT-only, ≥1 gold table) + the read-only `api_reader` role +
the EXPLAIN cost-gate.

## Guardrails

- [ ] **ML input validators** via `guardrails-ai` — jailbreak/prompt-injection
  classifier and PII-NER (Presidio). Slot in behind `guards.enforce_input`
  (the seam already exists); keep `sql_guard`/EXPLAIN custom. Note the
  Guardrails Hub API-key/account dependency in the build.
- [ ] **Harden the `classify_intent` prompt** against manipulation (treat
  injection attempts as `out_of_scope`) — anti free-chatbot-abuse.
- [ ] **Deepen PII redaction** to nested agent spans (MVP redacts only the root
  trace input). Revisit only if real user-supplied PII is in play.

## Per-user rate limiting (needs auth + identity)

- [ ] **Keyed token-bucket** limiter, in-app, after gov.br auth, keyed by user
  `sub`: requests/min (~15) + **per-user concurrent-request cap (~2)** — the
  concurrency cap is the real DB-DoS control. (Not pyresilience — its limiter is
  single-bucket downstream protection, not keyed inbound.)
- [ ] **Enforce auth** — reject anonymous (`user_id` currently defaults to
  `anonymous`); the rate-limit key depends on a real identity.
- [ ] **Reverse-proxy / ingress IP volumetric limit** (DDoS outer layer).
- [ ] **Redis** for the limiter when multi-instance (in-memory is per-instance
  and bypassable via load balancing).

## DB-role hardening (deploy/ops)

- [ ] **Strong `api_reader` secret** from env — not the `init_schemas.sql` /
  compose default `api_reader`.
- [ ] **`REVOKE` default `PUBLIC` grants** — CONNECT, `public` schema USAGE,
  `EXECUTE ON FUNCTIONS`, `pg_catalog` recon; grant `api_reader` only gold +
  `information_schema`.
- [ ] **Role-level timeout backstop**: `ALTER ROLE api_reader SET statement_timeout=...`
  in case a connection skips the pool `init`.

## Resilience (scale-driven)

- [ ] **Per-endpoint bulkheads** (small-llm vs sql-llm) once concurrent traffic
  exists — isolates a slow big-model from starving intent classification.
- [ ] **Sliding-window breaker + slow-call detection** (`sliding_window_size>0`,
  `slow_call_duration`) once volume makes a rate window meaningful (MVP uses
  consecutive mode; slow-call needs a window).
- [ ] **Gateway client rate-limit** only if provider quota gets tight.
- [ ] Reconsider **LLM/answer/semantic caches** — deferred for correctness
  (staleness, conversational history, false semantic hits on year/filter/entity).
  The safe win already shipped is the SQL-result cache.

## Data contract

- [ ] **Assert in writing** that `gold` contains only public, non-personal data
  (the basis for skipping the output PII scan). Re-evaluate if any future dbt
  model joins a non-public source.

## Observability

- [ ] **Resilience metrics → Grafana**, preferably via **OpenTelemetry** (more
  portable than raw Prometheus; can unify with MLflow tracing and route to a
  cloud backend). pyresilience exposes Prometheus/OTel hooks. MVP relies on
  structured logs + MLflow traces.

## Enhancements (not hardening)

- [ ] **Embedding-based few-shot SQL retrieval** (RAG) — inject similar past
  questions + their validated SQL into `generate_sql`. Improves generation with
  no false-hit risk (LLM still generates fresh). The correct use of embeddings
  here — *not* a response cache.
- [ ] **Prompt-cache invalidation** — if instant prompt rollout is ever needed,
  add event-based bust (clear `prompts._cache` on register) or a shared Redis
  cache; or simply drop the 300s TTL to ~60s. MVP accepts ≤5-min propagation.

"""Offline evaluation harness: grade the live agent over a curated dataset.

Runs the current text-to-SQL agent against a **versioned MLflow Evaluation
Dataset** of curated questions and scores each turn with the same three
reference-free judges used for online monitoring (``make_judge_scorers``). The
result is an **Evaluation Run** in the MLflow UI whose aggregate metrics
(``judge_faithfulness`` …) you compare across agent/prompt versions — i.e. a
regression gate, not just live observability.

The dataset is curated from real traces by ``build_dataset.py`` — a frozen,
versioned question set. This harness loads it by name, re-runs the current agent
over it (``predict_fn``), and judges the fresh outputs. Run it on two agent or
prompt versions and compare the Evaluation Runs to catch regressions.

Usage (from repo root, with the API stack up and an LLM + judge endpoint set):
    docker compose run --rm \
        -e LLM_ENABLED=true -e JUDGE_LLM_ENDPOINT=<judge-endpoint> \
        api uv run python /scripts/evaluate_agent.py --dataset text-to-sql-eval
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

import mlflow

from api.agent.graph import CompiledAgent
from api.agent.prompts import prompt_alias
from api.agent.runtime import build_runtime
from api.agent.state import AgentState
from api.config import Settings, get_settings
from api.models.chat import ChatTurn
from api.services.evaluation import JUDGE_PROMPTS, make_judge_scorers

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("evaluate_agent")

AGENT_PROMPTS = (
    "text_to_sql.classify_intent",
    "text_to_sql.generate_sql",
    "text_to_sql.repair_sql",
    "text_to_sql.compose_answer",
)


def _git_commit() -> str:
    """The agent *code* version stamped on the run. Injected via GIT_COMMIT (the
    container ships without .git); falls back to a local git call for bare-metal
    runs, else 'unknown'."""
    commit = os.getenv("GIT_COMMIT")
    if commit:
        return commit.strip()
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


async def _build_agent(settings: Settings) -> CompiledAgent:
    """The same runtime wiring the live API uses, so eval grades what serves."""
    runtime = await build_runtime(settings)
    return runtime.agent


def _to_turns(history: Any) -> list[ChatTurn]:
    """Rebuild ChatTurn objects from the dataset's stored history dicts so the
    agent can resolve follow-up references ("each of them") the same way it does
    in production. Bad/partial entries are skipped rather than failing the turn."""
    turns: list[ChatTurn] = []
    for item in history or []:
        try:
            turns.append(ChatTurn(role=item["role"], content=item["content"]))
        except (KeyError, TypeError, ValueError):
            continue
    return turns


async def _run_turn(agent: CompiledAgent, question: str, history: Any) -> dict[str, Any]:
    state = AgentState(question=question, history=_to_turns(history))

    with mlflow.start_span(name="text_to_sql_agent", span_type="AGENT") as span:
        span.set_inputs({"question": question})
        final = await agent.ainvoke(state)
        out = {
            "question": question,
            "intent": final.intent,
            "sql": final.sql,
            "schema_context": final.schema_context,
            "rows": final.row_summary,
            "answer": final.answer,
        }
        span.set_outputs({"intent": out["intent"], "sql": out["sql"], "answer": out["answer"]})
    return out


_SEED = os.path.join(os.path.dirname(__file__), "eval_seed.json")


def _load_seed(path: str) -> list[dict[str, Any]]:
    """Curated questions → evaluate() records. Passed directly as ``data`` (no UC
    dataset), so the gate runs on a plain CI runner — mlflow.genai UC datasets need
    Spark/Databricks-Connect compute, which a runner doesn't have."""
    rows = json.loads(Path(path).read_text())
    return [{"inputs": {"question": r["question"], "history": r.get("history", [])}} for r in rows]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", default=_SEED, help="Curated questions JSON (the eval set)")
    parser.add_argument("--min-pass-rate", type=float, default=None,
                        help="CI gate: exit non-zero if any judge's pass_rate is below this")
    args = parser.parse_args()

    settings = get_settings()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_registry_uri(settings.mlflow_registry_uri)
    mlflow.set_experiment(settings.mlflow_experiment)
    mlflow.pydantic_ai.autolog()

    if not settings.llm.enabled:
        logger.error("LLM_ENABLED is false — the agent would return canned text. Aborting.")
        return 1
    if not settings.judge.enabled:
        logger.error("JUDGE_LLM_ENDPOINT is unset — no judges to score with. Aborting.")
        return 1

    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    agent = asyncio.run_coroutine_threadsafe(_build_agent(settings), loop).result()

    def predict_fn(question: str, history: Any = None) -> dict[str, Any]:
        return asyncio.run_coroutine_threadsafe(_run_turn(agent, question, history), loop).result()

    records = _load_seed(args.seed)
    logger.info("loaded %d eval records from %s", len(records), args.seed)

    result = mlflow.genai.evaluate(
        data=records,
        predict_fn=predict_fn,
        scorers=make_judge_scorers(settings),
    )

    client = mlflow.MlflowClient()
    commit = _git_commit()
    alias = prompt_alias()
    # The variant axes for offline A/B: which model endpoints served and graded
    # the answers, and which prompt alias the prompts resolved to. Two runs that
    # differ in exactly one of these (on the same dataset) are an A/B pair.
    tags: dict[str, Any] = {
        "mlflow.source.git.commit": commit,
        "git_commit": commit,
        "llm_endpoint_sql": settings.llm.endpoint_sql,
        "llm_endpoint_small": settings.llm.endpoint_small,
        "judge_endpoint": settings.judge.llm_endpoint,
        "prompt_alias": alias,
        "llm_temperature": settings.llm.temperature,
        "judge_temperature": settings.judge.temperature,
        "judge_pass_threshold": settings.judge.pass_threshold,
        "seed": os.path.basename(args.seed),
        "eval_records": len(records),
    }

    # Agent prompts follow the A/B alias; judge prompts pin to production (the
    # measuring instrument is held fixed), matching how each is fetched at runtime.
    for prefix, names, resolve_alias in (
        ("agent_prompt", AGENT_PROMPTS, alias),
        ("judge_prompt", JUDGE_PROMPTS, "production"),
    ):
        for prompt_name in names:
            try:
                ver = mlflow.genai.load_prompt(f"prompts:/{prompt_name}@{resolve_alias}").version
                tags[f"{prefix}.{prompt_name}"] = f"v{ver}"
            except Exception as exc:
                logger.warning("could not resolve prompt version for %s: %s", prompt_name, exc)
    for key, value in tags.items():
        client.set_tag(result.run_id, key, str(value))
    logger.info("evaluation run %s complete — metrics: %s", result.run_id, result.metrics)
    loop.call_soon_threadsafe(loop.stop)

    if args.min_pass_rate is not None:
        rates = {k: v for k, v in result.metrics.items() if "pass_rate" in k}
        if not rates:
            logger.error("no pass_rate metrics produced — cannot enforce the gate")
            return 1
        failing = {k: v for k, v in rates.items() if v < args.min_pass_rate}
        logger.info("pass_rate gate (min=%.2f): %s", args.min_pass_rate, rates)
        if failing:
            logger.error("EVAL GATE FAILED — below %.2f: %s", args.min_pass_rate, failing)
            return 1
        logger.info("EVAL GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

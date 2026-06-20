#!/usr/bin/env python3
"""Drive a multi-turn /chat conversation under one session_id and print the
MLflow trace links, so a full session + span tree is visible in the UI.

Needs the stack up (`make up-api`); `LLM_ENABLED=true` for real SQL/answers.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
MLFLOW_URL = os.environ.get("MLFLOW_URL", "http://localhost:5000").rstrip("/")
EXPERIMENT = os.environ.get("MLFLOW_EXPERIMENT", "text-to-sql-agent")
CHAT_ENDPOINT = f"{API_URL}/chat/"
TIMEOUT = 90

TURNS = [
    "Quantas escolas existem por município? Liste os 10 municípios com mais escolas.",
    "E para esses municípios, qual o total de matrículas?",
    "Olá! O que você consegue fazer?",
]


def call_chat(question: str, history: list[dict], session_id: str, user_id: str) -> dict:
    payload = json.dumps(
        {
            "question": question,
            "history": history,
            "session_id": session_id,
            "user_id": user_id,
        }
    ).encode()
    req = urllib.request.Request(
        CHAT_ENDPOINT, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return {"_error": f"HTTP {exc.code}: {exc.read().decode(errors='replace')}"}
    except urllib.error.URLError as exc:
        return {"_error": f"connection failed: {exc.reason} (is the API up on {API_URL}?)"}


def main() -> int:
    session_id = f"smoke-{uuid.uuid4().hex[:8]}"
    user_id = "trace-smoke"
    print(f"Target:     {CHAT_ENDPOINT}")
    print(f"session_id: {session_id}")
    print(f"user_id:    {user_id}\n")

    history: list[dict] = []
    trace_ids: list[str] = []
    failed = False

    for i, question in enumerate(TURNS, start=1):
        body = call_chat(question, history, session_id, user_id)
        if "_error" in body:
            print(f"[turn {i}] ✗ {body['_error']}")
            failed = True
            break

        answer = (body.get("answer") or "").replace("\n", " ").strip()
        sql = (body.get("sql") or "").replace("\n", " ").strip()
        trace_id = body.get("trace_id") or "(none)"
        trace_ids.append(trace_id)

        print(f"[turn {i}] trace_id={trace_id}")
        print(f"          Q:   {question}")
        print(f"          SQL: {sql[:140] or '(none)'}")
        print(f"          A:   {answer[:140]}")
        print(f"          chart: {'yes' if body.get('chart') else 'no'}\n")

        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer})

    print("── View in MLflow ──────────────────────────────────────────────")
    print(f"  UI:         {MLFLOW_URL}")
    print(f"  Experiment: {EXPERIMENT}")
    print(f"  Sessions:   open the experiment → 'Sessions' tab → session '{session_id}'")
    print("  Traces:     'Traces' tab → expand a row to see the")
    print("              text_to_sql_agent span tree (classify_intent → … → compose_answer)")
    print(f"  Filter:     metadata.\"mlflow.trace.session\" = '{session_id}'")
    print(f"  {len(trace_ids)} trace(s): {', '.join(trace_ids) or '(none)'}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

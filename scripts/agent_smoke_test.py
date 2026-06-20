#!/usr/bin/env python3
"""Live end-to-end smoke test for the text-to-SQL agent.

Calls the running API (`POST /chat/`) with a handful of schema-grounded
questions and validates the structure of each response. Validations are
deliberately structural (not exact-string), since the LLM output and row
values are non-deterministic — we assert the pipeline produced *valid, grounded*
SQL and a real answer, not specific numbers.

Prerequisites:
  - The stack is up (`make up`) and the API answers on :8000.
  - `LLM_ENABLED=true` in `.env` (otherwise the agent returns canned text and
    the data cases will fail on purpose — that is the signal it is not live).

Usage:
  python3 scripts/agent_smoke_test.py
  API_URL=http://localhost:8000 python3 scripts/agent_smoke_test.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
CHAT_ENDPOINT = f"{API_URL}/chat/"
TIMEOUT = 60

# Phrases the agent emits when it could NOT answer with real data. If any appear
# in a data-case answer, the pipeline did not complete end-to-end.
FALLBACK_MARKERS = (
    "não consegui responder com dados reais",
    "resposta canned",
    "não tem um provedor",
    "camada gold ainda não possui",
    "provedor de llm configurado",
)


class Case:
    def __init__(self, name, question, kind, expect_table=None):
        self.name = name
        self.question = question
        self.kind = kind  # "data" | "non_data"
        self.expect_table = expect_table


# 5 cases grounded in the gold schema (gold_escola, gold_matricula,
# gold_rendimento, gold_despesas) plus one non-data case to exercise the
# classify_intent -> compose_answer branch.
CASES = [
    Case(
        "escolas_por_municipio",
        "Quantas escolas existem por município? Liste os 10 municípios com mais escolas.",
        "data",
        expect_table="gold_escola",
    ),
    Case(
        "matriculas_por_turno",
        "Qual o total de alunos matriculados por turno?",
        "data",
        expect_table="gold_matricula",
    ),
    Case(
        "top_municipios_aprovados",
        "Quais os 5 municípios com maior número de alunos aprovados?",
        "data",
        expect_table="gold_rendimento",
    ),
    Case(
        "despesas_por_funcao",
        "Qual o valor total pago em despesas agrupado por função? Mostre as 5 maiores.",
        "data",
        expect_table="gold_despesas",
    ),
    Case(
        "chitchat_capabilities",
        "Olá! O que você consegue fazer?",
        "non_data",
    ),
]


def call_chat(question: str) -> tuple[int, dict]:
    payload = json.dumps({"question": question, "history": []}).encode()
    req = urllib.request.Request(
        CHAT_ENDPOINT, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, {"_error": exc.read().decode(errors="replace")}


def validate(case: Case, status: int, body: dict) -> list[str]:
    """Return a list of failure reasons (empty == pass)."""
    fails = []
    if status != 200:
        return [f"HTTP {status}: {body.get('_error', body)}"]

    answer = (body.get("answer") or "").strip()
    sql = (body.get("sql") or "").strip()

    if len(answer) < 10:
        fails.append(f"answer too short: {answer!r}")

    if case.kind == "data":
        if not sql:
            fails.append("expected SQL, got none (is LLM_ENABLED=true?)")
        else:
            low = sql.lower()
            if not low.lstrip().startswith("select"):
                fails.append(f"SQL is not a SELECT: {sql[:80]!r}")
            if "gold" not in low:
                fails.append("SQL does not reference the gold schema")
            if case.expect_table and case.expect_table not in low:
                fails.append(f"SQL does not use expected table {case.expect_table}")
        for marker in FALLBACK_MARKERS:
            if marker in answer.lower():
                fails.append(f"answer is a fallback (matched {marker!r})")
                break
    else:  # non_data
        if sql:
            fails.append(f"non-data question should not produce SQL, got: {sql[:80]!r}")

    return fails


def main() -> int:
    print(f"Target: {CHAT_ENDPOINT}\n")
    results = []
    for case in CASES:
        status, body = call_chat(case.question)
        fails = validate(case, status, body)
        ok = not fails
        results.append(ok)
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {case.name} ({case.kind})")
        print(f"       Q: {case.question}")
        if status == 200:
            sql = (body.get("sql") or "").replace("\n", " ").strip()
            answer = (body.get("answer") or "").replace("\n", " ").strip()
            print(f"       SQL: {sql[:160] or '(none)'}")
            print(f"       A:   {answer[:160]}")
            print(f"       chart: {'yes' if body.get('chart') else 'no'}")
        for reason in fails:
            print(f"       ✗ {reason}")
        print()

    passed = sum(results)
    total = len(results)
    print(f"== {passed}/{total} passed ==")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

"""Golden behavior-parity assertions over every routing path."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from api.agent.nodes import _FALLBACK_CHITCHAT, _FALLBACK_GOLD_EMPTY

from .harness import EMPTY_CATALOG, Scenario, run_scenario

_ANSWER = "Resposta redigida pelo LLM."
_FAIL_PREFIX = "Não consegui responder com dados reais"


@dataclass
class Expected:
    intent: str
    path: tuple[str, ...]
    chart_present: bool
    answer_exact: str | None = None
    answer_prefix: str | None = None
    sql_contains: tuple[str, ...] = field(default_factory=tuple)


CASES: list[tuple[Scenario, Expected]] = [
    (
        Scenario(
            name="data_happy_no_chart",
            intent="data",
            sqls=["SELECT ano, total FROM gold.gold_matricula"],
            answer=_ANSWER,
            db_rows=[{"ano": 2023, "total": 42, "rede": "publica"}],
        ),
        Expected(
            intent="data",
            path=(
                "classify_intent",
                "retrieve_schema",
                "generate_sql",
                "validate_sql",
                "execute_sql",
                "decide_chart",
                "compose_answer",
            ),
            chart_present=False,
            answer_exact=_ANSWER,
            sql_contains=("gold.gold_matricula", "LIMIT"),
        ),
    ),
    (
        Scenario(
            name="data_with_chart",
            intent="data",
            sqls=["SELECT rede, total FROM gold.gold_matricula"],
            answer=_ANSWER,
            db_rows=[{"rede": "publica", "total": 10}, {"rede": "privada", "total": 5}],
        ),
        Expected(
            intent="data",
            path=(
                "classify_intent",
                "retrieve_schema",
                "generate_sql",
                "validate_sql",
                "execute_sql",
                "decide_chart",
                "render_chart",
                "compose_answer",
            ),
            chart_present=True,
            answer_exact=_ANSWER,
        ),
    ),
    (
        Scenario(
            name="repair_then_ok",
            intent="data",
            sqls=["SELECT * FROM bronze.x", "SELECT ano FROM gold.gold_matricula"],
            answer=_ANSWER,
            db_rows=[{"ano": 2023, "total": 42}],
        ),
        Expected(
            intent="data",
            path=(
                "classify_intent",
                "retrieve_schema",
                "generate_sql",
                "validate_sql",
                "repair_sql",
                "validate_sql",
                "execute_sql",
                "decide_chart",
                "compose_answer",
            ),
            chart_present=False,
            answer_exact=_ANSWER,
            sql_contains=("gold.gold_matricula",),
        ),
    ),
    (
        Scenario(
            name="repair_give_up",
            intent="data",
            sqls=[
                "SELECT * FROM bronze.x",
                "SELECT * FROM bronze.y",
                "SELECT * FROM bronze.z",
            ],
        ),
        Expected(
            intent="data",
            path=(
                "classify_intent",
                "retrieve_schema",
                "generate_sql",
                "validate_sql",
                "repair_sql",
                "validate_sql",
                "repair_sql",
                "validate_sql",
                "compose_answer",
            ),
            chart_present=False,
            answer_prefix=_FAIL_PREFIX,
        ),
    ),
    (
        Scenario(
            name="execute_fallback",
            intent="data",
            sqls=["SELECT ano FROM gold.gold_matricula"],
            db_raises=True,
        ),
        Expected(
            intent="data",
            path=(
                "classify_intent",
                "retrieve_schema",
                "generate_sql",
                "validate_sql",
                "execute_sql",
                "compose_answer",
            ),
            chart_present=False,
            answer_prefix=_FAIL_PREFIX,
        ),
    ),
    (
        Scenario(name="non_data_chitchat", intent="chitchat", sqls=[]),
        Expected(
            intent="chitchat",
            path=("classify_intent", "compose_answer"),
            chart_present=False,
            answer_exact=_FALLBACK_CHITCHAT,
        ),
    ),
    (
        Scenario(name="gold_layer_empty", intent="data", sqls=[], catalog=EMPTY_CATALOG),
        Expected(
            intent="out_of_scope",
            path=("classify_intent", "retrieve_schema", "compose_answer"),
            chart_present=False,
            answer_exact=_FALLBACK_GOLD_EMPTY,
        ),
    ),
]


@pytest.mark.parametrize("scenario,expected", CASES, ids=[c[0].name for c in CASES])
async def test_parity(scenario: Scenario, expected: Expected, monkeypatch) -> None:
    snap = await run_scenario(scenario, monkeypatch)

    assert snap.path == expected.path
    assert snap.intent == expected.intent
    assert snap.chart_present == expected.chart_present
    if expected.answer_exact is not None:
        assert snap.answer == expected.answer_exact
    if expected.answer_prefix is not None:
        assert snap.answer.startswith(expected.answer_prefix)
    for fragment in expected.sql_contains:
        assert fragment in snap.sql

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from api.agent.charting import ChartSpec
from api.models.chat import ChatTurn

Intent = Literal["data", "chitchat", "out_of_scope"]


@dataclass
class AgentState:
    question: str
    history: list[ChatTurn] = field(default_factory=list)

    intent: Intent | None = None
    intent_reason: str = ""

    schema_context: str = ""

    sql: str = ""
    sql_errors: list[str] = field(default_factory=list)
    repair_attempts: int = 0

    rows: list[dict[str, Any]] = field(default_factory=list)
    row_summary: str = ""

    chart_spec: ChartSpec | None = None
    chart: str | None = None

    answer: str = ""

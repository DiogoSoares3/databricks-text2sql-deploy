"""Structured output schemas for LLM calls.

PydanticAI validates the model's reply against these types (retrying on schema
violations), so nodes receive typed objects instead of raw strings that need
hand-rolled fence-stripping / JSON parsing.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from api.agent.state import Intent


class IntentResult(BaseModel):
    intent: Intent


class SqlQuery(BaseModel):
    sql: str = Field(description="A single SELECT statement against the gold schema.")


class Verdict(BaseModel):
    score: int = Field(ge=1, le=5, description="Quality score on a 1-5 Likert scale.")
    rationale: str = Field(description="One short sentence justifying the score.")
    strengths: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="0-3 strengths grounding the score; empty if none. Don't invent items.",
    )
    weaknesses: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="0-3 weaknesses grounding the score; empty if none. Don't invent items.",
    )

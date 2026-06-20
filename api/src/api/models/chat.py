from typing import Literal

from pydantic import BaseModel, Field


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=100)
    # Thread id grouping traces into a session; server generates one when omitted.
    session_id: str | None = Field(default=None, max_length=128)
    user_id: str | None = Field(default=None, max_length=128)


class ChatResponse(BaseModel):
    answer: str
    chart: str | None = None
    sql: str | None = None
    # MLflow trace id for this turn — the client echoes it back to /chat/feedback.
    trace_id: str | None = None


class FeedbackRequest(BaseModel):
    trace_id: str = Field(min_length=1, max_length=128)
    positive: bool
    comment: str | None = Field(default=None, max_length=2000)
    user_id: str | None = Field(default=None, max_length=128)


class FeedbackResponse(BaseModel):
    status: Literal["ok"] = "ok"

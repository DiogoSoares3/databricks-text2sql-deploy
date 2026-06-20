from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from api.dependencies import AgentDep, SettingsDep
from api.guards import InputRejected, enforce_input
from api.models.chat import (
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    FeedbackResponse,
)
from api.services.chat_mock import generate_mock_response
from api.services.feedback import record_feedback
from api.services.sql_agent import answer

router = APIRouter()


@router.post("/", response_model=ChatResponse)
async def ask(request: ChatRequest, settings: SettingsDep, agent: AgentDep) -> ChatResponse:
    if settings.input_guards_enabled:
        try:
            enforce_input(request.question)
        except InputRejected as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.reason) from exc
    if settings.use_mock_agent:
        return await generate_mock_response(request.question, request.history)
    session_id = request.session_id or str(uuid4())
    user_id = request.user_id or "anonymous"
    return await answer(
        agent,
        request.question,
        request.history,
        session_id=session_id,
        user_id=user_id,
        settings=settings,
    )


@router.post("/feedback", response_model=FeedbackResponse)
async def feedback(request: FeedbackRequest) -> FeedbackResponse:
    await run_in_threadpool(
        record_feedback,
        request.trace_id,
        request.positive,
        request.comment,
        request.user_id,
    )
    return FeedbackResponse()

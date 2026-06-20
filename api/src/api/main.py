import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

import mlflow
import mlflow.pydantic_ai
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.agent.registry import register_judges, register_prompts
from api.agent.runtime import build_runtime
from api.config import Settings, get_settings
from api.models.error import ErrorResponse
from api.routers import chat

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()


def configure_object_store(settings: Settings) -> None:
    os.environ.setdefault("MLFLOW_S3_ENDPOINT_URL", settings.mlflow_s3_endpoint_url)
    os.environ.setdefault("AWS_ACCESS_KEY_ID", settings.aws_access_key_id)
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", settings.aws_secret_access_key)
    os.environ.setdefault("AWS_DEFAULT_REGION", settings.aws_default_region)


async def _seed_registries() -> None:
    try:
        await run_in_threadpool(register_prompts)
        await run_in_threadpool(register_judges, settings)
    except Exception as exc:
        logger.warning("startup asset registration failed (non-fatal): %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_object_store(settings)
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(settings.mlflow_experiment)

    try:
        mlflow.pydantic_ai.autolog()
    except Exception as exc:
        logger.warning("mlflow.pydantic_ai.autolog failed: %s", exc)
    logger.info("MLflow tracking URI set to %s", settings.mlflow_tracking_uri)

    if settings.register_assets_on_startup:
        await _seed_registries()

    runtime = await build_runtime(
        settings, schema_catalog_provider=lambda: app.state.schema_catalog
    )
    app.state.db_pool = runtime.pool
    app.state.schema_catalog = runtime.schema_catalog
    app.state.agent = runtime.agent

    try:
        yield
    finally:
        await runtime.pool.close()


app = FastAPI(title="Text-to-SQL Agent", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "%s %s -> %d (%.0fms) request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(detail="internal server error").model_dump(),
    )


app.include_router(chat.router, prefix="/chat", tags=["chat"])


@app.get("/health")
async def health(request: Request) -> JSONResponse:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        return JSONResponse(status_code=503, content={"status": "starting"})
    try:
        async with pool.acquire() as conn:
            await conn.execute("SELECT 1")
    except Exception:
        logger.warning("health check failed: db unreachable")
        return JSONResponse(status_code=503, content={"status": "degraded", "db": "unreachable"})
    return JSONResponse(content={"status": "ok"})

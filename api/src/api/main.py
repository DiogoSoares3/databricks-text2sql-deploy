import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager, suppress

import mlflow
import mlflow.pydantic_ai
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.agent.registry import register_judges, register_prompts
from api.agent.runtime import build_runtime
from api.agent.schema_catalog import build_schema_catalog
from api.config import get_settings
from api.models.error import ErrorResponse
from api.routers import chat
from api.services.databricks_sql import DatabricksSqlClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()


async def _seed_registries() -> None:
    try:
        await run_in_threadpool(register_prompts)
        await run_in_threadpool(register_judges, settings)
    except Exception as exc:
        logger.warning("startup asset registration failed (non-fatal): %s", exc)


async def _refresh_schema_catalog_periodically(
    app: FastAPI, client: DatabricksSqlClient, interval_seconds: int
) -> None:
    """Rebuild the gold schema catalog on a TTL so new/changed dbt models are
    picked up without a restart. Refresh failures keep the previous catalog —
    a transient warehouse/manifest hiccup must not take the agent down."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            app.state.schema_catalog = await build_schema_catalog(
                client, settings.dbt_manifest_path
            )
        except Exception as exc:
            logger.warning("schema catalog refresh failed, keeping previous catalog: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_registry_uri(settings.mlflow_registry_uri)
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
    app.state.db_client = runtime.client
    app.state.schema_catalog = runtime.schema_catalog
    app.state.agent = runtime.agent

    refresh_task = (
        asyncio.create_task(
            _refresh_schema_catalog_periodically(
                app, runtime.client, settings.schema_refresh_seconds
            )
        )
        if settings.schema_refresh_seconds > 0
        else None
    )

    yield

    if refresh_task is not None:
        refresh_task.cancel()
        with suppress(asyncio.CancelledError):
            await refresh_task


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
    client = getattr(request.app.state, "db_client", None)
    if client is None:
        return JSONResponse(status_code=503, content={"status": "starting"})
    try:
        await client.fetch("SELECT 1")
    except Exception:
        logger.warning("health check failed: warehouse unreachable")
        return JSONResponse(status_code=503, content={"status": "degraded", "db": "unreachable"})
    return JSONResponse(content={"status": "ok"})

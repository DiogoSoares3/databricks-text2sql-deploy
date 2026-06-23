"""Deploy (or update) the text-to-SQL agent's Model Serving endpoint.

Resolves the registered model's ``@champion`` alias to a concrete version and
serves it. Auto-capture is enabled so every request/response lands in a UC
inference table — the substrate Lakehouse Monitoring (Phase 5) scores online.

The served model reads its config from ``environment_vars`` (no ``.env`` in the
container); ``DATABRICKS_HOST`` + a scoped token come from the logged
``resources``, so no secret is set here.

Run (from repo root):
    cd api && uv run python ../scripts/deploy_serving.py            # dev
    cd api && uv run python ../scripts/deploy_serving.py --wait     # block until READY
"""

from __future__ import annotations

import argparse
import logging

import mlflow
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (
    AiGatewayInferenceTableConfig,
    EndpointCoreConfigInput,
    Route,
    ServedEntityInput,
    TrafficConfig,
)

from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("deploy_serving")


def _env_suffix(catalog: str) -> str:
    return catalog.removeprefix("text2sql_") or "dev"


def _enable_inference_table(w: WorkspaceClient, endpoint: str, catalog: str) -> None:
    """Best-effort AI Gateway inference table (the substrate Lakehouse Monitoring
    scores). Unsupported on Free Edition for this endpoint type — log and continue
    rather than fail the deploy; it's a config flip on the client's paid workspace."""
    try:
        w.serving_endpoints.put_ai_gateway(
            name=endpoint,
            inference_table_config=AiGatewayInferenceTableConfig(
                catalog_name=catalog, schema_name="default",
                table_name_prefix="agent_inference", enabled=True,
            ),
        )
        logger.info("inference table enabled on %s", endpoint)
    except Exception as exc:
        logger.warning("inference table not enabled (expected on Free Edition): %s",
                       str(exc).splitlines()[0])


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=settings.databricks_catalog)
    parser.add_argument("--alias", default="champion")
    parser.add_argument("--wait", action="store_true", help="Block until the endpoint is READY")
    args = parser.parse_args()

    mlflow.set_registry_uri(settings.mlflow_registry_uri)
    registered_name = f"{args.catalog}.default.agent"
    version = mlflow.MlflowClient().get_model_version_by_alias(registered_name, args.alias).version
    endpoint = f"text2sql-agent-{_env_suffix(args.catalog)}"

    # Stable entity name "champion" (shared with canary.py) so flipping a canary
    # on/off reuses the same served entity — and therefore the same already-granted
    # serving principal — instead of minting a new SP that needs re-granting.
    served = ServedEntityInput(
        name="champion",
        entity_name=registered_name,
        entity_version=version,
        scale_to_zero_enabled=True,
        workload_size="Small",
        environment_vars={
            "LLM_ENABLED": "true",
            "DATABRICKS_CATALOG": args.catalog,
            "DATABRICKS_WAREHOUSE_ID": settings.databricks_warehouse_id,
            "LLM_ENDPOINT_SQL": settings.llm.endpoint_sql,
            "LLM_ENDPOINT_SMALL": settings.llm.endpoint_small,
            "MLFLOW_EXPERIMENT": settings.mlflow_experiment,
        },
    )
    # 100% to champion — explicitly resets any prior canary traffic split.
    traffic = TrafficConfig(
        routes=[Route(served_model_name="champion", traffic_percentage=100)]
    )
    config = EndpointCoreConfigInput(
        name=endpoint, served_entities=[served], traffic_config=traffic
    )

    w = WorkspaceClient()
    exists = any(e.name == endpoint for e in w.serving_endpoints.list())
    logger.info("%s endpoint %s → %s v%s", "updating" if exists else "creating", endpoint,
                registered_name, version)
    if exists:
        w.serving_endpoints.update_config(
            name=endpoint, served_entities=[served], traffic_config=traffic
        )
    else:
        w.serving_endpoints.create(name=endpoint, config=config)

    _enable_inference_table(w, endpoint, args.catalog)

    if args.wait:
        logger.info("waiting for %s to become READY (can take several minutes)...", endpoint)
        w.serving_endpoints.wait_get_serving_endpoint_not_updating(name=endpoint)

    state = w.serving_endpoints.get(name=endpoint).state
    logger.info("endpoint %s: ready=%s config_update=%s", endpoint,
                getattr(state, "ready", None), getattr(state, "config_update", None))
    print(endpoint)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

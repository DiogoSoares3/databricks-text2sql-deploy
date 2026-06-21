"""Log the text-to-SQL ChatAgent to MLflow and register it to Unity Catalog.

Packages the pydantic_graph agent (via ``agent/serving/entrypoint.py``, a
models-from-code entrypoint) as an MLflow model, logs it to the workspace
experiment, registers a new version to ``<catalog>.default.agent``, and points
the ``@champion`` alias at it. ``deploy_serving.py`` then serves that alias.

The ``resources`` list is what makes serving work without a hand-managed token:
Model Serving mints a short-lived M2M credential scoped to exactly these
endpoints + warehouse and injects it, so ``WorkspaceClient()`` and the LLM
client authenticate automatically inside the served container.

Run (from repo root):
    cd api && uv run python ../scripts/log_agent.py            # dev catalog
    cd api && uv run python ../scripts/log_agent.py --catalog text2sql_hml
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import mlflow
from mlflow.models.resources import DatabricksServingEndpoint, DatabricksSQLWarehouse

from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("log_agent")

_API_SRC = Path(__file__).resolve().parent.parent / "api" / "src"
_ENTRYPOINT = _API_SRC / "api" / "agent" / "serving" / "entrypoint.py"
_CODE_PATH = _API_SRC / "api"

# Only what the served model imports — not the FastAPI server stack.
_PIP_REQUIREMENTS = [
    "mlflow>=3.13",
    "pydantic>=2.7",
    "pydantic-settings>=2.3",
    "databricks-sdk>=0.30",
    "pydantic-ai-slim[openai]>=1.106.0",
    "openai>=1.40",
    "sqlglot>=25",
    "pyresilience>=0.4.0",
    "matplotlib>=3.9",
    "httpx>=0.27",
]


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=settings.databricks_catalog,
                        help="UC catalog for the registered model (text2sql_{dev,hml,prod})")
    parser.add_argument("--alias", default="champion",
                        help="UC model alias to move to the new version")
    args = parser.parse_args()

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_registry_uri(settings.mlflow_registry_uri)
    mlflow.set_experiment(settings.mlflow_experiment)

    registered_name = f"{args.catalog}.default.agent"
    resources = [
        DatabricksServingEndpoint(endpoint_name=settings.llm.endpoint_sql),
        DatabricksServingEndpoint(endpoint_name=settings.llm.endpoint_small),
        DatabricksSQLWarehouse(warehouse_id=settings.databricks_warehouse_id),
    ]

    logger.info("logging agent → experiment %s, registering %s", settings.mlflow_experiment,
                registered_name)
    with mlflow.start_run(run_name="log-agent"):
        info = mlflow.pyfunc.log_model(
            name="agent",
            python_model=str(_ENTRYPOINT),
            code_paths=[str(_CODE_PATH)],
            pip_requirements=_PIP_REQUIREMENTS,
            resources=resources,
            registered_model_name=registered_name,
            metadata={"task": "agent/v1/chat"},
        )

    client = mlflow.MlflowClient()
    version = info.registered_model_version
    client.set_registered_model_alias(name=registered_name, alias=args.alias, version=version)
    logger.info("registered %s v%s and set @%s", registered_name, version, args.alias)
    print(f"{registered_name}\t{version}\t@{args.alias}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

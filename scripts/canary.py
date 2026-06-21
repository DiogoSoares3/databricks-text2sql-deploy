"""Online A/B canary: serve @champion and @challenger on one endpoint, split traffic.

The deployment-strategy rehearsal: register a candidate as `@challenger`
(`log_agent.py --alias challenger`), then route a slice of live traffic to it
beside the incumbent `@champion`. Compare them online (per served-entity feedback /
traces on a paid workspace), then `--promote` the winner — which moves the
`@champion` alias to the challenger's version and serves it at 100%.

    cd api && uv run python ../scripts/canary.py --challenger-pct 10   # 90/10 canary
    cd api && uv run python ../scripts/canary.py --promote             # challenger -> champion

Both served entities carry the same env as a normal deploy. The serving principal
still rotates per config change, so run grant_serving.py afterwards.
"""

from __future__ import annotations

import argparse
import logging

import mlflow
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import Route, ServedEntityInput, TrafficConfig

from api.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("canary")


def _served(name: str, registered: str, version: str, catalog: str, settings) -> ServedEntityInput:
    return ServedEntityInput(
        name=name,
        entity_name=registered,
        entity_version=version,
        scale_to_zero_enabled=True,
        workload_size="Small",
        environment_vars={
            "LLM_ENABLED": "true",
            "DATABRICKS_CATALOG": catalog,
            "DATABRICKS_WAREHOUSE_ID": settings.databricks_warehouse_id,
            "LLM_ENDPOINT_SQL": settings.llm.endpoint_sql,
            "LLM_ENDPOINT_SMALL": settings.llm.endpoint_small,
            "MLFLOW_EXPERIMENT": settings.mlflow_experiment,
        },
    )


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=settings.databricks_catalog)
    parser.add_argument("--challenger-pct", type=int, default=10,
                        help="Percent of traffic to the challenger (0-100)")
    parser.add_argument("--promote", action="store_true",
                        help="Move @champion to the challenger version and serve it 100%%")
    args = parser.parse_args()

    mlflow.set_registry_uri(settings.mlflow_registry_uri)
    registered = f"{args.catalog}.default.agent"
    env = args.catalog.removeprefix("text2sql_") or "dev"
    endpoint = f"text2sql-agent-{env}"
    client = mlflow.MlflowClient()
    w = WorkspaceClient()

    if args.promote:
        chal_v = client.get_model_version_by_alias(registered, "challenger").version
        client.set_registered_model_alias(registered, "champion", chal_v)
        served = [_served("champion", registered, chal_v, args.catalog, settings)]
        traffic = TrafficConfig(
            routes=[Route(served_model_name="champion", traffic_percentage=100)]
        )
        logger.info("promoting challenger v%s → @champion, serving 100%%", chal_v)
    else:
        champ_v = client.get_model_version_by_alias(registered, "champion").version
        chal_v = client.get_model_version_by_alias(registered, "challenger").version
        champ_pct = 100 - args.challenger_pct
        served = [
            _served("champion", registered, champ_v, args.catalog, settings),
            _served("challenger", registered, chal_v, args.catalog, settings),
        ]
        traffic = TrafficConfig(routes=[
            Route(served_model_name="champion", traffic_percentage=champ_pct),
            Route(served_model_name="challenger", traffic_percentage=args.challenger_pct),
        ])
        logger.info("canary on %s: champion v%s (%d%%) + challenger v%s (%d%%)",
                    endpoint, champ_v, champ_pct, chal_v, args.challenger_pct)

    w.serving_endpoints.update_config(
        name=endpoint, served_entities=served, traffic_config=traffic
    )
    logger.info("endpoint %s updating — run grant_serving.py once it is READY", endpoint)
    print(endpoint)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

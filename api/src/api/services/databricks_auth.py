"""Shared Databricks endpoint URL + token resolution for OpenAI-compatible clients.

Databricks Model Serving exposes an OpenAI-compatible API at
``{host}/serving-endpoints`` where the ``model`` is the serving endpoint name.
Both the agent LLM client and the judge point PydanticAI's ``OpenAIProvider`` here.

``resolve_token`` returns a static bearer token for the OpenAI client: the
configured ``databricks_token`` if set, otherwise one minted from the SDK's unified
auth (CLI OAuth locally; the service-principal identity when running as a served
model). Resolved once at provider construction.
"""

from __future__ import annotations

from databricks.sdk import WorkspaceClient


def serving_base_url(host: str) -> str:
    return f"{host.rstrip('/')}/serving-endpoints"


def resolve_token(host: str, token: str | None) -> str:
    if token:
        return token
    headers = WorkspaceClient(host=host).config.authenticate()
    auth = headers.get("Authorization", "") if headers else ""
    return auth.split(" ", 1)[1] if " " in auth else auth

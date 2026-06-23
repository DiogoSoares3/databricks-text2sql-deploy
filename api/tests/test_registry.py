"""Unit test for the registration hook's safe no-op path."""

from __future__ import annotations

from api.agent.registry import RegisterReport, register_judges
from api.config import Settings


def _settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        databricks_host="https://test.cloud.databricks.com",
        databricks_warehouse_id="test-warehouse",
        mlflow_experiment="/Shared/test",
        **overrides,
    )


def test_register_judges_soft_skips_when_disabled() -> None:
    report = register_judges(_settings(judge={"llm_endpoint": ""}))
    assert report == RegisterReport(0, 0)

"""Unit tests for Settings validators and derived properties."""

from __future__ import annotations

from api.config import Settings


def _settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        databricks_host="https://test.cloud.databricks.com",
        databricks_warehouse_id="test-warehouse",
        mlflow_experiment="/Shared/test",
        **overrides,
    )


def test_blank_temperature_becomes_none() -> None:
    s = _settings(llm={"temperature": ""}, judge={"temperature": "  "})
    assert s.llm.temperature is None
    assert s.judge.temperature is None


def test_numeric_temperature_preserved() -> None:
    s = _settings(llm={"temperature": "0.5"})
    assert s.llm.temperature == 0.5


def test_judge_disabled_when_endpoint_blank() -> None:
    assert _settings(judge={"llm_endpoint": ""}).judge.enabled is False
    assert _settings(judge={"llm_endpoint": "   "}).judge.enabled is False


def test_judge_enabled_when_endpoint_set() -> None:
    assert _settings(judge={"llm_endpoint": "judge-openai"}).judge.enabled is True

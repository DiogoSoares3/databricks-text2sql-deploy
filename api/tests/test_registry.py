"""Unit test for the registration hook's safe no-op path."""

from __future__ import annotations

from api.agent.registry import RegisterReport, register_judges
from api.config import Settings


def _settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql://x",
        api_reader_dsn="postgresql://api_reader@db/gold",
        **overrides,
    )


def test_register_judges_soft_skips_when_disabled() -> None:
    report = register_judges(_settings(judge={"llm_endpoint": ""}))
    assert report == RegisterReport(0, 0)

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from api.agent.sql_guard import SQL_DEFAULT_LIMIT


def _blank_to_none(v: object) -> object:
    """Blank string → None, so an unset env var falls back to the model default."""
    return None if isinstance(v, str) and v.strip() == "" else v


class LLMSettings(BaseSettings):
    """LLM generation + resilience config. Env vars keep their flat ``LLM_`` names."""

    model_config = SettingsConfigDict(env_prefix="LLM_", env_file=".env", extra="ignore")

    enabled: bool = False
    # Databricks Foundation Model API serving-endpoint names. Must be NON-reasoning
    # instruct models: reasoning models (gpt-oss, qwen35) return structured `content`
    # arrays that PydanticAI's OpenAI client rejects.
    endpoint_sql: str = "databricks-llama-4-maverick"
    endpoint_small: str = "databricks-gemma-3-12b"
    # Blank omits temperature entirely — reasoning models reject any non-default value.
    temperature: float | None = None

    resilience_enabled: bool = True
    timeout_seconds: float = 30.0
    retry_max_attempts: int = 3
    circuit_failure_threshold: int = 5
    circuit_recovery_seconds: float = 30.0

    @field_validator("temperature", mode="before")
    @classmethod
    def _blank_temperature(cls, v: object) -> object:
        return _blank_to_none(v)


class DBSettings(BaseSettings):
    """Database resilience config (cache + connection-retry + breaker)."""

    model_config = SettingsConfigDict(env_prefix="DB_", env_file=".env", extra="ignore")

    resilience_enabled: bool = True
    cache_ttl_seconds: float = 300.0
    cache_max_size: int = 256
    retry_max_attempts: int = 2
    circuit_failure_threshold: int = 3
    circuit_recovery_seconds: float = 60.0


class JudgeSettings(BaseSettings):
    """LLM-as-judge quality-scoring config. Env vars keep their flat ``JUDGE_`` names."""

    model_config = SettingsConfigDict(env_prefix="JUDGE_", env_file=".env", extra="ignore")

    # Empty endpoint disables judge scoring entirely (agent runs unchanged, unscored).
    # When set, this is a Databricks serving-endpoint name (e.g. databricks-qwen35-122b-a10b).
    llm_endpoint: str = ""
    sample_rate: float = 1.0
    temperature: float | None = None
    pass_threshold: int = 3

    @field_validator("temperature", mode="before")
    @classmethod
    def _blank_temperature(cls, v: object) -> object:
        return _blank_to_none(v)

    @property
    def enabled(self) -> bool:
        return bool(self.llm_endpoint.strip())


class Settings(BaseSettings):
    # Databricks SQL Warehouse the agent reads gold from. Required via env — no
    # default, so no workspace identifier is hardcoded. Token optional: the SDK
    # resolves unified auth (CLI OAuth locally, the service-principal identity when
    # the agent runs as a served model) when it is unset.
    databricks_host: str
    databricks_warehouse_id: str
    databricks_catalog: str = "text2sql_dev"
    databricks_token: str | None = None

    # Managed MLflow 3 on the Databricks workspace. Tracking is the workspace
    # ("databricks"); the model registry is Unity Catalog ("databricks-uc"). The
    # experiment is a workspace path (Databricks has no path-free default) —
    # required via env so no personal workspace path is hardcoded.
    mlflow_tracking_uri: str = "databricks"
    mlflow_registry_uri: str = "databricks-uc"
    mlflow_experiment: str

    history_max_turns: int = 6

    max_repair_attempts: int = 2
    schema_refresh_seconds: int = 600
    dbt_manifest_path: str = "/dbt-manifest/manifest.json"
    sql_default_limit: int = SQL_DEFAULT_LIMIT

    register_assets_on_startup: bool = False

    use_mock_agent: bool = False

    input_guards_enabled: bool = True

    app_env: str = "development"
    app_version: str = "0.1.0"

    llm: LLMSettings = Field(default_factory=LLMSettings)
    db: DBSettings = Field(default_factory=DBSettings)
    judge: JudgeSettings = Field(default_factory=JudgeSettings)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    # Required fields are sourced from the environment/.env at runtime by
    # pydantic-settings — the static checker can't see that.
    return Settings()  # ty: ignore[missing-argument]

"""PydanticAI model client pointed at Databricks Model Serving (Foundation Model APIs).

Serving abstracts the upstream provider: switching model is a serving-endpoint
change, never a code change. Nodes call
``llm.run(endpoint, system=, user=, output_type=)`` and treat the Databricks
serving-endpoint name as the only knob. The endpoint speaks the OpenAI-compatible
API at ``{host}/serving-endpoints``.

PydanticAI validates the reply against ``output_type`` (retrying on schema
violations), so callers get a typed object instead of a raw string. The system
text becomes the agent's ``instructions`` (a byte-stable prefix that provider
prompt caches key on); the volatile question/history land in the user prompt.

When ``LLM_ENABLED`` is false (the scaffolding round), the graph never reaches
a live call: ``classify_intent`` short-circuits to ``out_of_scope`` and routing
skips every node that would call ``run``.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypeVar, cast

from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError, ModelAPIError, ModelHTTPError
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from pyresilience import (
    CircuitBreakerConfig,
    CircuitOpenError,
    ResilienceTimeoutError,
    RetryConfig,
    TimeoutConfig,
    resilient,
)

from api.config import Settings
from api.services.databricks_auth import resolve_token, serving_base_url

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Retryable statuses — other 4xx (e.g. 400 unsupported temperature) are fatal.
_TRANSIENT_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504})


class LLMUnavailableError(Exception):
    """The LLM call could not be completed — timeout, circuit open, transient
    failures exhausted, or a fatal provider error. Callers degrade gracefully
    rather than 500."""


class _TransientLLMError(Exception):
    """Internal marker for a retryable LLM failure (transient HTTP / connection
    / timeout), so retry and the breaker key on it without catching fatal 4xx."""


@dataclass
class LLMClient:
    settings: Settings
    _provider: OpenAIProvider | None = None
    _invokers: dict[str, Callable[[Agent, str], Awaitable[object]]] = field(default_factory=dict)

    @property
    def is_live(self) -> bool:
        return self.settings.llm.enabled

    def _model(self, endpoint: str) -> OpenAIChatModel:
        if self._provider is None:
            s = self.settings
            self._provider = OpenAIProvider(
                base_url=serving_base_url(s.databricks_host),
                api_key=resolve_token(s.databricks_host, s.databricks_token),
            )
        return OpenAIChatModel(endpoint, provider=self._provider)

    def _invoker(self, endpoint: str) -> Callable[[Agent, str], Awaitable[object]]:
        """A resilient (timeout + transient-retry + per-endpoint breaker) wrapper
        around one model call, built once per endpoint so each breaker is isolated."""
        if endpoint in self._invokers:
            return self._invokers[endpoint]

        cfg = self.settings.llm

        @resilient(
            timeout=TimeoutConfig(seconds=cfg.timeout_seconds, per_attempt=True),
            retry=RetryConfig(
                max_attempts=cfg.retry_max_attempts,
                delay=0.5,
                retry_on=(_TransientLLMError, ResilienceTimeoutError),
            ),
            circuit_breaker=CircuitBreakerConfig(
                failure_threshold=cfg.circuit_failure_threshold,
                recovery_timeout=cfg.circuit_recovery_seconds,
                error_types=(_TransientLLMError, ResilienceTimeoutError),
            ),
        )
        async def _invoke(agent: Agent, user: str) -> object:
            try:
                result = await agent.run(user)
            except ModelHTTPError as exc:
                if exc.status_code in _TRANSIENT_STATUS:
                    raise _TransientLLMError(str(exc)) from exc
                raise  # fatal 4xx — not retried, does not trip the breaker
            except ModelAPIError as exc:
                raise _TransientLLMError(str(exc)) from exc
            return result.output

        self._invokers[endpoint] = _invoke
        return _invoke

    async def run(
        self,
        endpoint: str,
        *,
        system: str,
        user: str,
        output_type: type[T] = str,  # ty: ignore[invalid-parameter-default]
    ) -> T:
        model_settings: ModelSettings | None = (
            {"temperature": self.settings.llm.temperature}
            if self.settings.llm.temperature is not None
            else None
        )
        agent = Agent(
            self._model(endpoint),
            output_type=output_type,
            instructions=system or None,
            model_settings=model_settings,
        )
        if not self.settings.llm.resilience_enabled:
            result = await agent.run(user)
            return cast("T", result.output)
        try:
            return cast("T", await self._invoker(endpoint)(agent, user))
        except (
            _TransientLLMError,
            ResilienceTimeoutError,
            CircuitOpenError,
            ModelAPIError,
            AgentRunError,
        ) as exc:
            logger.warning("LLM call to %s failed: %s", endpoint, exc)
            raise LLMUnavailableError(str(exc)) from exc

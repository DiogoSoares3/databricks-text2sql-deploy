"""Models-from-code entrypoint: MLflow logs the object passed to ``set_model``.

Kept side-effect-light — the runtime is built lazily on first ``predict`` — so
importing this at log time touches no warehouse or LLM endpoint.
"""

from __future__ import annotations

import mlflow

from api.agent.serving.chat_agent import Text2SqlChatAgent

mlflow.pydantic_ai.autolog()

AGENT = Text2SqlChatAgent()
mlflow.models.set_model(AGENT)

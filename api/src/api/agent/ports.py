"""Structural interfaces (ports) for the agent's injected collaborators.

Nodes depend on these ``Protocol``s, not on the concrete ``LLMClient`` /
``Database``. The concrete implementations satisfy them structurally (no explicit
subclassing), and test doubles implement the same surface — so swapping a
provider/data source, or injecting a fake, is a typed change with no node edits.
"""

from __future__ import annotations

from typing import Any, Protocol, TypeVar

T = TypeVar("T")


class LLMPort(Protocol):
    @property
    def is_live(self) -> bool: ...

    async def run(
        self,
        endpoint: str,
        *,
        system: str,
        user: str,
        output_type: type[T] = str,  # ty: ignore[invalid-parameter-default]
    ) -> T: ...


class DatabasePort(Protocol):
    async def execute_query(self, sql: str) -> list[dict[str, Any]]: ...

    async def estimate_cost(self, sql: str) -> float: ...

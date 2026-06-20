"""Render the agent's pydantic_graph state machine to docs/agent_graph.{mmd,png}.

The Mermaid source comes from the live ``GraphBuilder`` graph's ``render()`` so it
always matches the runtime routing (decision states mirror the nodes' typed
return-type unions). The PNG is rendered via mermaid.ink.

Usage (from the api/ directory):
    uv run python scripts/export_agent_graph.py
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, cast

import httpx

from api.agent.graph import build_graph

_DOCS = Path(__file__).resolve().parent.parent / "docs"
_TITLE = "text_to_sql_agent"


def main() -> int:
    graph = build_graph(cast(Any, object()))._graph
    code = graph.render(title=_TITLE, direction="TB")

    _DOCS.mkdir(exist_ok=True)
    mmd_path = _DOCS / "agent_graph.mmd"
    mmd_path.write_text(code + "\n")
    print(f"wrote {mmd_path}")

    encoded = base64.b64encode(code.encode()).decode()
    response = httpx.get(f"https://mermaid.ink/img/{encoded}?type=png", timeout=30.0)
    response.raise_for_status()
    png_path = _DOCS / "agent_graph.png"
    png_path.write_bytes(response.content)
    print(f"wrote {png_path} ({len(response.content)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

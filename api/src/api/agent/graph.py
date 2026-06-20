"""Build and run the text-to-SQL agent as a typed pydantic_graph."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import cast

from pydantic_graph import GraphBuilder
from pydantic_graph.graph_builder import Graph, GraphTask

from api.agent.deps import AgentDeps
from api.agent.nodes import ALL_NODES, ClassifyIntent
from api.agent.state import AgentState

logger = logging.getLogger(__name__)

_Graph = Graph[AgentState, AgentDeps, ClassifyIntent, None]


class CompiledAgent:
    def __init__(self, graph: _Graph, deps: AgentDeps) -> None:
        self._graph = graph
        self._deps = deps

    async def ainvoke(self, state: AgentState) -> AgentState:
        await self._graph.run(state=state, deps=self._deps, inputs=ClassifyIntent())
        return state

    async def run_with_path(self, state: AgentState) -> list[str]:
        path: list[str] = []
        async with self._graph.iter(state=state, deps=self._deps, inputs=ClassifyIntent()) as run:
            async for item in run:
                if isinstance(item, Sequence):
                    tasks = cast("Sequence[GraphTask]", item)
                    path.extend(task.node_id for task in tasks)
        return path


def build_graph(deps: AgentDeps) -> CompiledAgent:
    builder: GraphBuilder[AgentState, AgentDeps, ClassifyIntent, None] = GraphBuilder(
        state_type=AgentState,
        deps_type=AgentDeps,
        input_type=ClassifyIntent,
        output_type=type(None),
        auto_instrument=False,
    )
    for node_cls in ALL_NODES:
        builder.add(builder.node(node_cls))
    builder.add_edge(builder.start_node, ClassifyIntent)

    graph = builder.build()
    logger.info("agent graph compiled (pydantic_graph) with %d nodes", len(ALL_NODES))
    return CompiledAgent(graph, deps)

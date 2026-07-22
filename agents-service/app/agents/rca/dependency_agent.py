from typing import Any

from app.agents.rca.context_agent import _matches_service
from app.knowledge_base.graphify_client import GraphifyClient


class DependencyAgent:
    """Queries `graphify_client.py` for upstream/downstream dependencies of the
    affected service (FR-007) — the predecessor/successor edges (or, for an
    undirected graph, neighbors) of every node matching the incident's
    `service`."""

    def __init__(self, graphify_client: GraphifyClient) -> None:
        self._graphify_client = graphify_client

    def gather_dependencies(self, service: str) -> dict[str, Any]:
        graph = self._graphify_client.graph
        matched_nodes = [
            node for node, data in graph.nodes(data=True) if _matches_service(node, data, service)
        ]

        upstream: set[str] = set()
        downstream: set[str] = set()
        for node in matched_nodes:
            if graph.is_directed():
                upstream.update(graph.predecessors(node))
                downstream.update(graph.successors(node))
            else:
                downstream.update(graph.neighbors(node))

        return {
            "service": service,
            "upstream": sorted(upstream - set(matched_nodes)),
            "downstream": sorted(downstream - set(matched_nodes)),
        }

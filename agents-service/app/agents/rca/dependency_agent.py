from typing import Any

from app.agents.rca.context_agent import _matches_service
from app.knowledge_base.graphify_client import GraphifyClient
from app.tracing import tracer


class DependencyAgent:
    """Queries `graphify_client.py` for upstream/downstream dependencies of the
    affected service (FR-007) — the predecessor/successor edges (or, for an
    undirected graph, neighbors) of every node matching the incident's
    `service`."""

    def __init__(self, graphify_client: GraphifyClient) -> None:
        self._graphify_client = graphify_client

    def gather_dependencies(self, service: str) -> dict[str, Any]:
        with tracer.start_as_current_span(
            "rca.dependency_agent.gather_dependencies", attributes={"incident.service": service}
        ) as span:
            graph = self._graphify_client.graph
            matched_nodes = [
                node
                for node, data in graph.nodes(data=True)
                if _matches_service(node, data, service)
            ]

            upstream: set[str] = set()
            downstream: set[str] = set()
            for node in matched_nodes:
                if graph.is_directed():
                    upstream.update(graph.predecessors(node))
                    downstream.update(graph.successors(node))
                else:
                    downstream.update(graph.neighbors(node))

            upstream_sorted = sorted(upstream - set(matched_nodes))
            downstream_sorted = sorted(downstream - set(matched_nodes))
            span.set_attribute("rca.dependency.upstream_count", len(upstream_sorted))
            span.set_attribute("rca.dependency.downstream_count", len(downstream_sorted))
            return {
                "service": service,
                "upstream": upstream_sorted,
                "downstream": downstream_sorted,
            }

from typing import Any

from app.knowledge_base.graphify_client import GraphifyClient
from app.tracing import tracer

MAX_MATCHED_NODES = 20


def _matches_service(node: str, data: dict[str, Any], service: str) -> bool:
    needle = service.lower()
    if needle in str(node).lower():
        return True
    return any(needle in str(value).lower() for value in data.values())


class ContextAgent:
    """Queries `graphify_client.py` for the affected component's code/service
    context (FR-006) — nodes in the codebase graph whose id or attributes
    reference the incident's `service`."""

    def __init__(self, graphify_client: GraphifyClient) -> None:
        self._graphify_client = graphify_client

    def gather_context(self, service: str) -> dict[str, Any]:
        with tracer.start_as_current_span(
            "rca.context_agent.gather_context", attributes={"incident.service": service}
        ) as span:
            graph = self._graphify_client.graph
            matched = [
                {"node": node, **data}
                for node, data in graph.nodes(data=True)
                if _matches_service(node, data, service)
            ][:MAX_MATCHED_NODES]
            span.set_attribute("rca.context.matched_node_count", len(matched))
            return {"service": service, "matched_nodes": matched}

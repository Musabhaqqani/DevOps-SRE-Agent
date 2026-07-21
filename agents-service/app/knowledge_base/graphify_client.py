from pathlib import Path

import networkx as nx
from graphify.build import build_from_json
from graphify.extract import collect_files, extract


class GraphifyClient:
    """Wraps the Graphify SDK to build/load a knowledge graph of a
    Video-Streaming-App checkout (research.md §1). Connection/load only —
    query methods (Context Agent, Dependency Agent) land in a later phase."""

    def __init__(self, checkout_path: Path) -> None:
        self._checkout_path = checkout_path
        self._graph: nx.Graph | None = None

    def load(self) -> nx.Graph:
        files = collect_files(self._checkout_path)
        extraction = extract(files, root=self._checkout_path)
        self._graph = build_from_json(extraction, root=self._checkout_path)
        return self._graph

    @property
    def graph(self) -> nx.Graph:
        if self._graph is None:
            raise RuntimeError("Graphify graph has not been loaded yet — call load() first")
        return self._graph

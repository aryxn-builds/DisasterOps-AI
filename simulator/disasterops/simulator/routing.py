from dataclasses import dataclass
from itertools import pairwise

import networkx as nx

from .schema import Edge, Node


@dataclass(frozen=True)
class Route:
    minutes: int
    edges: tuple[Edge, ...]

    @property
    def edge_ids(self) -> tuple[str, ...]:
        return tuple(edge.id for edge in self.edges)


class RoadNetwork:
    """Cache shortest paths for the current set of open directed edges."""

    def __init__(self, nodes: list[Node], edges: list[Edge]):
        self.nodes = sorted(node.id for node in nodes)
        self.edges = sorted(
            edges,
            key=lambda edge: (
                edge.from_node,
                edge.to_node,
                edge.travel_minutes,
                edge.id,
            ),
        )
        self.closed: frozenset[str] = frozenset()
        self._rebuild()

    def set_closed(self, closed: set[str]) -> None:
        if self.closed != closed:
            self.closed = frozenset(closed)
            self._rebuild()

    def _rebuild(self) -> None:
        self._graph = nx.DiGraph()
        self._graph.add_nodes_from(self.nodes)
        for edge in self.edges:
            if edge.id not in self.closed and not self._graph.has_edge(
                edge.from_node, edge.to_node
            ):
                self._graph.add_edge(
                    edge.from_node, edge.to_node, weight=edge.travel_minutes, edge=edge
                )
        self._paths: dict[str, tuple[dict[str, int], dict[str, list[str]]]] = {}

    def shortest(self, start: str, end: str) -> Route | None:
        if start not in self._paths:
            self._paths[start] = nx.single_source_dijkstra(self._graph, start)
        distances, paths = self._paths[start]
        if end not in paths:
            return None
        path = paths[end]
        return Route(
            minutes=distances[end],
            edges=tuple(
                self._graph[left][right]["edge"] for left, right in pairwise(path)
            ),
        )

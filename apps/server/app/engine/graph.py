from collections import deque
from typing import Any

from app.models import WFEdge, WFNode
from app.registry.specs import get_spec


class GraphError(Exception):
    pass


def topological_order(nodes: list[WFNode], edges: list[WFEdge]) -> list[str]:
    ids = [node.id for node in nodes]
    indegree = {node_id: 0 for node_id in ids}
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in ids}
    for edge in edges:
        if edge.source in adjacency and edge.target in indegree:
            adjacency[edge.source].append(edge.target)
            indegree[edge.target] += 1
    queue = deque(node_id for node_id in ids if indegree[node_id] == 0)
    ordered: list[str] = []
    while queue:
        current = queue.popleft()
        ordered.append(current)
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)
    if len(ordered) != len(ids):
        raise GraphError("graph contains a cycle")
    return ordered


def downstream_ids(start: str, edges: list[WFEdge]) -> set[str]:
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        adjacency.setdefault(edge.source, []).append(edge.target)
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        for neighbor in adjacency.get(current, []):
            if neighbor not in seen:
                seen.add(neighbor)
                stack.append(neighbor)
    return seen


def resolve_inputs(
    node: WFNode,
    nodes: list[WFNode],
    edges: list[WFEdge],
    outputs_by_node: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    spec = get_spec(node.type)
    if spec is None:
        raise GraphError(f"unknown node type: {node.type}")
    by_id = {item.id: item for item in nodes}
    inputs: dict[str, Any] = {}
    for port in spec.inputs:
        incoming = next(
            (
                edge
                for edge in edges
                if edge.target == node.id and edge.target_port == port.name
            ),
            None,
        )
        if incoming is None:
            if port.required:
                raise GraphError(f"missing required input: {node.id}.{port.name}")
            continue
        source = by_id.get(incoming.source)
        if source is None:
            raise GraphError(f"missing source node: {incoming.source}")
        inputs[port.name] = outputs_by_node.get(source.id, {}).get(
            incoming.source_port
        )
    return inputs

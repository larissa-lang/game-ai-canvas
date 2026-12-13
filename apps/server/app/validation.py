from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

from app.models import WFEdge, WFNode
from app.registry.specs import get_spec


@dataclass(frozen=True)
class ValidationError:
    code: str
    message: str
    path: str | None = None


def validate_graph(nodes: list[WFNode], edges: list[WFEdge]) -> list[ValidationError]:
    errors: list[ValidationError] = []
    node_by_id: dict[str, WFNode] = {}

    for node in nodes:
        if node.id in node_by_id:
            errors.append(ValidationError("E_BAD_REF", f"节点 id 重复: {node.id}", "nodes"))
        node_by_id[node.id] = node

    seen_edge_ids: set[str] = set()
    inbound: dict[tuple[str, str], int] = {}

    for edge in edges:
        if edge.id in seen_edge_ids:
            errors.append(ValidationError("E_BAD_REF", f"连线 id 重复: {edge.id}", "edges"))
        seen_edge_ids.add(edge.id)

        source = node_by_id.get(edge.source)
        target = node_by_id.get(edge.target)
        if source is None or target is None:
            errors.append(
                ValidationError("E_BAD_REF", f"连线 {edge.id} 引用了不存在的节点", "edges")
            )
            continue

        source_spec = get_spec(source.type)
        target_spec = get_spec(target.type)
        source_port = (
            next((p for p in source_spec.outputs if p.name == edge.source_port), None)
            if source_spec
            else None
        )
        target_port = (
            next((p for p in target_spec.inputs if p.name == edge.target_port), None)
            if target_spec
            else None
        )
        if source_port is None or target_port is None:
            errors.append(
                ValidationError(
                    "E_PORT_MISMATCH",
                    f"连线 {edge.id} 的端口不存在",
                    "edges",
                )
            )
            continue
        if source_port.type != target_port.type:
            errors.append(
                ValidationError(
                    "E_PORT_MISMATCH",
                    f"端口类型不兼容: {source_port.type} -> {target_port.type}",
                    "edges",
                )
            )
        key = (edge.target, edge.target_port)
        inbound[key] = inbound.get(key, 0) + 1
        if inbound[key] > 1:
            errors.append(
                ValidationError(
                    "E_PORT_OCCUPIED",
                    f"输入端口 {edge.target}.{edge.target_port} 只能连接一条线",
                    "edges",
                )
            )

    for node in nodes:
        if get_spec(node.type) is None:
            errors.append(
                ValidationError("E_UNKNOWN_TYPE", f"未知节点类型: {node.type}", f"nodes/{node.id}")
            )

    if has_cycle(node_by_id.keys(), edges):
        errors.append(ValidationError("E_CYCLE", "图中存在环", "edges"))

    return errors


def has_cycle(node_ids: Iterable[str], edges: list[WFEdge]) -> bool:
    ids = list(node_ids)
    indegree = {node_id: 0 for node_id in ids}
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in ids}

    for edge in edges:
        if edge.source in adjacency and edge.target in indegree:
            adjacency[edge.source].append(edge.target)
            indegree[edge.target] += 1

    queue = deque(node_id for node_id, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)

    return visited != len(ids)


def validate_for_run(
    nodes: list[WFNode],
    edges: list[WFEdge],
) -> list[ValidationError]:
    errors = validate_graph(nodes, edges)
    for node in nodes:
        spec = get_spec(node.type)
        if spec is None:
            continue
        for port in spec.inputs:
            if not port.required:
                continue
            incoming = [
                edge
                for edge in edges
                if edge.target == node.id and edge.target_port == port.name
            ]
            if len(incoming) != 1:
                errors.append(
                    ValidationError(
                        "E_REQUIRED_INPUT_MISSING",
                        f"节点 {node.id} 缺少必填输入 {port.name}",
                        f"nodes/{node.id}/{port.name}",
                    )
                )
    return errors

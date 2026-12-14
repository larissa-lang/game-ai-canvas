import copy
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import jsonschema

from app.agent.ops import (
    AddNodeOp,
    AgentOp,
    ConnectOp,
    DisconnectOp,
    RemoveNodeOp,
    UpdateConfigOp,
)
from app.models import Position, WFEdge, WFNode
from app.registry.specs import get_spec
from app.validation import validate_graph


@dataclass(frozen=True)
class OpError:
    code: str
    message: str
    path: str | None = None


class OpValidationError(Exception):
    def __init__(self, errors: list[OpError]):
        super().__init__("invalid agent ops")
        self.errors = errors


def _error(code: str, message: str, path: str | None = None) -> OpValidationError:
    return OpValidationError([OpError(code, message, path)])


def _new_id(prefix: str, existing: set[str]) -> str:
    while True:
        candidate = f"{prefix}-{uuid4().hex[:8]}"
        if candidate not in existing:
            return candidate


def _config_errors(node: WFNode) -> list[OpError]:
    spec = get_spec(node.type)
    if spec is None:
        return []
    validator = jsonschema.Draft202012Validator(spec.config_schema or {})
    errors: list[OpError] = []
    for error in sorted(
        validator.iter_errors(node.config),
        key=lambda item: list(item.path),
    ):
        path = "/".join(str(part) for part in error.path)
        location = f"nodes/{node.id}/config"
        if path:
            location = f"{location}/{path}"
        errors.append(OpError("E_BAD_CONFIG", error.message, location))
    return errors


def apply_ops(
    nodes: list[WFNode],
    edges: list[WFEdge],
    ops: list[AgentOp],
    locked_node_ids: list[str] | tuple[str, ...] = (),
) -> tuple[list[WFNode], list[WFEdge], list[AgentOp]]:
    result_nodes = [node.model_copy(deep=True) for node in nodes]
    result_edges = [edge.model_copy(deep=True) for edge in edges]
    applied: list[AgentOp] = []
    locked = set(locked_node_ids)
    touched: set[str] = set()

    for index, op in enumerate(ops):
        path = f"ops/{index}"
        node_by_id = {node.id: node for node in result_nodes}

        if isinstance(op, AddNodeOp):
            spec = get_spec(op.node_type)
            if spec is None:
                raise _error(
                    "E_UNKNOWN_TYPE",
                    f"未知节点类型: {op.node_type}",
                    path,
                )
            if op.id is not None and op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            if op.id is not None and op.id in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    f"节点 id 重复: {op.id}",
                    path,
                )
            node_id = op.id or _new_id("node", set(node_by_id))
            position = op.position or Position(
                x=80 + (len(result_nodes) % 4) * 260,
                y=80 + (len(result_nodes) // 4) * 160,
            )
            config = (
                copy.deepcopy(op.config)
                if op.config is not None
                else copy.deepcopy(spec.default_config)
            )
            new_node = WFNode(
                id=node_id,
                type=op.node_type,
                position=position,
                config=config,
            )
            result_nodes.append(new_node)
            touched.add(node_id)
            applied.append(
                AddNodeOp(
                    node_type=op.node_type,
                    id=node_id,
                    position=position,
                    config=config,
                )
            )
            continue

        if isinstance(op, RemoveNodeOp):
            if op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            if op.id not in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    f"节点不存在: {op.id}",
                    path,
                )
            # 删除节点会级联删除关联边；不能借此改变锁定节点的连接关系。
            locked_neighbors = {
                edge.source if edge.target == op.id else edge.target
                for edge in result_edges
                if edge.source == op.id or edge.target == op.id
            } & locked
            if locked_neighbors:
                raise _error(
                    "E_NODE_LOCKED",
                    "删除节点会移除锁定节点的关联边: "
                    + ", ".join(sorted(locked_neighbors)),
                    path,
                )
            result_nodes = [
                node for node in result_nodes if node.id != op.id
            ]
            result_edges = [
                edge
                for edge in result_edges
                if edge.source != op.id and edge.target != op.id
            ]
            applied.append(op)
            continue

        if isinstance(op, ConnectOp):
            # 新增连线不改变锁定节点自身；主演示允许选中 code 时继续加下游。
            if op.source not in node_by_id or op.target not in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    "连线引用了不存在的节点",
                    path,
                )
            result_edges.append(
                WFEdge(
                    id=_new_id(
                        "edge", {edge.id for edge in result_edges}
                    ),
                    source=op.source,
                    source_port=op.source_port,
                    target=op.target,
                    target_port=op.target_port,
                )
            )
            applied.append(op)
            continue

        if isinstance(op, DisconnectOp):
            edge = next(
                (
                    item
                    for item in result_edges
                    if item.id == op.edge_id
                ),
                None,
            )
            if edge is None:
                raise _error(
                    "E_BAD_REF",
                    f"连线不存在: {op.edge_id}",
                    path,
                )
            locked_refs = {edge.source, edge.target} & locked
            if locked_refs:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {', '.join(sorted(locked_refs))}",
                    path,
                )
            result_edges = [
                item for item in result_edges if item.id != op.edge_id
            ]
            applied.append(op)
            continue

        if isinstance(op, UpdateConfigOp):
            if op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            node = node_by_id.get(op.id)
            if node is None:
                raise _error(
                    "E_BAD_REF",
                    f"节点不存在: {op.id}",
                    path,
                )
            node.config = {**node.config, **copy.deepcopy(op.patch)}
            touched.add(op.id)
            applied.append(op)
            continue

        raise _error("E_BAD_REF", f"未知操作: {op}", path)

    graph_errors = validate_graph(result_nodes, result_edges)
    if graph_errors:
        raise OpValidationError(
            [
                OpError(error.code, error.message, error.path)
                for error in graph_errors
            ]
        )

    config_errors: list[OpError] = []
    for node in result_nodes:
        if node.id in touched:
            config_errors.extend(_config_errors(node))
    if config_errors:
        raise OpValidationError(config_errors)

    return result_nodes, result_edges, applied

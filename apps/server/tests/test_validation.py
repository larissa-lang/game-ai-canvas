from app.models import Position, WFEdge, WFNode
from app.validation import validate_graph


def node(node_id: str, node_type: str) -> WFNode:
    return WFNode(id=node_id, type=node_type, position=Position(x=0, y=0), config={})


def edge(edge_id: str, source: str, source_port: str, target: str, target_port: str) -> WFEdge:
    return WFEdge(
        id=edge_id,
        source=source,
        source_port=source_port,
        target=target,
        target_port=target_port,
    )


def codes(errors) -> set[str]:
    return {error.code for error in errors}


def test_valid_demo_graph_has_no_errors() -> None:
    nodes = [
        node("req", "agent.requirement"),
        node("art", "agent.art"),
        node("code", "agent.code"),
        node("review", "agent.review"),
    ]
    edges = [
        edge("e1", "req", "spec", "art", "spec"),
        edge("e2", "art", "asset_manifest", "code", "asset_manifest"),
        edge("e3", "req", "spec", "code", "spec"),
        edge("e4", "code", "code", "review", "code"),
        edge("e5", "req", "spec", "review", "spec"),
        edge("e6", "art", "image", "review", "image"),
    ]
    assert validate_graph(nodes, edges) == []


def test_required_inputs_are_not_enforced_at_edit_time() -> None:
    # 编辑期只做结构校验；required 输入未连接仍可保存。
    assert validate_graph([node("req", "agent.requirement")], []) == []
    assert validate_graph([node("code", "agent.code")], []) == []


def test_unknown_type() -> None:
    errors = validate_graph([node("x", "agent.nope")], [])
    assert "E_UNKNOWN_TYPE" in codes(errors)


def test_dangling_edge_reference() -> None:
    nodes = [node("req", "agent.requirement")]
    errors = validate_graph(nodes, [edge("e1", "req", "spec", "missing", "input")])
    assert "E_BAD_REF" in codes(errors)


def test_duplicate_node_id() -> None:
    errors = validate_graph([node("a", "task.input"), node("a", "task.input")], [])
    assert "E_BAD_REF" in codes(errors)


def test_port_type_mismatch() -> None:
    nodes = [node("art", "agent.art"), node("code", "agent.code")]
    errors = validate_graph(nodes, [edge("e1", "art", "image", "code", "spec")])
    assert "E_PORT_MISMATCH" in codes(errors)


def test_missing_port() -> None:
    nodes = [node("req", "agent.requirement"), node("art", "agent.art")]
    errors = validate_graph(nodes, [edge("e1", "req", "nope", "art", "spec")])
    assert "E_PORT_MISMATCH" in codes(errors)


def test_single_input_rule() -> None:
    nodes = [
        node("a", "agent.requirement"),
        node("b", "agent.requirement"),
        node("c", "agent.art"),
    ]
    edges = [
        edge("e1", "a", "spec", "c", "spec"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert "E_PORT_OCCUPIED" in codes(validate_graph(nodes, edges))


def test_self_loop_is_cycle() -> None:
    nodes = [node("art", "agent.art")]
    errors = validate_graph(nodes, [edge("e1", "art", "asset_manifest", "art", "spec")])
    assert "E_CYCLE" in codes(errors)


def test_multi_node_cycle() -> None:
    nodes = [node("a1", "agent.art"), node("a2", "agent.art")]
    edges = [
        edge("e1", "a1", "asset_manifest", "a2", "spec"),
        edge("e2", "a2", "asset_manifest", "a1", "spec"),
    ]
    assert "E_CYCLE" in codes(validate_graph(nodes, edges))


def test_diamond_is_not_cycle() -> None:
    nodes = [
        node("r", "agent.requirement"),
        node("r2", "agent.requirement"),
        node("a", "agent.art"),
        node("c", "agent.code"),
        node("v", "agent.review"),
    ]
    edges = [
        edge("e1", "r", "spec", "a", "spec"),
        edge("e2", "r", "spec", "c", "spec"),
        edge("e3", "r2", "spec", "c", "spec"),
        edge("e4", "a", "asset_manifest", "c", "asset_manifest"),
        edge("e5", "c", "code", "v", "code"),
    ]
    # 同一个输入端口被两条边占用，但不存在环
    assert "E_CYCLE" not in codes(validate_graph(nodes, edges))

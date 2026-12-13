import pytest

from app.engine.graph import downstream_ids, resolve_inputs, topological_order
from app.engine.state import (
    NODE_TRANSITIONS,
    RUN_TRANSITIONS,
    assert_transition,
)
from app.models import Position, WFEdge, WFNode
from app.validation import validate_for_run


def node(node_id: str, node_type: str) -> WFNode:
    return WFNode(id=node_id, type=node_type, position=Position(x=0, y=0), config={})


def edge(
    edge_id: str,
    source: str,
    source_port: str,
    target: str,
    target_port: str,
) -> WFEdge:
    return WFEdge(
        id=edge_id,
        source=source,
        source_port=source_port,
        target=target,
        target_port=target_port,
    )


def test_topological_order_is_deterministic() -> None:
    nodes = [
        node("a", "task.input"),
        node("b", "agent.requirement"),
        node("c", "agent.art"),
    ]
    edges = [
        edge("e1", "a", "text", "b", "input"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert topological_order(nodes, edges) == ["a", "b", "c"]


def test_downstream_ids() -> None:
    edges = [
        edge("e1", "a", "text", "b", "input"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert downstream_ids("b", edges) == {"c"}
    assert downstream_ids("a", edges) == {"b", "c"}


def test_resolve_inputs_reads_upstream_outputs() -> None:
    nodes = [node("r", "agent.requirement"), node("a", "agent.art")]
    edges = [edge("e1", "r", "spec", "a", "spec")]
    outputs = {"r": {"spec": {"title": "x"}}}
    assert resolve_inputs(nodes[1], nodes, edges, outputs) == {
        "spec": {"title": "x"}
    }


def test_validate_for_run_rejects_missing_required_input() -> None:
    errors = validate_for_run([node("c", "agent.code")], [])
    assert {error.code for error in errors} == {"E_REQUIRED_INPUT_MISSING"}


def test_run_transitions() -> None:
    assert_transition("queued", "running", RUN_TRANSITIONS)
    assert_transition("running", "success", RUN_TRANSITIONS)
    with pytest.raises(ValueError):
        assert_transition("success", "running", RUN_TRANSITIONS)


def test_node_transitions() -> None:
    assert_transition("queued", "running", NODE_TRANSITIONS)
    assert_transition("running", "failed", NODE_TRANSITIONS)
    assert_transition("queued", "skipped", NODE_TRANSITIONS)
    with pytest.raises(ValueError):
        assert_transition("success", "failed", NODE_TRANSITIONS)

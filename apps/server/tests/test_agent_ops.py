import pytest

from app.agent.apply import OpValidationError, apply_ops
from app.agent.ops import (
    AddNodeOp,
    ConnectOp,
    DisconnectOp,
    RemoveNodeOp,
    UpdateConfigOp,
)
from app.models import Position, WFEdge, WFNode


def base_graph() -> tuple[list[WFNode], list[WFEdge]]:
    agent_config = {
        "prompt": "",
        "model": "mock-model",
        "tools": [],
        "retry": {"max": 0, "backoffMs": 0},
    }
    nodes = [
        WFNode(
            id="task",
            type="task.input",
            position=Position(x=0, y=0),
            config={"text": "make a game"},
        ),
        WFNode(
            id="req",
            type="agent.requirement",
            position=Position(x=200, y=0),
            config=agent_config,
        ),
        WFNode(
            id="code",
            type="agent.code",
            position=Position(x=400, y=0),
            config=agent_config,
        ),
    ]
    edges = [
        WFEdge(
            id="e1",
            source="task",
            source_port="text",
            target="req",
            target_port="input",
        ),
        WFEdge(
            id="e2",
            source="req",
            source_port="spec",
            target="code",
            target_port="spec",
        ),
    ]
    return nodes, edges


def error_codes(exc: OpValidationError) -> set[str]:
    return {error.code for error in exc.errors}


def test_add_node_assigns_id_and_defaults() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, applied = apply_ops(
        nodes, edges, [AddNodeOp(node_type="agent.review")]
    )

    assert len(result_nodes) == 4
    assert len(result_edges) == 2
    added = result_nodes[-1]
    assert added.type == "agent.review"
    assert added.id
    assert added.config["retry"] == {"max": 0, "backoffMs": 0}
    assert applied[0].op == "add_node"
    assert applied[0].id == added.id


def test_add_node_explicit_id_and_config() -> None:
    nodes, edges = base_graph()
    result_nodes, _, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(
                node_type="task.input",
                id="task2",
                position=Position(x=10, y=20),
                config={"text": "second"},
            )
        ],
    )
    assert result_nodes[-1].id == "task2"
    assert result_nodes[-1].config == {"text": "second"}


def test_remove_node_cascades_edges() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes, edges, [RemoveNodeOp(id="code")]
    )
    assert [node.id for node in result_nodes] == ["task", "req"]
    assert [edge.id for edge in result_edges] == ["e1"]


def test_unknown_node_type_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(nodes, edges, [AddNodeOp(node_type="agent.unknown")])
    assert error_codes(exc.value) == {"E_UNKNOWN_TYPE"}


def test_duplicate_node_id_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [AddNodeOp(node_type="task.input", id="code")],
        )
    assert error_codes(exc.value) == {"E_BAD_REF"}


def test_missing_reference_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(nodes, edges, [RemoveNodeOp(id="missing")])
    assert error_codes(exc.value) == {"E_BAD_REF"}


def test_port_mismatch_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="task",
                    source_port="text",
                    target="code",
                    target_port="asset_manifest",
                )
            ],
        )
    assert "E_PORT_MISMATCH" in error_codes(exc.value)


def test_missing_port_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="task",
                    source_port="missing",
                    target="code",
                    target_port="asset_manifest",
                )
            ],
        )
    assert "E_PORT_MISMATCH" in error_codes(exc.value)


def test_occupied_input_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                AddNodeOp(node_type="agent.requirement", id="req2"),
                ConnectOp(
                    source="req2",
                    source_port="spec",
                    target="code",
                    target_port="spec",
                ),
            ],
        )
    assert "E_PORT_OCCUPIED" in error_codes(exc.value)


def test_output_can_fan_out_to_multiple_downstreams() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.requirement", id="req2"),
            ConnectOp(
                source="task",
                source_port="text",
                target="req2",
                target_port="input",
            ),
        ],
    )
    downstream = [
        edge.target for edge in result_edges if edge.source == "task"
    ]
    assert downstream == ["req", "req2"]


def test_batch_failure_returns_no_partial_graph() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError):
        apply_ops(
            nodes,
            edges,
            [
                AddNodeOp(node_type="task.input", id="ok"),
                RemoveNodeOp(id="missing"),
            ],
        )
    assert [node.id for node in nodes] == ["task", "req", "code"]
    assert [edge.id for edge in edges] == ["e1", "e2"]


def test_cycle_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="code",
                    source_port="code",
                    target="code",
                    target_port="spec",
                )
            ],
        )
    assert "E_CYCLE" in error_codes(exc.value)


def test_bad_config_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [UpdateConfigOp(id="code", patch={"prompt": 123})],
        )
    assert error_codes(exc.value) == {"E_BAD_CONFIG"}


def test_update_config_merges_patch() -> None:
    nodes, edges = base_graph()
    result_nodes, _, _ = apply_ops(
        nodes,
        edges,
        [UpdateConfigOp(id="code", patch={"prompt": "optimize"})],
    )
    code = next(node for node in result_nodes if node.id == "code")
    assert code.config["prompt"] == "optimize"
    assert code.config["model"] == "mock-model"


def test_disconnect_removes_edge() -> None:
    nodes, edges = base_graph()
    _, result_edges, _ = apply_ops(
        nodes, edges, [DisconnectOp(edge_id="e1")]
    )
    assert [edge.id for edge in result_edges] == ["e2"]


def test_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [RemoveNodeOp(id="code")],
            locked_node_ids=["code"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_remove_node_cannot_delete_locked_neighbor_edge() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [RemoveNodeOp(id="code")],
            locked_node_ids=["req"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_connect_from_locked_node_allowed() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.review", id="review2"),
            ConnectOp(
                source="code",
                source_port="code",
                target="review2",
                target_port="code",
            ),
        ],
        locked_node_ids=["code"],
    )
    assert any(node.id == "review2" for node in result_nodes)
    assert any(
        edge.source == "code" and edge.target == "review2"
        for edge in result_edges
    )


def test_connect_to_locked_node_allowed() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.requirement", id="req2"),
            ConnectOp(
                source="req2",
                source_port="spec",
                target="code",
                target_port="asset_manifest",
            ),
        ],
        locked_node_ids=["code"],
    )
    assert any(node.id == "req2" for node in result_nodes)
    assert any(
        edge.source == "req2" and edge.target == "code"
        for edge in result_edges
    )


def test_disconnect_edge_of_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [DisconnectOp(edge_id="e2")],
            locked_node_ids=["req"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_update_config_on_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [UpdateConfigOp(id="code", patch={"prompt": "x"})],
            locked_node_ids=["code"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}

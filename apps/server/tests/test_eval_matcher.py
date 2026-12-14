import json
from pathlib import Path

import pytest

from app.agent.apply import OpValidationError, apply_ops
from app.agent.ops import ConnectOp, DisconnectOp
from app.eval.demo import build_demo_graph
from app.eval.matcher import (
    deep_contains,
    match_expectation,
    validate_expectation,
)
from app.models import Position, WFEdge, WFNode

ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = ROOT / "eval/cases.jsonl"


def graph():
    nodes = [
        WFNode(
            id="code",
            type="agent.code",
            position=Position(x=0, y=0),
            config={"prompt": "old", "retry": {"max": 0}},
        ),
        WFNode(
            id="perf",
            type="agent.perf",
            position=Position(x=10, y=0),
            config={},
        ),
    ]
    edges = [
        WFEdge(
            id="e1",
            source="code",
            source_port="code",
            target="perf",
            target_port="code",
        )
    ]
    return nodes, edges


def test_deep_contains_checks_nested_subset() -> None:
    assert deep_contains(
        {"retry": {"max": 2, "backoffMs": 0}}, {"retry": {"max": 2}}
    )
    assert not deep_contains({"retry": {"max": 0}}, {"retry": {"max": 2}})


def test_matches_nodes_edges_and_negative_constraints() -> None:
    nodes, edges = graph()
    initial_ids = {"code"}
    expect = {
        "must_have_nodes": [
            {"type": "agent.perf", "new": True},
            {"id": "code", "configContains": {"prompt": "old"}},
        ],
        "must_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": {"type": "agent.perf", "new": True},
                "targetPort": "code",
            }
        ],
        "must_not_have_nodes": [{"id": "review"}],
        "must_not_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": "review",
                "targetPort": "code",
            }
        ],
    }
    assert match_expectation(nodes, edges, expect, initial_ids)


def test_new_node_must_be_distinguishable() -> None:
    nodes, edges = graph()
    assert not match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code", "new": True}]},
        {"code"},
    )


def test_negative_node_and_edge_constraints_fail() -> None:
    nodes, edges = graph()
    assert not match_expectation(
        nodes,
        edges,
        {"must_not_have_nodes": [{"type": "agent.perf"}]},
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {
            "must_not_have_edges": [
                {
                    "source": "code",
                    "sourcePort": "code",
                    "target": "perf",
                    "targetPort": "code",
                }
            ]
        },
        {"code"},
    )


def test_node_and_edge_count_constraints() -> None:
    nodes, edges = graph()
    assert match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code"}]},
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code", "count": 2}]},
        {"code"},
    )
    assert match_expectation(
        nodes,
        edges,
        {
            "must_have_edges": [
                {
                    "source": "code",
                    "sourcePort": "code",
                    "target": "perf",
                    "targetPort": "code",
                    "count": 1,
                }
            ]
        },
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {
            "must_have_edges": [
                {
                    "source": "code",
                    "sourcePort": "code",
                    "target": "perf",
                    "targetPort": "code",
                    "count": 2,
                }
            ]
        },
        {"code"},
    )


def test_invalid_matchers_raise_instead_of_silently_matching() -> None:
    nodes, edges = graph()
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{}]})
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{"id": ""}]})
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{"type": ""}]})
    with pytest.raises(ValueError):
        validate_expectation(
            {
                "must_have_edges": [
                    {
                        "source": "code",
                        "sourcePort": "",
                        "target": "perf",
                        "targetPort": "code",
                    }
                ]
            }
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes, edges, {"must_have_nodes": [{}]}, {"code"}
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "foo": 1}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "count": -1}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "count": 0}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {
                "must_not_have_edges": [
                    {
                        "source": "code",
                        "sourcePort": "code",
                        "target": "perf",
                        "targetPort": "code",
                        "max": -1,
                    }
                ]
            },
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_edges": [{"source": "code", "target": "perf"}]},
            {"code"},
        )


def test_illegal_cycle_case_is_isolated_to_v4() -> None:
    demo = build_demo_graph()
    nodes = [WFNode.model_validate(item) for item in demo["nodes"]]
    edges = [WFEdge.model_validate(item) for item in demo["edges"]]
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                DisconnectOp(edge_id="e2"),
                ConnectOp(
                    source="art",
                    source_port="asset_manifest",
                    target="art",
                    target_port="spec",
                ),
            ],
        )
    assert {error.code for error in exc.value.errors} == {"E_CYCLE"}


def test_cases_initial_graph_matches_demo_fixture() -> None:
    cases = [
        json.loads(line)
        for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    demo = build_demo_graph()
    for case in cases:
        assert case["initial_graph"] == demo, case["id"]


def test_cases_file_has_expected_distribution() -> None:
    cases = [
        json.loads(line)
        for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(cases) == 18
    assert sum(case["expect_kind"] == "fulfill" for case in cases) == 10
    assert sum(case["expect_kind"] == "reject" for case in cases) == 8
    assert sum(case["category"] == "illegal" for case in cases) == 5
    assert sum(case["category"] == "ambiguous" for case in cases) == 3
    assert len({case["id"] for case in cases}) == 18

from typing import Any

from app.models import WFEdge, WFNode

NODE_REF_KEYS = {"id", "type", "new", "configContains", "count"}
EDGE_REF_KEYS = {"source", "sourcePort", "target", "targetPort", "count", "max"}
EXPECT_KEYS = {
    "must_have_nodes",
    "must_not_have_nodes",
    "must_have_edges",
    "must_not_have_edges",
}


def _validate_positive_count(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _validate_nonnegative(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")


def _validate_node_ref(ref: str | dict) -> None:
    if isinstance(ref, str):
        if not ref:
            raise ValueError("node ref id must not be empty")
        return
    if not isinstance(ref, dict):
        raise ValueError("node ref must be a string id or object")
    unknown = set(ref) - NODE_REF_KEYS
    if unknown:
        raise ValueError(f"unknown node ref fields: {sorted(unknown)}")
    has_id = "id" in ref
    has_type = "type" in ref
    if not has_id and not has_type:
        raise ValueError("node ref requires id or type")
    if has_id and (not isinstance(ref["id"], str) or not ref["id"]):
        raise ValueError("node ref id must be a non-empty string")
    if has_type and (
        not isinstance(ref["type"], str) or not ref["type"]
    ):
        raise ValueError("node ref type must be a non-empty string")
    if "new" in ref and not isinstance(ref["new"], bool):
        raise ValueError("node ref new must be a boolean")
    if "configContains" in ref and not isinstance(
        ref["configContains"], dict
    ):
        raise ValueError("node ref configContains must be an object")
    if "count" in ref:
        _validate_positive_count(ref["count"], "node ref count")


def _validate_edge_ref(ref: dict) -> None:
    if not isinstance(ref, dict):
        raise ValueError("edge ref must be an object")
    unknown = set(ref) - EDGE_REF_KEYS
    if unknown:
        raise ValueError(f"unknown edge ref fields: {sorted(unknown)}")
    for key in ("source", "sourcePort", "target", "targetPort"):
        if key not in ref:
            raise ValueError(f"edge ref missing {key}")
    if (
        not isinstance(ref["sourcePort"], str)
        or not ref["sourcePort"]
        or not isinstance(ref["targetPort"], str)
        or not ref["targetPort"]
    ):
        raise ValueError("edge ports must be non-empty strings")
    _validate_node_ref(ref["source"])
    _validate_node_ref(ref["target"])
    if "count" in ref:
        _validate_positive_count(ref["count"], "edge ref count")
    if "max" in ref:
        _validate_nonnegative(ref["max"], "edge ref max")


def deep_contains(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(
            key in actual and deep_contains(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return actual == expected
    return actual == expected


def validate_expectation(expect: dict) -> None:
    if not isinstance(expect, dict):
        raise ValueError("expectation must be an object")
    unknown = set(expect) - EXPECT_KEYS
    if unknown:
        raise ValueError(f"unknown expectation fields: {sorted(unknown)}")
    for key in ("must_have_nodes", "must_not_have_nodes"):
        value = expect.get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list")
        for ref in value:
            _validate_node_ref(ref)
    for key in ("must_have_edges", "must_not_have_edges"):
        value = expect.get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list")
        for ref in value:
            _validate_edge_ref(ref)


def node_matches(
    node: WFNode,
    ref: str | dict,
    initial_node_ids: set[str],
) -> bool:
    _validate_node_ref(ref)
    if isinstance(ref, str):
        return node.id == ref
    if "id" in ref and node.id != ref["id"]:
        return False
    if "type" in ref and node.type != ref["type"]:
        return False
    if ref.get("new") is True and node.id in initial_node_ids:
        return False
    if "configContains" in ref and not deep_contains(
        node.config, ref["configContains"]
    ):
        return False
    return True


def _edge_matches(
    edge: WFEdge,
    ref: dict,
    by_id: dict[str, WFNode],
    initial_node_ids: set[str],
) -> bool:
    source = by_id.get(edge.source)
    target = by_id.get(edge.target)
    if source is None or target is None:
        return False
    return (
        node_matches(source, ref["source"], initial_node_ids)
        and node_matches(target, ref["target"], initial_node_ids)
        and edge.source_port == ref["sourcePort"]
        and edge.target_port == ref["targetPort"]
    )


def match_expectation(
    nodes: list[WFNode],
    edges: list[WFEdge],
    expect: dict,
    initial_node_ids: set[str],
) -> bool:
    validate_expectation(expect)
    by_id = {node.id: node for node in nodes}
    for matcher in expect.get("must_have_nodes", []):
        count = int(matcher.get("count", 1))
        if (
            sum(
                node_matches(node, matcher, initial_node_ids)
                for node in nodes
            )
            < count
        ):
            return False
    for ref in expect.get("must_not_have_nodes", []):
        if any(
            node_matches(node, ref, initial_node_ids) for node in nodes
        ):
            return False
    for matcher in expect.get("must_have_edges", []):
        count = int(matcher.get("count", 1))
        matches = sum(
            _edge_matches(edge, matcher, by_id, initial_node_ids)
            for edge in edges
        )
        if matches < count:
            return False
    for matcher in expect.get("must_not_have_edges", []):
        allowed = int(matcher.get("max", 0))
        matches = sum(
            _edge_matches(edge, matcher, by_id, initial_node_ids)
            for edge in edges
        )
        if matches > allowed:
            return False
    return True

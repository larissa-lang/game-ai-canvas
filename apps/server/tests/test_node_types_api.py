from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


def test_list_node_types() -> None:
    client = TestClient(create_app(make_test_engine()))
    response = client.get("/api/node-types")
    assert response.status_code == 200
    body = response.json()
    assert {item["type"] for item in body} == {
        "task.input",
        "agent.requirement",
        "agent.art",
        "agent.code",
        "agent.review",
        "agent.perf",
    }
    assert [item["type"] for item in body] == [
        "task.input",
        "agent.requirement",
        "agent.art",
        "agent.code",
        "agent.review",
        "agent.perf",
    ]


def test_node_types_use_camel_case_fields() -> None:
    client = TestClient(create_app(make_test_engine()))
    body = client.get("/api/node-types").json()

    for spec in body:
        assert "configSchema" in spec
        assert "defaultConfig" in spec
        assert "config_schema" not in spec
        assert "default_config" not in spec


def test_output_ports_have_no_required_field() -> None:
    client = TestClient(create_app(make_test_engine()))
    body = client.get("/api/node-types").json()

    for spec in body:
        for port in spec["outputs"]:
            assert set(port) == {"name", "type"}


def test_node_types_expose_expected_port_contract() -> None:
    client = TestClient(create_app(make_test_engine()))
    body = {item["type"]: item for item in client.get("/api/node-types").json()}

    assert body["agent.requirement"]["outputs"] == [
        {"name": "spec", "type": "json"}
    ]
    assert body["agent.art"]["outputs"] == [
        {"name": "image", "type": "image"},
        {"name": "asset_manifest", "type": "json"},
    ]
    assert body["agent.code"]["inputs"] == [
        {"name": "spec", "type": "json", "required": True},
        {"name": "asset_manifest", "type": "json", "required": True},
    ]
    assert body["agent.review"]["inputs"] == [
        {"name": "spec", "type": "json", "required": True},
        {"name": "image", "type": "image", "required": False},
        {"name": "code", "type": "code", "required": True},
    ]

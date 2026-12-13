import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.factory import create_app


def create_workflow(client):
    response = client.post(
        "/api/workflows",
        json={
            "name": "制作游戏角色",
            "nodes": [
                {
                    "id": "req",
                    "type": "agent.requirement",
                    "position": {"x": 0, "y": 0},
                    "config": {"prompt": "分析需求"},
                },
                {
                    "id": "art",
                    "type": "agent.art",
                    "position": {"x": 200, "y": 0},
                    "config": {},
                },
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": "req",
                    "sourcePort": "spec",
                    "target": "art",
                    "targetPort": "spec",
                }
            ],
        },
    )
    assert response.status_code == 201
    return response.json()


def test_create_list_get(client):
    created = create_workflow(client)
    assert created["version"] == 1
    assert created["name"] == "制作游戏角色"
    assert created["edges"][0]["sourcePort"] == "spec"
    assert "createdAt" in created
    assert "updatedAt" in created
    assert "created_at" not in created
    assert "updated_at" not in created

    listed = client.get("/api/workflows").json()
    assert [item["id"] for item in listed] == [created["id"]]

    fetched = client.get(f"/api/workflows/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["nodes"][0]["config"]["prompt"] == "分析需求"


def test_update_increments_version(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={
            "name": "改名",
            "version": created["version"],
            "nodes": created["nodes"],
            "edges": created["edges"],
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["version"] == 2
    assert updated["name"] == "改名"


def test_stale_version_conflicts(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={"name": "x", "version": 999, "nodes": [], "edges": []},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "E_VERSION_CONFLICT"


@pytest.mark.parametrize("missing", ["name", "version", "nodes", "edges"])
def test_update_requires_all_fields(client, missing):
    created = create_workflow(client)
    body = {
        "name": "改名",
        "version": created["version"],
        "nodes": created["nodes"],
        "edges": created["edges"],
    }
    body.pop(missing)
    response = client.put(f"/api/workflows/{created['id']}", json=body)
    assert response.status_code == 422


def test_version_cannot_be_omitted(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={"name": "改名", "nodes": created["nodes"], "edges": created["edges"]},
    )
    assert response.status_code == 422


def test_only_one_concurrent_update_wins(client):
    created = create_workflow(client)
    body = {
        "name": "第一次更新",
        "version": created["version"],
        "nodes": created["nodes"],
        "edges": created["edges"],
    }
    first = client.put(f"/api/workflows/{created['id']}", json=body)
    assert first.status_code == 200

    second = client.put(
        f"/api/workflows/{created['id']}",
        json={**body, "name": "第二次更新"},
    )
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "E_VERSION_CONFLICT"


def test_invalid_graph_is_rejected_and_not_persisted(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={
            "name": "bad",
            "version": created["version"],
            "nodes": [
                {
                    "id": "a",
                    "type": "agent.art",
                    "position": {"x": 0, "y": 0},
                    "config": {},
                },
                {
                    "id": "b",
                    "type": "agent.code",
                    "position": {"x": 1, "y": 1},
                    "config": {},
                },
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": "a",
                    "sourcePort": "image",
                    "target": "b",
                    "targetPort": "spec",
                }
            ],
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "E_INVALID_GRAPH"

    unchanged = client.get(f"/api/workflows/{created['id']}").json()
    assert unchanged["version"] == 1
    assert unchanged["name"] == "制作游戏角色"


def test_delete(client):
    created = create_workflow(client)
    assert client.delete(f"/api/workflows/{created['id']}").status_code == 204
    assert client.get(f"/api/workflows/{created['id']}").status_code == 404


def test_get_missing_returns_404(client):
    response = client.get("/api/workflows/missing")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_NOT_FOUND"


def test_update_missing_returns_404(client):
    response = client.put(
        "/api/workflows/missing",
        json={"name": "x", "version": 1, "nodes": [], "edges": []},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_NOT_FOUND"


def test_delete_missing_returns_404(client):
    response = client.delete("/api/workflows/missing")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_NOT_FOUND"


def test_workflow_persists_in_file_database(tmp_path):
    db_path = tmp_path / "app.db"
    url = f"sqlite:///{db_path}"

    engine = create_engine(url, connect_args={"check_same_thread": False})
    client = TestClient(create_app(engine))
    created = create_workflow(client)
    engine.dispose()

    new_engine = create_engine(url, connect_args={"check_same_thread": False})
    new_client = TestClient(create_app(new_engine))
    response = new_client.get(f"/api/workflows/{created['id']}")
    assert response.status_code == 200
    assert response.json()["name"] == created["name"]
    new_engine.dispose()

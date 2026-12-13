import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.llm.mock import MockLLMClient
from tests.helpers import demo_graph, make_test_engine, wait_for_run


@pytest.fixture()
def client() -> TestClient:
    return TestClient(
        create_app(
            make_test_engine(),
            llm_client=MockLLMClient(),
            llm_mode="mock",
        )
    )


@pytest.fixture()
def completed_run_id(client: TestClient) -> str:
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 201
    run_id = response.json()["id"]
    wait_for_run(client, run_id)
    return run_id

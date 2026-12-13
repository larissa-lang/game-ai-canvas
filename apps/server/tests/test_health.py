from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


def test_health() -> None:
    client = TestClient(create_app(make_test_engine()))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

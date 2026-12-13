import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(make_test_engine()))

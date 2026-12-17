from backend.main import app
from fastapi.testclient import TestClient


def test_data_engine_requires_login():
    with TestClient(app) as client:
        response = client.post("/data-engine/accounts/synthetic/sync")
        assert response.status_code == 401

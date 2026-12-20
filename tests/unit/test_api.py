import os

os.environ.setdefault("LEADFLOW_API_TOKEN", "test-token")

from fastapi.testclient import TestClient

from app.api_app import app


client = TestClient(app)


def test_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200


def test_protected_api_requires_token():
    response = client.get("/api/dashboard")
    assert response.status_code == 401


def test_login_and_authenticated_dashboard():
    login = client.post("/api/login", json={"token": "test-token"})
    assert login.status_code == 200
    response = client.get(
        "/api/dashboard",
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 200


def test_deterministic_extract_validates_input():
    response = client.post(
        "/api/extract",
        headers={"Authorization": "Bearer test-token"},
        json={"message": "My name is Ahmed. I need a CRM.", "use_llm": False},
    )
    assert response.status_code == 200
    assert response.json()["extraction_mode"] == "deterministic"

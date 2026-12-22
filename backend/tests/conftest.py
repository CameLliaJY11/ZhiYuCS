"""Shared test fixtures.

Every test uses an isolated temporary data directory (fresh auth.db and fresh
per-tenant business databases) and forces the offline rule path, so the suite
is deterministic and never touches the demo database.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

ADMIN_EMAIL = "admin@zhiyu.demo"
ADMIN_PASSWORD = "Admin@123456"
OPERATOR_EMAIL = "ops@zhiyu.demo"
OPERATOR_PASSWORD = "Ops@123456"


def login_headers(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "jwt_secret", "zhiyu-test-secret-key-at-least-32-bytes-long")
    monkeypatch.setattr(settings, "jwt_expire_minutes", 60)
    monkeypatch.setattr(settings, "llm_enabled", False)
    monkeypatch.setattr(settings, "qa_use_llm", False)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_headers(client):
    return login_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture()
def operator_headers(client):
    return login_headers(client, OPERATOR_EMAIL, OPERATOR_PASSWORD)

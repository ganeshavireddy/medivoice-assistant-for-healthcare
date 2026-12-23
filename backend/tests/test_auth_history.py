"""
Tests for Login Portal, Default Admin Seed, and Per-User Voice History Persistence.
"""

import os
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_default_admin_login_and_role(client):
    res = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@medivoice.ai", "password": "Admin@123"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "admin"


def test_per_user_voice_history_persistence(client):
    uid = str(uuid.uuid4())[:8]
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"mem_{uid}@example.com",
            "username": f"mem_{uid}",
            "full_name": "Memory User",
            "password": "Password123!",
            "role": "patient",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    c1 = client.post(
        "/api/v1/voice/chat",
        headers=headers,
        json={"message": "I am 39 and allergic to penicillin.", "language": "en"},
    )
    assert c1.status_code == 200

    hist = client.get("/api/v1/voice/history", headers=headers)
    assert hist.status_code == 200
    data = hist.json()
    assert len(data["turns"]) >= 1
    assert "penicillin" in data["turns"][0]["user"].lower()
    assert "penicillin" in data["patient_state"]["allergies"]

"""
Tests for MediVoice AI n8n Workflow Integration (inbound webhook, outbound events, and secret auth).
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


def test_n8n_status_and_test_ping(client, monkeypatch):
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)
    res = client.get("/api/v1/integrations/n8n/status")
    assert res.status_code == 200
    data = res.json()
    assert data["inbound_webhook_path"] == "/api/v1/integrations/n8n/webhook"
    assert "chat" in data["supported_actions"]

    ping = client.post("/api/v1/integrations/n8n/test", json={"message": "ping"})
    assert ping.status_code == 200
    assert ping.json()["status"] == "skipped_unconfigured"


def test_n8n_inbound_webhook_chat_and_secret(client, monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "top-secret-n8n")

    bad = client.post(
        "/api/v1/integrations/n8n/webhook",
        json={"action": "chat", "message": "What is normal body temperature?"},
        headers={"X-MediVoice-Secret": "wrong"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/integrations/n8n/webhook",
        json={
            "action": "chat",
            "message": "What is the normal temperature of human body?",
            "session_id": f"n8n-{uuid.uuid4().hex[:8]}",
        },
        headers={"X-MediVoice-Secret": "top-secret-n8n"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["status"] == "ok"
    assert "98.6" in body["response_text"]

    appts = client.post(
        "/api/v1/integrations/n8n/webhook",
        json={"action": "list_appointments"},
        headers={"X-MediVoice-Secret": "top-secret-n8n"},
    )
    assert appts.status_code == 200
    assert "appointments" in appts.json()


def test_n8n_emergency_event_recorded(client, monkeypatch):
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)
    chat = client.post(
        "/api/v1/voice/chat",
        json={
            "message": "My chest feels heavy and tight, and I'm sweating heavily with pain going into my jaw.",
            "language": "en",
            "session_id": f"n8n-emg-{uuid.uuid4().hex[:8]}",
        },
    )
    assert chat.status_code == 200
    assert chat.json().get("is_emergency") is True

    status_res = client.get("/api/v1/integrations/n8n/status")
    assert status_res.status_code == 200
    events = [e.get("event") for e in status_res.json().get("recent_events", [])]
    assert "emergency_detected" in events

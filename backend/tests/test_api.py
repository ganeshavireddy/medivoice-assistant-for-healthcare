"""
API Integration Tests for MediVoice AI
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app
from database import Base, engine


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    """Ensure database schema is created before tests run."""
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "MediVoice AI"
    assert data["status"] == "operational"


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_auth_and_doctor_flow(client):
    # Register a new user
    import uuid
    uid = str(uuid.uuid4())[:8]
    reg_data = {
        "email": f"patient_{uid}@example.com",
        "username": f"patient_{uid}",
        "full_name": "Test Patient",
        "password": "Password123!",
        "role": "patient",
    }
    reg_res = client.post("/api/v1/auth/register", json=reg_data)
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    assert "access_token" in user_data
    token = user_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Get doctors list
    doc_res = client.get("/api/v1/doctors/")
    assert doc_res.status_code == 200
    doctors = doc_res.json()
    assert isinstance(doctors, list)

    # Get departments
    dep_res = client.get("/api/v1/doctors/departments/")
    assert dep_res.status_code == 200
    assert isinstance(dep_res.json(), list)

    # MCP doctors
    mcp_res = client.get("/api/mcp/doctors")
    assert mcp_res.status_code == 200

    # Voice chat
    voice_res = client.post("/api/v1/voice/chat", json={"message": "I have a mild headache", "language": "en"})
    assert voice_res.status_code == 200
    vdata = voice_res.json()
    assert "response_text" in vdata

    # RAG sources
    rag_res = client.get("/api/v1/rag/sources")
    assert rag_res.status_code == 200

    # Test Voice TTS speak endpoint
    speak_res = client.post("/api/v1/voice/speak", json={"text": "Hello patient, how are you feeling today?", "language": "en"})
    assert speak_res.status_code == 200
    speak_data = speak_res.json()
    assert "audio_url" in speak_data
    assert speak_data["audio_url"] is not None
    assert "bytes_length" in speak_data

    # Test Audio file retrieval
    audio_file_res = client.get(speak_data["audio_url"])
    assert audio_file_res.status_code == 200


def test_appointment_jwt_auth_and_double_booking_prevention(client):
    import uuid
    uid = str(uuid.uuid4())[:8]

    # Unauthenticated request must be rejected
    unauth_res = client.get("/api/v1/appointments/")
    assert unauth_res.status_code == 401

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"appt_{uid}@example.com",
            "username": f"appt_{uid}",
            "full_name": "Appt Tester",
            "password": "Password123!",
            "role": "patient",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    slot_time = f"2026-12-20T10:{int(uid[:2], 16) % 50:02d}:00"
    first_book = client.post(
        "/api/v1/appointments/",
        headers=headers,
        json={"doctor_id": 1, "appointment_time": slot_time, "reason": "Chest checkup"},
    )
    assert first_book.status_code == 201
    appt_id = first_book.json()["id"]

    # Double-booking same doctor + slot must fail with 400
    dup_book = client.post(
        "/api/v1/appointments/",
        headers=headers,
        json={"doctor_id": 1, "appointment_time": slot_time, "reason": "Duplicate"},
    )
    assert dup_book.status_code == 400

    # Cleanup
    del_res = client.delete(f"/api/v1/appointments/{appt_id}", headers=headers)
    assert del_res.status_code == 204


def test_emergency_triage_and_voice_transcribe(client):
    import os

    # Deterministic emergency red-flag triage
    emerg = client.post(
        "/api/v1/voice/chat",
        json={"message": "I have severe chest pain and shortness of breath", "language": "en"},
    )
    assert emerg.status_code == 200
    edata = emerg.json()
    assert edata.get("is_emergency") is True
    assert "EMERGENCY" in edata.get("response_text", "").upper()

    # Audio transcription with sample WAV
    wav_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tmp_test48.wav")
    if os.path.exists(wav_path):
        with open(wav_path, "rb") as f:
            tr = client.post(
                "/api/v1/voice/transcribe",
                files={"file": ("tmp_test48.wav", f, "audio/wav")},
                data={"language": "en"},
            )
        assert tr.status_code == 200
        assert "transcription" in tr.json()


def test_admin_rbac_and_deterministic_rag(client):
    import uuid
    from rag.retriever import FastClinicalEmbeddingFunction

    # Deterministic embeddings check
    emb = FastClinicalEmbeddingFunction()
    assert emb(["fever headache"]) == emb(["fever headache"])

    # Patient token must get 403 on /admin/metrics
    uid = str(uuid.uuid4())[:8]
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"nonadmin_{uid}@example.com",
            "username": f"nonadmin_{uid}",
            "full_name": "Regular Patient",
            "password": "Password123!",
            "role": "patient",
        },
    )
    p_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get("/api/v1/admin/metrics", headers=p_headers).status_code == 403

    # Admin token via passkey must get 200
    tok_res = client.post("/api/v1/admin/token", json={"passkey": "admin123"})
    assert tok_res.status_code == 200
    a_headers = {"Authorization": f"Bearer {tok_res.json()['access_token']}"}
    metrics_res = client.get("/api/v1/admin/metrics", headers=a_headers)
    assert metrics_res.status_code == 200
    mdata = metrics_res.json()
    assert "appointments_ledger" in mdata and "trend_timeline" in mdata


def test_response_quality_5_part_structure_and_vague_penalty(client):
    import asyncio
    from evaluation.llm_evaluator import LLMEvaluator

    # Non-hardcoded symptom query must still produce full 5-part clinical structure
    res = client.post(
        "/api/v1/voice/chat",
        json={"message": "I have dizziness and headache since yesterday", "language": "en"},
    )
    assert res.status_code == 200
    text = res.json()["response_text"]
    for sec in ["### 1.", "### 2.", "### 3.", "### 4.", "### 5."]:
        assert sec in text, f"Missing {sec} in response: {text}"
    assert "How can I assist you further?" not in text

    # Evaluator must score grounded 5-part response higher than vague filler
    ev = LLMEvaluator()
    good_score = asyncio.run(ev.evaluate_response("I have dizziness and headache", text))
    vague_score = asyncio.run(ev.evaluate_response("I have dizziness and headache", "How can I assist you further?"))
    assert good_score["answer_relevance"] > vague_score["answer_relevance"]
    assert good_score["completeness"] > vague_score["completeness"]


def test_medication_side_effects_retrieval_and_response(client):
    res = client.post(
        "/api/v1/voice/chat",
        json={"message": "What are common side effects of Metformin and Amlodipine?", "language": "en"},
    )
    assert res.status_code == 200
    data = res.json()
    text = data["response_text"].lower()
    assert "metformin" in text and "lactic acidosis" in text
    assert "amlodipine" in text and "ankle" in text
    assert "do not stop or change prescribed medication" in text
    # Citations must only reference medication docs, never unrelated thyroid/diabetes docs
    sources = [c.get("source", "") for c in data.get("citations", [])]
    assert any("metformin" in s for s in sources)
    assert any("amlodipine" in s for s in sources)
    assert not any("thyroid" in s for s in sources)


def test_multi_condition_lifestyle_blood_pressure_and_fatty_liver(client):
    res = client.post(
        "/api/v1/voice/chat",
        json={"message": "What lifestyle modifications help lower high blood pressure and fatty liver?", "language": "en"},
    )
    assert res.status_code == 200
    data = res.json()
    text = data["response_text"].lower()
    assert "high blood pressure" in text and "fatty liver" in text
    assert "dash" in text or "mediterranean" in text
    assert "150 minutes" in text
    assert "5–10%" in text or "5-10%" in text
    assert "alcohol" in text
    sources = [c.get("source", "") for c in data.get("citations", [])]
    assert "fatty_liver_masld_lifestyle" in sources
    assert not any("dengue" in s or "cbc" in s for s in sources)


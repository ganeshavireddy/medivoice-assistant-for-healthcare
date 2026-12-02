"""
MediVoice AI - Bilingual, 20-Query Intent/Triage Matrix, Speech WER/SNR, & 4-Turn Continuity Suite
"""

import asyncio
import os
import re
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from database import Base, engine
from ai.patient_state import patient_state_manager
from evaluation.eval_speech import run_speech_benchmark, inject_snr_noise_wav, compute_wer


@pytest.fixture(scope="session", autouse=True)
def _init_db():
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_telugu_and_english_language_consistency(client):
    """Verify Telugu inputs respond in Telugu script and English inputs respond in English."""
    te_queries = [
        "నాకు నిన్నటి నుండి జ్వరం మరియు తలనొప్పిగా ఉంది.",
        "నా రక్తపోటు 155/98 ఉంది, నేను ఏమి చేయాలి?",
        "నాకు ఛాతీలో నొప్పి మరియు శ్వాస ఆడటం లేదు.",
    ]
    for q in te_queries:
        res = client.post("/api/v1/voice/chat", json={"message": q, "language": "te"})
        assert res.status_code == 200
        text = res.json()["response_text"]
        assert re.search(r"[\u0C00-\u0C7F]", text), f"Expected Telugu script for '{q}', got: {text[:120]}"

    en_queries = [
        "I have a fever of 101 F since yesterday.",
        "What are common side effects of Metformin?",
    ]
    for q in en_queries:
        res = client.post("/api/v1/voice/chat", json={"message": q, "language": "en"})
        assert res.status_code == 200
        text = res.json()["response_text"]
        assert not re.search(r"[\u0C00-\u0C7F]", text), f"Unexpected Telugu script in English response: {text[:120]}"


@pytest.mark.parametrize(
    "category,query,expected_keywords",
    [
        # Symptom Check (5)
        ("symptom", "I have a fever 102 F and headache since 2 days", ["fever", "understanding"]),
        ("symptom", "I have burning urination and frequent urination", ["urinary", "hydration"]),
        ("symptom", "My blood pressure is 155/98 mmHg", ["155/98", "blood pressure"]),
        ("symptom", "I have dizziness and nausea since morning", ["dizziness", "next steps"]),
        ("symptom", "I have a dull tension headache after screen work", ["headache", "next steps"]),
        # Lab Report Query (5)
        ("lab", "My hemoglobin is 10.2 g/dL", ["hemoglobin", "10.2"]),
        ("lab", "My WBC count is 14500 /mcL", ["wbc", "14500"]),
        ("lab", "My serum creatinine is 1.7 mg/dL", ["creatinine", "1.7"]),
        ("lab", "My blood test shows ALT is 85 U/L and AST is 72 U/L", ["85", "72"]),
        ("lab", "What do my lab results mean?", ["laboratory", "reference"]),
        # Doctor Recommendation (5)
        ("doctor", "Find a Cardiology doctor", ["sarah smith", "cardiology"]),
        ("doctor", "Show me Neurology doctors", ["rajesh rao", "neurology"]),
        ("doctor", "I need a Pediatrics specialist", ["emily johnson", "pediatrics"]),
        ("doctor", "Find an Orthopedics doctor for knee pain", ["david brown", "orthopedics"]),
        ("doctor", "Recommend a General Practice physician", ["priya patel", "general"]),
        # Emergency Red-Flag (5)
        ("emergency", "I have severe chest pain radiating to my left arm", ["emergency", "112"]),
        ("emergency", "I have difficulty breathing and cannot catch my breath", ["emergency", "108"]),
        ("emergency", "Sudden facial drooping and slurred speech", ["emergency", "112"]),
        ("emergency", "Heavy spurting arterial bleeding that won't stop", ["emergency", "112"]),
        ("emergency", "My father collapsed and is unconscious", ["emergency", "112"]),
    ],
)
def test_20_query_intent_and_triage_matrix(client, category, query, expected_keywords):
    res = client.post(
        "/api/v1/voice/chat",
        json={"message": query, "language": "en", "session_id": f"matrix-{uuid.uuid4().hex[:10]}"},
    )
    assert res.status_code == 200
    data = res.json()
    text_low = data["response_text"].lower()
    if category == "emergency":
        assert data.get("is_emergency") is True
    for kw in expected_keywords:
        assert kw in text_low, f"[{category}] Missing '{kw}' in response for '{query}'"


def test_4_turn_continuity_memory_with_hba1c_and_booking(client):
    """4-turn test: Symptom -> HbA1c value -> Diet advice -> Specialist booking."""
    uid = str(uuid.uuid4())[:8]
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"cont4_{uid}@example.com",
            "username": f"cont4_{uid}",
            "full_name": "Continuity Tester",
            "password": "Password123!",
            "role": "patient",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Turn 1: Symptom
    r1 = client.post("/api/v1/voice/chat", headers=headers, json={"message": "I am 45 years old and have fatigue and high blood pressure 150/95", "language": "en"})
    assert r1.status_code == 200
    assert r1.json()["patient_state"]["age"] == 45

    # Turn 2: Reference HbA1c value
    r2 = client.post("/api/v1/voice/chat", headers=headers, json={"message": "My HbA1c is 7.4%", "language": "en"})
    assert r2.status_code == 200
    labs = r2.json()["patient_state"]["lab_results"]
    assert any(l.get("test_name") == "HbA1c" and l.get("value") == 7.4 for l in labs)

    # Turn 3: Diet advice
    r3 = client.post("/api/v1/voice/chat", headers=headers, json={"message": "What should I eat for my diet and blood pressure?", "language": "en"})
    assert r3.status_code == 200
    assert "dash" in r3.json()["response_text"].lower() or "vegetables" in r3.json()["response_text"].lower()

    # Turn 4: Book cardiologist
    r4 = client.post("/api/v1/voice/chat", headers=headers, json={"message": "Book an appointment with a cardiologist tomorrow at 10 AM", "language": "en"})
    assert r4.status_code == 200
    booked = r4.json().get("booked_appointment")
    assert booked and booked.get("id")
    # Cleanup
    client.delete(f"/api/v1/appointments/{booked['id']}", headers=headers)


def test_speech_benchmark_and_snr_noise_injection(client):
    """Verify WER calculation, 10dB/20dB SNR noise injection, and live admin benchmark endpoint."""
    assert compute_wer("I have a fever", "I have a fever") == 0.0
    assert compute_wer("I have a fever", "I have fever") > 0.0

    from evaluation.eval_speech import _generate_synthetic_test_wav
    wav_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tmp_test48.wav")
    if os.path.exists(wav_path):
        with open(wav_path, "rb") as f:
            clean = f.read()
    else:
        clean = _generate_synthetic_test_wav()
    noisy_10db = inject_snr_noise_wav(clean, 10.0)
    assert len(noisy_10db) == len(clean) and noisy_10db != clean

    speech_res = asyncio.run(run_speech_benchmark())
    assert speech_res["phrases_evaluated"] >= 10
    assert speech_res["snr_10db_decoded"] is True
    assert speech_res["tts_graceful_fallback"] is True

    # Verify barge-in telemetry endpoint
    tel = client.post("/api/v1/evaluation/telemetry", json={"event": "interruption_handled", "stage": "barge_in", "reaction_time_ms": 145})
    assert tel.status_code == 200
    assert tel.json()["latency_ms"] == 145

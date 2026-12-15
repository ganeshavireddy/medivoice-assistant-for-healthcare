"""
MediVoice AI - External Workflow Integrations API (n8n)

Provides:
- GET  /api/v1/integrations/n8n/status  -> Check n8n webhook status & recent dispatches
- POST /api/v1/integrations/n8n/test    -> Dispatch a test ping event to n8n
- POST /api/v1/integrations/n8n/webhook -> Inbound n8n trigger for chat, benchmarks, or appointments
"""

import hashlib
import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel

from config import API_V1_PREFIX
from database import Appointment, SessionLocal
from integrations.n8n_client import emit_n8n_event, get_n8n_config, get_recent_n8n_events

router = APIRouter(prefix=f"{API_V1_PREFIX}/integrations", tags=["Integrations"])


class N8NInboundRequest(BaseModel):
    action: str = "chat"  # "chat" | "run_benchmark" | "list_appointments"
    message: Optional[str] = None
    language: str = "en"
    session_id: Optional[str] = None
    user_id: Optional[int] = None


class N8NTestRequest(BaseModel):
    webhook_url: Optional[str] = None
    message: str = "MediVoice AI n8n integration test ping"


def _verify_n8n_secret(x_medivoice_secret: Optional[str]) -> None:
    expected = os.getenv("N8N_WEBHOOK_SECRET", "").strip()
    if expected and x_medivoice_secret != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-MediVoice-Secret header for n8n webhook",
        )


@router.get("/n8n/status")
async def n8n_integration_status():
    """Return n8n webhook configuration status and recent outbound event dispatches."""
    cfg = get_n8n_config()
    return {
        **cfg,
        "inbound_webhook_path": f"{API_V1_PREFIX}/integrations/n8n/webhook",
        "supported_actions": ["chat", "run_benchmark", "list_appointments"],
        "recent_events": get_recent_n8n_events()[:15],
    }


@router.post("/n8n/test")
async def n8n_send_test_event(body: N8NTestRequest):
    """Send a test event to the configured (or provided) n8n webhook URL."""
    result = await emit_n8n_event(
        "medivoice_ping",
        {"message": body.message},
        webhook_url=body.webhook_url,
    )
    return result


@router.post("/n8n/webhook")
async def n8n_inbound_webhook(
    payload: N8NInboundRequest,
    x_medivoice_secret: Optional[str] = Header(default=None),
):
    """Inbound endpoint called by n8n workflows to invoke MediVoice AI actions."""
    _verify_n8n_secret(x_medivoice_secret)
    action = (payload.action or "chat").strip().lower()

    if action == "chat":
        if not payload.message or not payload.message.strip():
            raise HTTPException(status_code=400, detail="Field 'message' is required for action='chat'")
        from ai.medical_agent import medical_agent

        uid = payload.user_id or 1
        if payload.session_id:
            uid = 100000 + (int(hashlib.md5(payload.session_id.encode("utf-8")).hexdigest()[:8], 16) % 900000)

        res = await medical_agent.process_user_input(
            user_id=uid,
            user_input=payload.message.strip(),
            language=payload.language or "en",
        )
        return {
            "status": "ok",
            "action": "chat",
            "response_text": res.get("response_text", ""),
            "is_emergency": bool(res.get("is_emergency")),
            "booked_appointment": res.get("booked_appointment"),
            "citations": res.get("citations", []),
            "language": res.get("language", payload.language),
        }

    if action == "run_benchmark":
        from api.admin import run_live_admin_benchmark

        bench = await run_live_admin_benchmark()
        return {"status": "ok", "action": "run_benchmark", "benchmark": bench}

    if action == "list_appointments":
        with SessionLocal() as db:
            q = db.query(Appointment)
            if payload.user_id:
                q = q.filter(Appointment.patient_id == payload.user_id)
            rows = q.order_by(Appointment.id.desc()).limit(20).all()
            return {
                "status": "ok",
                "action": "list_appointments",
                "appointments": [
                    {
                        "id": a.id,
                        "patient_id": a.patient_id,
                        "doctor_id": a.doctor_id,
                        "appointment_time": a.appointment_time,
                        "status": a.status,
                        "reason": a.reason,
                    }
                    for a in rows
                ],
            }

    raise HTTPException(status_code=400, detail=f"Unsupported n8n action: {payload.action}")

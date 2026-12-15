"""
MediVoice AI - n8n Webhook Integration Client

Sends non-blocking outbound workflow events to an n8n Webhook URL
(e.g. appointment_booked, appointment_rescheduled, appointment_cancelled,
emergency_detected, evaluation_completed) and keeps an in-memory log of
recent dispatches for observability.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

_RECENT_EVENTS: List[Dict[str, Any]] = []
_MAX_RECENT_EVENTS = 50


def get_n8n_config() -> Dict[str, Any]:
    """Return current n8n webhook configuration (reads env dynamically)."""
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    secret = os.getenv("N8N_WEBHOOK_SECRET", "").strip()
    return {
        "enabled": bool(url),
        "webhook_url": url,
        "has_secret": bool(secret),
    }


def get_recent_n8n_events() -> List[Dict[str, Any]]:
    """Return recent outbound n8n event dispatch records."""
    return list(_RECENT_EVENTS)


def _record_event(entry: Dict[str, Any]) -> None:
    _RECENT_EVENTS.insert(0, entry)
    if len(_RECENT_EVENTS) > _MAX_RECENT_EVENTS:
        del _RECENT_EVENTS[_MAX_RECENT_EVENTS:]


async def emit_n8n_event(
    event_type: str,
    payload: Dict[str, Any],
    webhook_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Send an event payload to the configured n8n webhook URL asynchronously."""
    target_url = (webhook_url or os.getenv("N8N_WEBHOOK_URL", "")).strip()
    secret = os.getenv("N8N_WEBHOOK_SECRET", "").strip()
    envelope = {
        "event": event_type,
        "source": "medivoice-ai",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": payload,
    }

    if not target_url:
        record = {
            "event": event_type,
            "status": "skipped_unconfigured",
            "timestamp": envelope["timestamp"],
            "data": payload,
        }
        _record_event(record)
        return record

    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-MediVoice-Secret"] = secret

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            res = await client.post(target_url, json=envelope, headers=headers)
        record = {
            "event": event_type,
            "status": "delivered" if 200 <= res.status_code < 300 else "http_error",
            "status_code": res.status_code,
            "timestamp": envelope["timestamp"],
            "data": payload,
        }
        _record_event(record)
        return record
    except Exception as exc:
        logger.debug(f"n8n webhook dispatch failed ({event_type}): {exc}")
        record = {
            "event": event_type,
            "status": "failed",
            "error": str(exc),
            "timestamp": envelope["timestamp"],
            "data": payload,
        }
        _record_event(record)
        return record


def emit_n8n_event_background(event_type: str, payload: Dict[str, Any]) -> None:
    """Fire-and-forget n8n event emission safe from both async and sync contexts."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(emit_n8n_event(event_type, payload))
    except RuntimeError:
        # Sync context without a running loop: record locally if unconfigured, skip blocking network call
        if not os.getenv("N8N_WEBHOOK_URL", "").strip():
            _record_event({
                "event": event_type,
                "status": "skipped_unconfigured",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": payload,
            })

"""Alerts router — test & trigger email/WhatsApp alerts for a field.

POST /api/fields/{field_id}/alerts/test
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..services.alerts import send_email_alert, send_whatsapp_alert
from .health import _owned_field

router = APIRouter(prefix="/api/fields", tags=["alerts"])


class AlertTestIn(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    message: Optional[str] = None


@router.post("/{field_id}/alerts/test")
def test_field_alerts(
    field_id: int,
    body: Optional[AlertTestIn] = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Send a test alert via configured Email / WhatsApp channels."""
    field = _owned_field(field_id, user, db)
    payload = body or AlertTestIn()
    msg = payload.message or f"Test alert from Krishi for field '{field.name}' (#{field.id})."
    subject = f"[Krishi] Test Alert — {field.name}"

    email_res = send_email_alert(payload.email or "", subject, msg)
    wa_res = send_whatsapp_alert(payload.phone or "", msg)
    return {
        "ok": True,
        "field_id": field.id,
        "results": {"email": email_res, "whatsapp": wa_res},
    }

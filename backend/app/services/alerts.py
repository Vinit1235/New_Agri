"""Automated Email and WhatsApp alerts for high-stress field conditions."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Dict, Any

import httpx

from ..config import get_settings

logger = logging.getLogger("soiledge.alerts")


def send_email_alert(to: str, subject: str, body: str) -> Dict[str, Any]:
    """Send an email alert via SMTP. Returns status dict without raising."""
    settings = get_settings()
    recipient = to or settings.alert_email
    if not recipient or not settings.smtp_user or not settings.smtp_pass:
        logger.info("Email alert skipped (SMTP credentials or recipient not configured).")
        return {"ok": False, "channel": "email", "reason": "SMTP not configured"}

    msg = EmailMessage()
    msg["From"] = settings.smtp_user
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_pass)
            server.send_message(msg)
        logger.info("Email alert sent to %s", recipient)
        return {"ok": True, "channel": "email", "to": recipient}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Email alert failed: %s", exc)
        return {"ok": False, "channel": "email", "reason": str(exc)}


def send_whatsapp_alert(phone: str, message: str) -> Dict[str, Any]:
    """Send a WhatsApp alert via CallMeBot API. Returns status dict without raising."""
    settings = get_settings()
    target_phone = phone or settings.alert_phone
    if not target_phone or not settings.callmebot_apikey:
        logger.info("WhatsApp alert skipped (phone or CallMeBot API key not configured).")
        return {"ok": False, "channel": "whatsapp", "reason": "CallMeBot not configured"}

    try:
        resp = httpx.get(
            "https://api.callmebot.com/whatsapp.php",
            params={
                "phone": target_phone,
                "text": message,
                "apikey": settings.callmebot_apikey,
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        logger.info("WhatsApp alert sent to %s", target_phone)
        return {"ok": True, "channel": "whatsapp", "to": target_phone}
    except Exception as exc:  # noqa: BLE001
        logger.warning("WhatsApp alert failed: %s", exc)
        return {"ok": False, "channel": "whatsapp", "reason": str(exc)}


def send_high_stress_alerts(field_name: str, field_id: int, reason: str) -> Dict[str, Any]:
    """Dispatch email + WhatsApp alerts when a field hits high_stress."""
    subject = f"[Krishi Alert] High Stress Detected — {field_name} (Field #{field_id})"
    body = (
        f"High stress detected on {field_name} (Field #{field_id}).\n\n"
        f"Details: {reason}\n\n"
        "Please check your Krishi dashboard for irrigation and crop health actions."
    )
    email_res = send_email_alert("", subject, body)
    wa_res = send_whatsapp_alert("", body)
    return {"email": email_res, "whatsapp": wa_res}

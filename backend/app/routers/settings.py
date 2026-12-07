"""Settings router for managing the 3-key Gemini 429 failover queue safely server-side."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import get_settings
from ..services import gemini_pool

router = APIRouter(prefix="/api/settings", tags=["settings"])

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class GeminiQueueUpdateIn(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_api_key_1: Optional[str] = None
    gemini_api_key_2: Optional[str] = None


def _mask_key(val: str) -> str:
    v = (val or "").strip()
    if len(v) <= 8:
        return "SET" if v else ""
    return f"{v[:4]}...{v[-4:]}"


def _persist_env_keys(updates: dict[str, str]) -> None:
    """Safely upsert only GEMINI_API_KEY* entries in backend/.env."""
    lines = _ENV_PATH.read_text(encoding="utf-8").splitlines() if _ENV_PATH.exists() else []
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        new_lines.append(line)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    _ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get("/gemini-queue")
def get_gemini_queue_settings():
    """Return masked 3-key queue status, active slot, and cooldown timers."""
    s = get_settings()
    pool = gemini_pool.pool_status()
    raw_map = {
        "key_1": ("GEMINI_API_KEY", s.gemini_api_key),
        "key_2": ("GEMINI_API_KEY_1", s.gemini_api_key_1),
        "key_3": ("GEMINI_API_KEY_2", s.gemini_api_key_2),
    }
    pool_by_slot = {sl["slot"]: sl for sl in pool.get("slots", [])}
    slots_out = []
    for slot, (env_name, val) in raw_map.items():
        st = pool_by_slot.get(slot, {})
        slots_out.append(
            {
                "slot": slot,
                "env_var": env_name,
                "configured": bool((val or "").strip()),
                "masked": _mask_key(val),
                "status": st.get("status", "unconfigured" if not (val or "").strip() else "ready"),
                "cooldown_remaining_sec": st.get("cooldown_remaining_sec", 0),
                "last_error": st.get("last_error"),
            }
        )
    return {
        "configured_keys": pool["configured_keys"],
        "max_queue_size": 3,
        "active_slot": pool["active_slot"],
        "failover_policy": "Rotate key_1 -> key_2 -> key_3 immediately on HTTP 429 / quota",
        "slots": slots_out,
    }


@router.post("/gemini-queue")
def update_gemini_queue_settings(payload: GeminiQueueUpdateIn):
    """Update up to 3 Gemini keys cleanly in environment + backend/.env without exposing them."""
    updates: dict[str, str] = {}
    if payload.gemini_api_key is not None:
        updates["GEMINI_API_KEY"] = payload.gemini_api_key.strip()
    if payload.gemini_api_key_1 is not None:
        updates["GEMINI_API_KEY_1"] = payload.gemini_api_key_1.strip()
    if payload.gemini_api_key_2 is not None:
        updates["GEMINI_API_KEY_2"] = payload.gemini_api_key_2.strip()

    if updates:
        for k, v in updates.items():
            os.environ[k] = v
        _persist_env_keys(updates)
        get_settings.cache_clear()
        gemini_pool._COOLDOWN_UNTIL.clear()
        gemini_pool._LAST_ERRORS.clear()

    return {"ok": True, **get_gemini_queue_settings()}


@router.post("/gemini-test")
def test_gemini_queue_settings():
    """Run a tiny live probe through the 3-key failover pool."""
    if not gemini_pool.get_key_queue():
        return {"ok": False, "detail": "No Gemini keys configured.", **get_gemini_queue_settings()}
    try:
        txt, slot = gemini_pool.generate_with_failover(
            contents="Reply with exact word: READY",
            model="gemini-2.0-flash",
        )
        return {"ok": True, "responded_by_slot": slot, "reply": txt[:60], **get_gemini_queue_settings()}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)[:180], **get_gemini_queue_settings()}

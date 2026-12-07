"""Shared 3-key Gemini API pool with automatic 429 / quota failover queue."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, List, Tuple

from ..config import get_settings

logger = logging.getLogger("soiledge.gemini_pool")

_LOCK = threading.Lock()
_NEXT_IDX = 0
_COOLDOWN_UNTIL: dict[str, float] = {}
_LAST_ERRORS: dict[str, str] = {}

_PLACEHOLDERS = {"", "YOUR_GEMINI_API_KEY_HERE", "your-gemini-api-key"}


def _is_valid_key(val: str) -> bool:
    clean = (val or "").strip()
    return bool(clean) and clean not in _PLACEHOLDERS


def get_key_queue() -> List[Tuple[str, str]]:
    """Return configured (slot_name, api_key) pairs in queue order (up to 3)."""
    s = get_settings()
    candidates = [
        ("key_1", s.gemini_api_key),
        ("key_2", s.gemini_api_key_1),
        ("key_3", s.gemini_api_key_2),
    ]
    return [(slot, key.strip()) for slot, key in candidates if _is_valid_key(key)]


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in ("429", "resource_exhausted", "rate limit", "quota", "too many requests")
    )


def pool_status() -> dict[str, Any]:
    """Return non-sensitive queue status for diagnostics and AI Studio clients."""
    now = time.time()
    queue = get_key_queue()
    slots = []
    for slot, _ in queue:
        rem = max(0, round(_COOLDOWN_UNTIL.get(slot, 0.0) - now, 1))
        slots.append(
            {
                "slot": slot,
                "status": "cooldown" if rem > 0 else "ready",
                "cooldown_remaining_sec": rem,
                "last_error": _LAST_ERRORS.get(slot),
            }
        )
    return {
        "configured_keys": len(queue),
        "max_queue_size": 3,
        "active_slot": queue[_NEXT_IDX % len(queue)][0] if queue else None,
        "slots": slots,
    }


def generate_with_failover(
    contents: Any,
    model: str = "gemini-2.0-flash",
    rate_limit_cooldown_sec: int = 65,
) -> Tuple[str, str]:
    """
    Execute Gemini generate_content across the 3-key queue.
    On 429 / quota / transient failure, rotates to the next key within the same request.
    Returns (response_text, slot_name).
    """
    global _NEXT_IDX

    queue = get_key_queue()
    if not queue:
        raise RuntimeError(
            "No valid Gemini API keys configured (set GEMINI_API_KEY, GEMINI_API_KEY_1, GEMINI_API_KEY_2 in .env)"
        )

    from google import genai  # type: ignore

    now = time.time()
    with _LOCK:
        start = _NEXT_IDX % len(queue)
        ordered = [queue[(start + offset) % len(queue)] for offset in range(len(queue))]

    # Prefer keys not currently in 429 cooldown, falling back to cooled-down keys as last resort
    ready = [(s, k) for s, k in ordered if _COOLDOWN_UNTIL.get(s, 0.0) <= now]
    cooling = [(s, k) for s, k in ordered if _COOLDOWN_UNTIL.get(s, 0.0) > now]
    attempt_order = ready + cooling

    last_exc: Exception | None = None
    for slot, api_key in attempt_order:
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(model=model, contents=contents)
            text = (resp.text or "").strip()
            with _LOCK:
                _COOLDOWN_UNTIL.pop(slot, None)
                _LAST_ERRORS.pop(slot, None)
            return text, slot
        except Exception as exc:
            last_exc = exc
            is_429 = _is_rate_limit_error(exc)
            cd = rate_limit_cooldown_sec if is_429 else 15
            with _LOCK:
                _COOLDOWN_UNTIL[slot] = time.time() + cd
                _LAST_ERRORS[slot] = str(exc)[:180]
                slot_idx = next((i for i, (sn, _) in enumerate(queue) if sn == slot), 0)
                _NEXT_IDX = (slot_idx + 1) % len(queue)
            logger.warning(
                "Gemini %s failed (%s). Rotating queue to next slot.",
                slot,
                "429 rate-limit" if is_429 else type(exc).__name__,
            )

    raise RuntimeError(f"All {len(queue)} Gemini API keys failed: {last_exc}")

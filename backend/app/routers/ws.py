"""WebSocket real-time telemetry hub.

Clients connect to: ws://host/api/ws/fields/{field_id}/live?token=<JWT>
On new telemetry POST the telemetry router calls `manager.broadcast()`.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from jose import JWTError, jwt

from ..config import get_settings

logger = logging.getLogger("soiledge.ws")
router = APIRouter(prefix="/api/ws", tags=["websocket"])


class ConnectionManager:
    """Manages active WebSocket connections, keyed by field_id."""

    def __init__(self) -> None:
        # field_id → list of active WebSocket connections
        self._connections: Dict[int, List[WebSocket]] = defaultdict(list)

    async def connect(self, field_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._connections[field_id].append(ws)
        logger.info("WS connected field=%s total=%s", field_id, len(self._connections[field_id]))

    def disconnect(self, field_id: int, ws: WebSocket) -> None:
        conns = self._connections.get(field_id, [])
        if ws in conns:
            conns.remove(ws)
        logger.info("WS disconnected field=%s remaining=%s", field_id, len(conns))

    async def broadcast(self, field_id: int, payload: dict) -> None:
        """Send JSON payload to all subscribers for *field_id*."""
        dead: List[WebSocket] = []
        for ws in list(self._connections.get(field_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(field_id, ws)


# Singleton shared between this router and the telemetry router
manager = ConnectionManager()


def _decode_token(token: str) -> int | None:
    """Return user_id from JWT or None if invalid."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        uid = payload.get("sub")
        return int(uid) if uid is not None else None
    except (JWTError, ValueError, TypeError):
        return None


@router.websocket("/fields/{field_id}/live")
async def ws_field_live(
    field_id: int,
    websocket: WebSocket,
    token: str = Query(default=""),
) -> None:
    """Real-time telemetry stream for a field.

    Authentication: pass JWT as ``?token=<JWT>`` query param.
    If token is invalid, the socket is closed with code 4001.
    """
    user_id = _decode_token(token)
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(field_id, websocket)
    try:
        # Keep the socket alive; we only send server→client
        while True:
            await websocket.receive_text()  # just drain pings from client
    except WebSocketDisconnect:
        manager.disconnect(field_id, websocket)

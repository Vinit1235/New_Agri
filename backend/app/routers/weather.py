"""Weather forecast router.

GET /api/fields/{field_id}/weather  — 7-day Open-Meteo forecast for field's lat/lon
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user_optional
from ..database import get_db
from ..services.weather import get_forecast
from .health import _owned_field

router = APIRouter(prefix="/api/fields", tags=["weather"])


@router.get("/{field_id}/weather")
async def field_weather(
    field_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return 7-day weather forecast for the field's registered location."""
    field = _owned_field(field_id, user, db)
    lat = field.lat or 20.5937   # India centre fallback
    lon = field.lon or 78.9629
    return await get_forecast(lat, lon)

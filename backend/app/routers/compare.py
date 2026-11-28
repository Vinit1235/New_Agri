"""Multi-field comparison endpoint.

GET /api/fields/compare?ids=1,2,3
Returns latest health + latest sensor reading for each requested field_id.
Only fields owned by the current user are included; unknown or unowned IDs are silently skipped.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import get_current_user_optional
from ..database import get_db
from ..models import Field, SatelliteObservation, SensorReading

router = APIRouter(prefix="/api/fields", tags=["compare"])


@router.get("/compare")
def compare_fields(
    ids: str = Query(description="Comma-separated field IDs, e.g. 1,2,3"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
) -> Dict[str, Any]:
    """Return a side-by-side comparison payload for the requested field IDs."""
    # Parse and deduplicate IDs
    try:
        id_list: List[int] = list(dict.fromkeys(int(x.strip()) for x in ids.split(",") if x.strip()))
    except ValueError:
        return {"ok": False, "error": "ids must be comma-separated integers", "fields": []}

    result: List[Dict[str, Any]] = []
    for fid in id_list:
        q = db.query(Field).filter(Field.id == fid)
        if user:
            q = q.filter(Field.user_id == user.id)
        field: Optional[Field] = q.first()
        if field is None:
            continue

        # Latest satellite observation
        obs: Optional[SatelliteObservation] = (
            db.query(SatelliteObservation)
            .filter(SatelliteObservation.field_id == field.id)
            .order_by(SatelliteObservation.date.desc())
            .first()
        )

        # Latest sensor reading
        reading: Optional[SensorReading] = (
            db.query(SensorReading)
            .filter(SensorReading.field_id == field.id)
            .order_by(SensorReading.timestamp.desc())
            .first()
        )

        result.append(
            {
                "field_id": field.id,
                "name": field.name,
                "crop_type": field.crop_type,
                "health_status": field.health_status,
                "health_reason": field.health_reason,
                "ndvi": obs.ndvi if obs else None,
                "ndwi": obs.ndwi if obs else None,
                "cloud_pct": obs.cloud_pct if obs else None,
                "observed_at": obs.date.isoformat() if obs else None,
                "moisture": reading.moisture if reading else None,
                "temperature": reading.temperature if reading else None,
                "humidity": reading.humidity if reading else None,
                "last_reading_at": reading.timestamp.isoformat() if reading else None,
            }
        )

    return {"ok": True, "fields": result}

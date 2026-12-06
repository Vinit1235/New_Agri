"""/api/fields/{id}/health and /api/fields/{id}/satellite

  * GET  /api/fields/{id}/satellite            — list of observations
  * GET  /api/fields/{id}/health              — current verdict + soil context
  * GET  /api/fields/{id}/health/trend        — last N points for the chart
  * POST /api/fields/{id}/satellite/refresh   — manual refresh (returns new obs)
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

logger = logging.getLogger("soiledge.health")
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user, get_current_user_optional
from ..database import get_db
from ..jobs.satellite_job import refresh_field_satellite
from ..services.health_rules import compute_health, growth_stage, expected_ndvi_range

router = APIRouter(prefix="/api/fields", tags=["health"])


def _owned_field(field_id: int, user: Optional[models.User], db: Session) -> models.Field:
    q = db.query(models.Field).filter(models.Field.id == field_id)
    if user:
        f = q.filter(models.Field.user_id == user.id).first()
        if f:
            return f
    f = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not f:
        f = db.query(models.Field).first()
    if not f:
        raise HTTPException(status_code=404, detail="Field not found")
    return f


# ---------------------------------------------------------------------------
# Satellite observations list
# ---------------------------------------------------------------------------
@router.get("/{field_id}/satellite", response_model=List[schemas.SatelliteOut])
def list_satellite(
    field_id: int,
    user: Optional[models.User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
    limit: int = Query(default=90, ge=1, le=730),
):
    field = _owned_field(field_id, user, db)
    obs = (
        db.query(models.SatelliteObservation)
        .filter(models.SatelliteObservation.field_id == field.id)
        .order_by(models.SatelliteObservation.date.desc())
        .limit(limit)
        .all()
    )
    return obs


# ---------------------------------------------------------------------------
# Current health
# ---------------------------------------------------------------------------
@router.get("/{field_id}/health", response_model=schemas.HealthOut)
def current_health(
    field_id: int,
    user: Optional[models.User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    field = _owned_field(field_id, user, db)
    obs = (
        db.query(models.SatelliteObservation)
        .filter(models.SatelliteObservation.field_id == field.id)
        .order_by(models.SatelliteObservation.date.desc())
        .first()
    )
    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field.id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )

    ndvi = obs.ndvi if obs else None
    ndwi = obs.ndwi if obs else None
    cloud = obs.cloud_pct if obs else None

    verdict = compute_health(
        crop_type=field.crop_type,
        planting_date=field.planting_date,
        ndvi=ndvi,
        ndwi=ndwi,
        cloud_pct=cloud,
        prev_ndvi=None,  # trend handled in refresh; here we just report snapshot
        latest_moisture=reading.moisture if reading else None,
        latest_ec_dsm=reading.ec_dsm if reading else None,
        latest_ph=reading.ph if reading else None,
    )

    soil_ctx = None
    if reading is not None:
        soil_ctx = {
            "moisture": reading.moisture,
            "temperature": reading.temperature,
            "humidity": reading.humidity,
            "soil_temperature": reading.soil_temperature,
            "ph": reading.ph,
            "ec_dsm": reading.ec_dsm,
            "nitrogen": reading.nitrogen,
            "phosphorus": reading.phosphorus,
            "potassium": reading.potassium,
            "timestamp": reading.timestamp.isoformat(),
        }

    return schemas.HealthOut(
        field_id=field.id,
        status=verdict.status,
        reason=verdict.reason,
        ndvi=ndvi,
        ndwi=ndwi,
        cloud_pct=cloud,
        observed_at=obs.date if obs else None,
        soil=soil_ctx,
    )


# ---------------------------------------------------------------------------
# Trend chart
# ---------------------------------------------------------------------------
@router.get("/{field_id}/health/trend", response_model=schemas.HealthTrendOut)
def health_trend(
    field_id: int,
    user: Optional[models.User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
    days: int = Query(default=90, ge=1, le=730),
):
    field = _owned_field(field_id, user, db)
    since = date.today() - timedelta(days=days)
    obs = (
        db.query(models.SatelliteObservation)
        .filter(
            models.SatelliteObservation.field_id == field.id,
            models.SatelliteObservation.date >= since,
        )
        .order_by(models.SatelliteObservation.date.asc())
        .all()
    )
    if not obs:
        # Handle historical scene dates (e.g. 2024 Sentinel scenes when system clock is 2026)
        latest = (
            db.query(models.SatelliteObservation)
            .filter(models.SatelliteObservation.field_id == field.id)
            .order_by(models.SatelliteObservation.date.desc())
            .first()
        )
        if latest:
            hist_since = latest.date - timedelta(days=days)
            obs = (
                db.query(models.SatelliteObservation)
                .filter(
                    models.SatelliteObservation.field_id == field.id,
                    models.SatelliteObservation.date >= hist_since,
                )
                .order_by(models.SatelliteObservation.date.asc())
                .all()
            )
    return schemas.HealthTrendOut(
        field_id=field.id,
        points=[
            schemas.HealthTrendPoint(
                date=o.date, ndvi=o.ndvi, ndwi=o.ndwi, health_status=o.health_status,
            )
            for o in obs
        ],
    )


from fastapi.responses import Response
from ..services.sentinel import fetch_satellite_raster


# ---------------------------------------------------------------------------
# Live Sentinel-2 NDVI & NDWI Raster Layer Overlays
# ---------------------------------------------------------------------------
@router.get("/{field_id}/satellite/raster/{layer_type}")
def get_satellite_raster(
    field_id: int,
    layer_type: str,
    user: Optional[models.User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    layer = layer_type.lower()
    if layer not in ("ndvi", "ndwi"):
        raise HTTPException(status_code=400, detail="layer_type must be 'ndvi' or 'ndwi'")
    field = _owned_field(field_id, user, db)
    try:
        png_bytes = fetch_satellite_raster(field, layer_type=layer)
        return Response(content=png_bytes, media_type="image/png")
    except Exception as err:
        logger.exception("Satellite raster error: %s", err)
        raise HTTPException(status_code=502, detail=f"Failed to fetch satellite imagery: {err}")


# ---------------------------------------------------------------------------
# Manual refresh
# ---------------------------------------------------------------------------
@router.post("/{field_id}/satellite/refresh", response_model=Optional[schemas.SatelliteOut])
def refresh_satellite(
    field_id: int,
    user: Optional[models.User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    field = _owned_field(field_id, user, db)
    obs = refresh_field_satellite(db, field)
    return obs


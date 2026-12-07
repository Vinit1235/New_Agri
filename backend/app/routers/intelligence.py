"""Krishinayan Decision-Support Router — exposes the 4 core engines:
1. Satellite-IoT Data Fusion (/fusion)
2. Explainable AI Recommendations (/recommendations/explainable)
3. Weather-Aware Irrigation & Confirmation (/irrigation-decision, /irrigation-confirm)
4. Historical Crop Health & Anomaly Detection (/anomalies)
5. Combined Decision Brief (/krishinayan-brief)
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user_optional
from ..database import get_db
from ..services.anomaly_detection import detect_historical_anomalies
from ..services.data_fusion_engine import run_data_fusion
from ..services.irrigation_decision_engine import (
    evaluate_irrigation_decision,
    record_and_confirm_irrigation,
)
from ..services.recommendation_engine import generate_explainable_recommendation
from .health import _owned_field

router = APIRouter(prefix="/api/fields", tags=["krishinayan-intelligence"])


class IrrigationConfirmIn(BaseModel):
    confirm: bool
    duration_sec: int = 120
    note: str = ""


@router.get("/{field_id}/fusion")
def get_satellite_iot_fusion(
    field_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return zone-level Sentinel-2 NDVI/NDWI + ESP32 IoT data fusion and GeoJSON."""
    _owned_field(field_id, user, db)
    return run_data_fusion(field_id, db)


@router.get("/{field_id}/recommendations/explainable")
async def get_explainable_recommendation(
    field_id: int,
    use_gemini: bool = Query(default=False),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return evidence-backed recommendation with confidence and missing-data warnings."""
    _owned_field(field_id, user, db)
    return await generate_explainable_recommendation(field_id, db, use_gemini=use_gemini)


@router.get("/{field_id}/irrigation-decision")
async def get_weather_aware_irrigation(
    field_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Evaluate soil moisture + weather forecast + ET0 and request farmer confirmation."""
    _owned_field(field_id, user, db)
    return await evaluate_irrigation_decision(field_id, db)


@router.post("/{field_id}/irrigation-confirm")
def confirm_weather_aware_irrigation(
    field_id: int,
    payload: IrrigationConfirmIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Record farmer confirmation and queue ESP32 GPIO 23 pump over Wi-Fi if approved."""
    _owned_field(field_id, user, db)
    return record_and_confirm_irrigation(
        db,
        field_id=field_id,
        confirm=payload.confirm,
        duration_sec=payload.duration_sec,
        note=payload.note,
    )


@router.get("/{field_id}/anomalies")
def get_historical_anomalies(
    field_id: int,
    days: int = Query(default=60, ge=7, le=365),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return temporal crop health anomalies and NDVI/NDWI/moisture/temp trajectories."""
    _owned_field(field_id, user, db)
    return detect_historical_anomalies(field_id, db, days=days)


@router.get("/{field_id}/krishinayan-brief")
async def get_krishinayan_brief(
    field_id: int,
    use_gemini: bool = Query(default=False),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Unified Observe -> Correlate -> Explain -> Act -> Learn decision-support snapshot."""
    _owned_field(field_id, user, db)
    fusion = run_data_fusion(field_id, db)
    rec = await generate_explainable_recommendation(field_id, db, use_gemini=use_gemini)
    irrigation = await evaluate_irrigation_decision(field_id, db)
    anomalies = detect_historical_anomalies(field_id, db)
    return {
        "field_id": field_id,
        "fusion": fusion,
        "recommendation": rec,
        "irrigation_decision": irrigation,
        "anomalies": anomalies,
    }

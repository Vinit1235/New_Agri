"""Yield prediction router using trained linear regression model.

GET /api/fields/{field_id}/yield-prediction
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user_optional
from ..database import get_db
from ..models import SatelliteObservation, SensorReading
from .health import _owned_field

router = APIRouter(prefix="/api/fields", tags=["yield-prediction"])

_ARTIFACT_PATH = Path(__file__).resolve().parents[2] / "ml" / "artifacts" / "yield_model.json"

_DEFAULT_WEIGHTS = {
    "intercept": 0.45,
    "coefficients": {
        "ndvi": 5.4,
        "ndwi": 1.2,
        "moisture": 0.025,
        "temperature": -0.02,
    },
    "rmse_t_ha": 0.35,
}


def _load_model() -> dict:
    if _ARTIFACT_PATH.exists():
        try:
            return json.loads(_ARTIFACT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return _DEFAULT_WEIGHTS


@router.get("/{field_id}/yield-prediction")
def predict_yield(
    field_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Predict crop yield (tonnes/hectare) from latest satellite & soil telemetry."""
    field = _owned_field(field_id, user, db)

    obs: Optional[SatelliteObservation] = (
        db.query(SatelliteObservation)
        .filter(SatelliteObservation.field_id == field.id)
        .order_by(SatelliteObservation.date.desc())
        .first()
    )
    reading: Optional[SensorReading] = (
        db.query(SensorReading)
        .filter(SensorReading.field_id == field.id)
        .order_by(SensorReading.timestamp.desc())
        .first()
    )

    ndvi = obs.ndvi if (obs and obs.ndvi is not None) else 0.62
    ndwi = obs.ndwi if (obs and obs.ndwi is not None) else 0.08
    moisture = reading.moisture if (reading and reading.moisture is not None) else 40.0
    temperature = reading.temperature if (reading and reading.temperature is not None) else 26.0

    model = _load_model()
    coef = model["coefficients"]
    pred = (
        model["intercept"]
        + coef["ndvi"] * ndvi
        + coef["ndwi"] * ndwi
        + coef["moisture"] * moisture
        + coef["temperature"] * temperature
    )
    pred = max(0.5, round(float(pred), 2))
    rmse = float(model.get("rmse_t_ha", 0.35))

    return {
        "ok": True,
        "field_id": field.id,
        "crop_type": field.crop_type,
        "predicted_yield_t_ha": pred,
        "confidence_interval_t_ha": [round(max(0.2, pred - rmse), 2), round(pred + rmse, 2)],
        "inputs": {
            "ndvi": round(ndvi, 3),
            "ndwi": round(ndwi, 3),
            "moisture": round(moisture, 1),
            "temperature": round(temperature, 1),
        },
        "model_source": "yield_model.json" if _ARTIFACT_PATH.exists() else "default_weights",
    }

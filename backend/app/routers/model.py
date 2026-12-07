"""/api/model — diagnostic endpoints around the trained soil-AI model.

The model is trained offline (see backend/ml/train_esp32_model.py) and the
artefacts are loaded at startup. These endpoints let the frontend (and the
operator) verify that the model is loaded, see its training metadata, and
re-score individual readings.
"""
from __future__ import annotations

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import get_current_user, get_current_user_optional
from ..database import get_db
from .. import models
from ..services.soil_model import (
    classify,
    action_name,
    derive_pump_fertilizer,
    model_info,
    recommend_fertilizer,
    recommend_crop,
)
from ..services.weather import get_forecast

router = APIRouter(prefix="/api/model", tags=["model"])


class ScoreIn(BaseModel):
    temperature: float = Field(..., ge=-40, le=80)
    moisture: float = Field(..., ge=0, le=100)
    humidity: float = Field(default=50.0, ge=0, le=100)
    ph: Optional[float] = Field(default=None, ge=0, le=14)
    ec_dsm: Optional[float] = Field(default=None, ge=0, le=25)
    nitrogen: Optional[float] = Field(default=None, ge=0, le=2000)
    phosphorus: Optional[float] = Field(default=None, ge=0, le=2000)
    potassium: Optional[float] = Field(default=None, ge=0, le=2000)
    crop_type: str = "general"


class ScoreOut(BaseModel):
    action: int
    action_name: str
    pump: bool
    fertilizer: bool


@router.get("/info")
def info(_user: models.User = Depends(get_current_user)):
    """Training metadata: source, accuracy, feature importances, etc."""
    return model_info()


@router.post("/score", response_model=ScoreOut)
def score(payload: ScoreIn, _user: models.User = Depends(get_current_user)):
    """Re-score a sensor reading through the 4-feature CART tree (or moisture fallback)."""
    code = classify(payload.temperature, payload.moisture, ph=payload.ph, ec_dsm=payload.ec_dsm)
    pump, fert = derive_pump_fertilizer(
        code,
        moisture=payload.moisture,
        ph=payload.ph,
        ec_dsm=payload.ec_dsm,
        nitrogen=payload.nitrogen,
        phosphorus=payload.phosphorus,
        potassium=payload.potassium,
        crop_type=payload.crop_type,
    )
    return ScoreOut(action=code, action_name=action_name(code), pump=pump, fertilizer=fert)


# ---------------------------------------------------------------------------
# FAO-56 Penman-Monteith ET0 + Soil Water Balance Digital Twin
# ---------------------------------------------------------------------------
_CROP_KC = {
    "tomato":    (1.05, 50.0, 180),
    "wheat":     (1.00, 40.0, 240),
    "rice":      (1.20, 75.0, 360),
    "paddy":     (1.20, 75.0, 360),
    "cotton":    (1.05, 35.0, 180),
    "sugarcane": (1.25, 60.0, 300),
    "maize":     (1.15, 45.0, 200),
    "potato":    (1.05, 55.0, 180),
    "chilli":    (1.00, 45.0, 180),
    "onion":     (1.00, 45.0, 180),
    "chickpea":  (0.90, 35.0, 150),
    "mustard":   (0.95, 35.0, 180),
    "groundnut": (1.00, 40.0, 180),
    "soybean":   (1.05, 45.0, 180),
    "banana":    (1.15, 60.0, 240),
    "mango":     (0.90, 40.0, 240),
    "grapes":    (0.85, 45.0, 180),
    "general":   (1.00, 45.0, 200),
}


class WaterBalanceIn(BaseModel):
    moisture: float = Field(..., ge=0, le=100)
    temperature: float = Field(..., ge=-20, le=60)
    humidity: float = Field(default=55.0, ge=1, le=100)
    wind_speed_kmh: float = Field(default=8.0, ge=0, le=120)
    rain_forecast_mm: float = Field(default=0.0, ge=0, le=500)
    temp_min: Optional[float] = None
    temp_max: Optional[float] = None
    crop_type: str = "Wheat"
    root_zone_mm: float = Field(default=120.0, ge=20, le=500)


class WaterBalanceOut(BaseModel):
    crop_type: str
    kc: float
    et0_mm_day: float
    etc_mm_day: float
    vpd_kpa: float
    dew_point_c: float
    current_moisture_pct: float
    predicted_tomorrow_moisture_pct: float
    rain_forecast_mm: float
    irrigation_needed: bool
    recommended_pump_sec: int
    reason: str


def compute_penman_monteith_water_balance(inp: WaterBalanceIn) -> WaterBalanceOut:
    """Compute FAO-56 Penman-Monteith ET0, VPD, Dew Point, and tomorrow's soil moisture."""
    t_mean = inp.temperature
    t_min = inp.temp_min if inp.temp_min is not None else t_mean - 4.0
    t_max = inp.temp_max if inp.temp_max is not None else t_mean + 4.0
    rh = max(5.0, min(100.0, inp.humidity))

    # Saturation & actual vapor pressure (kPa)
    es = 0.6108 * math.exp((17.27 * t_mean) / (t_mean + 237.3))
    ea = es * (rh / 100.0)
    vpd = max(0.0, es - ea)

    # Magnus Dew Point (C)
    gamma_m = math.log(rh / 100.0) + (17.27 * t_mean) / (237.3 + t_mean)
    dew_point = (237.3 * gamma_m) / (17.27 - gamma_m)

    # Slope of vapor pressure curve (kPa/C) & psychrometric constant (kPa/C)
    delta = (4098.0 * es) / ((t_mean + 237.3) ** 2)
    gamma = 0.0665  # sea-level standard

    # Wind speed at 2m height (m/s)
    u2 = max(0.5, (inp.wind_speed_kmh / 3.6) * 0.75)

    # Net radiation estimate (MJ/m2/day) via Hargreaves temperature-range proxy
    dt = max(2.0, t_max - t_min)
    rn = max(2.0, 0.16 * math.sqrt(dt) * (t_mean + 17.8) * 0.408)

    # FAO-56 Penman-Monteith ET0 (mm/day)
    num = 0.408 * delta * rn + gamma * (900.0 / (t_mean + 273.0)) * u2 * vpd
    den = delta + gamma * (1.0 + 0.34 * u2)
    et0 = max(0.5, num / den)

    kc, target_min_pct, max_run_sec = _CROP_KC.get(inp.crop_type.lower(), _CROP_KC["general"])
    etc = et0 * kc

    # Soil water balance for next 24h
    delta_mm = inp.rain_forecast_mm - etc
    delta_pct = (delta_mm / inp.root_zone_mm) * 100.0
    predicted_tomorrow = max(0.0, min(100.0, inp.moisture + delta_pct))

    # Dynamic pump runtime instead of static <25% threshold
    if inp.rain_forecast_mm >= etc * 1.2 and inp.moisture >= target_min_pct - 8.0:
        pump_sec = 0
        needed = False
        reason = (
            f"Skip irrigation: forecast rain ({inp.rain_forecast_mm:.1f} mm) covers "
            f"{inp.crop_type} ETc ({etc:.1f} mm/day)."
        )
    elif predicted_tomorrow < target_min_pct:
        deficit_pct = target_min_pct - predicted_tomorrow
        # Scale runtime proportionally to deficit (15s per % deficit, capped by crop watchdog)
        pump_sec = min(max_run_sec, max(20, int(round(deficit_pct * 15))))
        needed = True
        reason = (
            f"Dynamic irrigation ({pump_sec}s): predicted tomorrow moisture "
            f"{predicted_tomorrow:.1f}% is below {inp.crop_type} target ({target_min_pct:.0f}%)."
        )
    else:
        pump_sec = 0
        needed = False
        reason = (
            f"Hold irrigation: predicted tomorrow moisture ({predicted_tomorrow:.1f}%) "
            f"stays above {inp.crop_type} target ({target_min_pct:.0f}%)."
        )

    return WaterBalanceOut(
        crop_type=inp.crop_type,
        kc=round(kc, 2),
        et0_mm_day=round(et0, 2),
        etc_mm_day=round(etc, 2),
        vpd_kpa=round(vpd, 2),
        dew_point_c=round(dew_point, 1),
        current_moisture_pct=round(inp.moisture, 1),
        predicted_tomorrow_moisture_pct=round(predicted_tomorrow, 1),
        rain_forecast_mm=round(inp.rain_forecast_mm, 1),
        irrigation_needed=needed,
        recommended_pump_sec=pump_sec,
        reason=reason,
    )


@router.post("/water-balance", response_model=WaterBalanceOut)
def simulate_water_balance(
    payload: WaterBalanceIn,
    _user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Run FAO-56 Penman-Monteith ET0 + Soil Water Balance simulation."""
    return compute_penman_monteith_water_balance(payload)


@router.get("/water-balance/{field_id}", response_model=WaterBalanceOut)
async def field_water_balance(
    field_id: int,
    crop: Optional[str] = Query(default=None, description="Optional crop override"),
    db: Session = Depends(get_db),
    user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Digital Twin water-balance prediction using live sensor + tomorrow's weather forecast."""
    q = db.query(models.Field).filter(models.Field.id == field_id)
    if user:
        field = q.filter(models.Field.user_id == user.id).first() or db.query(models.Field).first()
    else:
        field = q.first() or db.query(models.Field).first()

    lat = field.lat if (field and field.lat is not None) else 30.894
    lon = field.lon if (field and field.lon is not None) else 75.8415
    crop_name = crop or (field.crop_type if field else "Wheat") or "Wheat"

    reading = None
    if field:
        reading = (
            db.query(models.SensorReading)
            .filter(models.SensorReading.field_id == field.id)
            .order_by(models.SensorReading.timestamp.desc())
            .first()
        )

    fc = await get_forecast(lat, lon, days=2)
    tomorrow = fc["forecast"][1] if len(fc.get("forecast", [])) > 1 else (fc["forecast"][0] if fc.get("forecast") else {})

    return compute_penman_monteith_water_balance(
        WaterBalanceIn(
            moisture=reading.moisture if (reading and reading.moisture is not None) else 43.5,
            temperature=reading.temperature if (reading and reading.temperature is not None) else 26.5,
            humidity=reading.humidity if (reading and reading.humidity is not None) else 58.0,
            wind_speed_kmh=float(tomorrow.get("wind_speed_kmh") or 8.0),
            rain_forecast_mm=float(tomorrow.get("precipitation_mm") or 0.0),
            temp_min=tomorrow.get("temp_min"),
            temp_max=tomorrow.get("temp_max"),
            crop_type=crop_name,
        )
    )


# ---------------------------------------------------------------------------
# NPK 7-in-1 Fertilizer & Crop Recommendation Endpoints
# ---------------------------------------------------------------------------
class FertilizerRecommendIn(BaseModel):
    nitrogen: float = Field(..., ge=0, le=2000)
    phosphorus: float = Field(..., ge=0, le=2000)
    potassium: float = Field(..., ge=0, le=2000)
    ph: float = Field(default=6.5, ge=0, le=14)
    ec_dsm: Optional[float] = Field(default=None, ge=0, le=25)
    moisture: Optional[float] = Field(default=None, ge=0, le=100)
    temperature: float = Field(default=26.0, ge=-40, le=80)
    humidity: float = Field(default=60.0, ge=0, le=100)
    crop_type: str = "general"


class CropRecommendIn(BaseModel):
    nitrogen: float = Field(..., ge=0, le=2000)
    phosphorus: float = Field(..., ge=0, le=2000)
    potassium: float = Field(..., ge=0, le=2000)
    ph: float = Field(default=6.5, ge=0, le=14)
    temperature: float = Field(default=26.0, ge=-40, le=80)
    humidity: float = Field(default=60.0, ge=0, le=100)
    rainfall: float = Field(default=100.0, ge=0, le=1000)


@router.post("/fertilizer-recommend")
def post_fertilizer_recommend(
    payload: FertilizerRecommendIn,
    _user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Recommend optimal fertilizer & kg/ha dosage from NPK 7-in-1 parameters."""
    return recommend_fertilizer(
        nitrogen=payload.nitrogen,
        phosphorus=payload.phosphorus,
        potassium=payload.potassium,
        temperature=payload.temperature,
        humidity=payload.humidity,
        ph=payload.ph,
        moisture=payload.moisture,
        ec_dsm=payload.ec_dsm,
        crop_type=payload.crop_type,
    )


@router.get("/fertilizer-recommend/{field_id}")
def get_field_fertilizer_recommend(
    field_id: int,
    crop: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Recommend fertilizer using the latest NPK 7-in-1 reading for a field."""
    q = db.query(models.Field).filter(models.Field.id == field_id)
    field = (q.filter(models.Field.user_id == user.id).first() if user else None) or q.first() or db.query(models.Field).first()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")

    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field.id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )
    has_npk = bool(
        reading
        and reading.nitrogen is not None
        and reading.phosphorus is not None
        and reading.potassium is not None
    )
    crop_name = crop or field.crop_type or "general"
    n_val = float(reading.nitrogen) if (reading and reading.nitrogen is not None) else 45.0
    p_val = float(reading.phosphorus) if (reading and reading.phosphorus is not None) else 28.0
    k_val = float(reading.potassium) if (reading and reading.potassium is not None) else 35.0
    ph_val = float(reading.ph) if (reading and reading.ph is not None) else 6.5
    ec_val = float(reading.ec_dsm) if (reading and reading.ec_dsm is not None) else None
    moist_val = float(reading.moisture) if (reading and reading.moisture is not None) else 42.0
    temp_val = float(reading.temperature) if (reading and reading.temperature is not None) else 26.5
    hum_val = float(reading.humidity) if (reading and reading.humidity is not None) else 60.0

    res = recommend_fertilizer(
        nitrogen=n_val,
        phosphorus=p_val,
        potassium=k_val,
        temperature=temp_val,
        humidity=hum_val,
        ph=ph_val,
        moisture=moist_val,
        ec_dsm=ec_val,
        crop_type=crop_name,
    )
    res["field_id"] = field.id
    res["sensor_backed"] = has_npk
    res["inputs"] = {
        "nitrogen": n_val,
        "phosphorus": p_val,
        "potassium": k_val,
        "ph": ph_val,
        "ec_dsm": ec_val,
        "moisture": moist_val,
        "temperature": temp_val,
        "humidity": hum_val,
    }
    return res


@router.post("/crop-recommend")
def post_crop_recommend(
    payload: CropRecommendIn,
    _user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Recommend best-fit crops for given NPK + pH + climate values."""
    return recommend_crop(
        nitrogen=payload.nitrogen,
        phosphorus=payload.phosphorus,
        potassium=payload.potassium,
        temperature=payload.temperature,
        humidity=payload.humidity,
        ph=payload.ph,
        rainfall=payload.rainfall,
    )


@router.get("/crop-recommend/{field_id}")
def get_field_crop_recommend(
    field_id: int,
    rainfall: float = Query(default=100.0, ge=0, le=1000),
    db: Session = Depends(get_db),
    user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Recommend best-fit crops from a field's latest NPK 7-in-1 reading."""
    q = db.query(models.Field).filter(models.Field.id == field_id)
    field = (q.filter(models.Field.user_id == user.id).first() if user else None) or q.first() or db.query(models.Field).first()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")

    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field.id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )
    has_npk = bool(
        reading
        and reading.nitrogen is not None
        and reading.phosphorus is not None
        and reading.potassium is not None
    )
    n_val = float(reading.nitrogen) if (reading and reading.nitrogen is not None) else 60.0
    p_val = float(reading.phosphorus) if (reading and reading.phosphorus is not None) else 40.0
    k_val = float(reading.potassium) if (reading and reading.potassium is not None) else 40.0
    ph_val = float(reading.ph) if (reading and reading.ph is not None) else 6.5
    temp_val = float(reading.temperature) if (reading and reading.temperature is not None) else 26.5
    hum_val = float(reading.humidity) if (reading and reading.humidity is not None) else 60.0

    res = recommend_crop(
        nitrogen=n_val,
        phosphorus=p_val,
        potassium=k_val,
        temperature=temp_val,
        humidity=hum_val,
        ph=ph_val,
        rainfall=rainfall,
    )
    res["field_id"] = field.id
    res["sensor_backed"] = has_npk
    return res


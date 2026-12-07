"""Priority 3 — Weather-Aware Smart Irrigation Decision Engine for Krishinayan.

Combines soil moisture thresholds, FAO-56 Penman-Monteith water balance,
72-hour rainfall/temperature forecast, and farmer confirmation gating before
dispatching pump activation to ESP32 GPIO 23.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from sqlalchemy.orm import Session

from .. import models
from ..routers.esp_schema import CROP_THRESHOLDS, apply_agent_control, resolve_device_for_field
from ..routers.model import WaterBalanceIn, compute_penman_monteith_water_balance
from .weather import get_forecast


async def evaluate_irrigation_decision(field_id: int, db: Session) -> Dict[str, Any]:
    """Compute weather-aware irrigation decision requiring farmer confirmation."""
    device, field = resolve_device_for_field(db, field_id=field_id)
    if not field:
        return {"error": "Field not found", "field_id": field_id}

    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field.id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )

    crop_name = field.crop_type or "general"
    rule = CROP_THRESHOLDS.get(crop_name.strip().lower(), CROP_THRESHOLDS["general"])
    min_m = float(rule["min_moisture"])
    target_m = float(rule["target_moisture"])
    max_run = int(rule["max_runtime"])

    moist = float(reading.moisture) if (reading and reading.moisture is not None) else 40.0
    temp = float(reading.temperature) if (reading and reading.temperature is not None) else 28.0
    rh = float(reading.humidity) if (reading and reading.humidity is not None) else 60.0

    lat = float(field.lat if field.lat is not None else 20.5937)
    lon = float(field.lon if field.lon is not None else 78.9629)
    wx = await get_forecast(lat, lon)
    forecast = wx.get("forecast", [])
    day0 = forecast[0] if forecast else {}
    rain_24h = round(float(day0.get("precipitation_mm", 0.0) or 0.0), 1)
    rain_72h = round(sum(float(d.get("precipitation_mm", 0.0) or 0.0) for d in forecast[:3]), 1)
    tmax = float(day0.get("temp_max", temp + 3.0) or (temp + 3.0))

    wb = compute_penman_monteith_water_balance(
        WaterBalanceIn(
            moisture=moist,
            temperature=temp,
            humidity=rh,
            wind_speed_kmh=float(day0.get("wind_speed_kmh", 8.0) or 8.0),
            rain_forecast_mm=rain_24h,
            temp_min=day0.get("temp_min"),
            temp_max=tmax,
            crop_type=crop_name,
        )
    )

    sensor_missing = reading is None or reading.moisture is None
    if sensor_missing:
        decision = "AWAITING_SENSOR"
        should_irrigate = False
        pump_sec = 0
        urgency = "low"
        reason = "No live soil moisture reading yet — deferring pump trigger until telemetry arrives."
    elif moist < min_m and rain_72h >= 8.0:
        decision = "DELAY_RAIN_EXPECTED"
        should_irrigate = False
        pump_sec = 0
        urgency = "moderate"
        reason = (
            f"Moisture ({moist:.1f}%) is below {min_m:.0f}%, but {rain_72h:.1f} mm rain is forecast "
            "over 72 hours — delaying irrigation to save water."
        )
    elif moist < min_m and tmax >= 34.0 and rain_72h < 3.0:
        decision = "IRRIGATE_HIGH_PRIORITY"
        should_irrigate = True
        pump_sec = min(max_run, max(60, wb.recommended_pump_sec))
        urgency = "high"
        reason = (
            f"Moisture ({moist:.1f}% < {min_m:.0f}%), peak heat ({tmax:.1f}°C), and dry forecast "
            f"({rain_72h:.1f} mm) elevate water-stress risk. Confirm {pump_sec}s drip cycle."
        )
    elif moist < min_m or wb.irrigation_needed:
        decision = "IRRIGATE_RECOMMENDED"
        should_irrigate = True
        pump_sec = min(max_run, max(30, wb.recommended_pump_sec))
        urgency = "moderate"
        reason = (
            f"Moisture ({moist:.1f}%) / tomorrow balance ({wb.predicted_tomorrow_moisture_pct:.1f}%) "
            f"indicates {pump_sec}s drip replenishment toward {target_m:.0f}% target."
        )
    else:
        decision = "HOLD_OPTIMAL"
        should_irrigate = False
        pump_sec = 0
        urgency = "low"
        reason = f"Soil moisture ({moist:.1f}%) is adequate (threshold {min_m:.0f}–{target_m:.0f}%)."

    return {
        "field_id": field.id,
        "device_id": device.device_id if device else "esp32-01",
        "crop_type": crop_name,
        "decision_code": decision,
        "should_irrigate": should_irrigate,
        "requires_farmer_confirmation": True,
        "recommended_duration_sec": pump_sec,
        "urgency": urgency,
        "reason": reason,
        "inputs": {
            "moisture_pct": round(moist, 1) if not sensor_missing else None,
            "min_threshold_pct": min_m,
            "target_threshold_pct": target_m,
            "air_temp_c": round(temp, 1) if (reading and reading.temperature is not None) else None,
            "forecast_tmax_c": round(tmax, 1),
            "rain_24h_mm": rain_24h,
            "rain_72h_mm": rain_72h,
            "et0_mm_day": wb.et0_mm_day,
            "etc_mm_day": wb.etc_mm_day,
            "weather_source": day0.get("source", "open-meteo"),
        },
    }


def record_and_confirm_irrigation(
    db: Session,
    *,
    field_id: int,
    confirm: bool,
    duration_sec: int = 120,
    note: str = "",
) -> Dict[str, Any]:
    """Record farmer confirmation decision and dispatch GPIO 23 pump over Wi-Fi if approved."""
    device, field = resolve_device_for_field(db, field_id=field_id)
    capped_sec = max(15, min(600, int(duration_sec)))

    if confirm:
        ctrl = apply_agent_control(
            db,
            field_id=field_id,
            pump=True,
            max_pump_runtime_sec=capped_sec,
        )
        evt = models.AutomationEvent(
            action=1,
            action_name=f"FARMER_CONFIRMED_IRRIGATION ({capped_sec}s)",
            pump=True,
            fertilizer=False,
            timestamp=datetime.utcnow(),
            device_id=device.id if device else 1,
            field_id=field.id if field else field_id,
        )
        db.add(evt)
        db.commit()
        return {
            "ok": True,
            "confirmed": True,
            "pump_queued": True,
            "duration_sec": capped_sec,
            "event_id": evt.id,
            "changes": ctrl.get("changes", []),
        }

    evt = models.AutomationEvent(
        action=0,
        action_name=f"FARMER_DEFERRED_IRRIGATION{': ' + note if note else ''}",
        pump=False,
        fertilizer=False,
        timestamp=datetime.utcnow(),
        device_id=device.id if device else 1,
        field_id=field.id if field else field_id,
    )
    db.add(evt)
    db.commit()
    return {
        "ok": True,
        "confirmed": False,
        "pump_queued": False,
        "event_id": evt.id,
        "message": "Irrigation skipped by farmer confirmation; decision logged.",
    }

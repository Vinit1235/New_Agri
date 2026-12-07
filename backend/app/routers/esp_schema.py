"""/api/esp/schema — Dynamic Configuration Schema Feed for ESP32 Field Nodes."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .. import models
from ..auth import get_device_by_token
from ..database import get_db

router = APIRouter(prefix="/api/esp", tags=["esp-schema"])

# Pending remote actuator overrides & dynamic agent thresholds (per device_id)
_PENDING_VALVE_CMD: dict[str, bool] = {}
_PENDING_PUMP_CMD: dict[str, bool] = {}
_CUSTOM_DEVICE_OVERRIDES: dict[str, dict] = {}
_SCHEMA_DIRTY: dict[str, bool] = {}

# Indian ICAR-aligned agronomic crop preset defaults (moisture % + runtime s + EC dS/m + NPK mg/kg)
CROP_THRESHOLDS = {
    "tomato":    {"min_moisture": 28.0, "target_moisture": 65.0, "max_runtime": 180, "max_ec": 2.5, "min_n": 70, "min_p": 40, "min_k": 40},
    "wheat":     {"min_moisture": 22.0, "target_moisture": 50.0, "max_runtime": 240, "max_ec": 4.0, "min_n": 70, "min_p": 35, "min_k": 25},
    "rice":      {"min_moisture": 50.0, "target_moisture": 85.0, "max_runtime": 360, "max_ec": 3.0, "min_n": 60, "min_p": 30, "min_k": 30},
    "paddy":     {"min_moisture": 50.0, "target_moisture": 85.0, "max_runtime": 360, "max_ec": 3.0, "min_n": 60, "min_p": 30, "min_k": 30},
    "cotton":    {"min_moisture": 20.0, "target_moisture": 45.0, "max_runtime": 180, "max_ec": 5.0, "min_n": 80, "min_p": 30, "min_k": 15},
    "sugarcane": {"min_moisture": 35.0, "target_moisture": 70.0, "max_runtime": 300, "max_ec": 3.5, "min_n": 90, "min_p": 40, "min_k": 50},
    "maize":     {"min_moisture": 25.0, "target_moisture": 60.0, "max_runtime": 200, "max_ec": 3.2, "min_n": 65, "min_p": 30, "min_k": 20},
    "potato":    {"min_moisture": 30.0, "target_moisture": 65.0, "max_runtime": 180, "max_ec": 2.2, "min_n": 80, "min_p": 45, "min_k": 55},
    "chilli":    {"min_moisture": 25.0, "target_moisture": 60.0, "max_runtime": 180, "max_ec": 2.5, "min_n": 70, "min_p": 35, "min_k": 35},
    "onion":     {"min_moisture": 28.0, "target_moisture": 60.0, "max_runtime": 180, "max_ec": 2.0, "min_n": 65, "min_p": 35, "min_k": 40},
    "chickpea":  {"min_moisture": 20.0, "target_moisture": 45.0, "max_runtime": 150, "max_ec": 2.5, "min_n": 25, "min_p": 40, "min_k": 25},
    "mustard":   {"min_moisture": 20.0, "target_moisture": 45.0, "max_runtime": 180, "max_ec": 3.5, "min_n": 55, "min_p": 30, "min_k": 25},
    "groundnut": {"min_moisture": 22.0, "target_moisture": 50.0, "max_runtime": 180, "max_ec": 2.8, "min_n": 25, "min_p": 40, "min_k": 35},
    "soybean":   {"min_moisture": 25.0, "target_moisture": 55.0, "max_runtime": 180, "max_ec": 3.0, "min_n": 30, "min_p": 45, "min_k": 30},
    "banana":    {"min_moisture": 35.0, "target_moisture": 70.0, "max_runtime": 240, "max_ec": 2.2, "min_n": 90, "min_p": 45, "min_k": 60},
    "mango":     {"min_moisture": 22.0, "target_moisture": 50.0, "max_runtime": 240, "max_ec": 2.5, "min_n": 50, "min_p": 30, "min_k": 40},
    "grapes":    {"min_moisture": 25.0, "target_moisture": 55.0, "max_runtime": 180, "max_ec": 2.0, "min_n": 55, "min_p": 40, "min_k": 60},
    "general":   {"min_moisture": 25.0, "target_moisture": 60.0, "max_runtime": 180, "max_ec": 2.5, "min_n": 60, "min_p": 30, "min_k": 30},
}


def resolve_device_for_field(db: Session, field_id: Optional[int] = None, device_id: Optional[str] = None) -> tuple[Optional[models.Device], Optional[models.Field]]:
    """Resolve active ESP32 device and linked field consistently."""
    device = None
    field = None
    if device_id:
        device = db.query(models.Device).filter(models.Device.device_id == device_id).first()
    if not device and field_id:
        device = db.query(models.Device).filter(models.Device.field_id == field_id).first()
    if not device:
        device = db.query(models.Device).filter(models.Device.device_id.like("%esp%")).first()
    if field_id:
        field = db.query(models.Field).filter(models.Field.id == field_id).first()
    elif device and device.field_id:
        field = db.query(models.Field).filter(models.Field.id == device.field_id).first()
    else:
        field = db.query(models.Field).order_by(models.Field.id.asc()).first()
    return device, field


def build_schema_for_state(device: Optional[models.Device], field: Optional[models.Field]) -> tuple[dict, str]:
    """Build dynamic ESP32 JSON schema merging Field crop + Agent overrides."""
    dev_key = device.device_id if device else "esp32-01"
    ov = _CUSTOM_DEVICE_OVERRIDES.get(dev_key, {})

    crop_name = str(ov.get("crop_type") or (field.crop_type if field and field.crop_type else "Tomato")).strip().capitalize()
    crop_key = crop_name.lower()
    base = CROP_THRESHOLDS.get(crop_key, CROP_THRESHOLDS["general"])

    min_m = float(ov.get("min_moisture_pct", base["min_moisture"]))
    target_m = float(ov.get("target_moisture_pct", base["target_moisture"]))
    max_run = int(ov.get("max_pump_runtime_sec", base["max_runtime"]))
    max_ec = float(ov.get("max_ec_dsm", base.get("max_ec", 2.5)))

    checksum_raw = f"{crop_name}-{min_m}-{target_m}-{max_run}-{max_ec}"
    checksum = "CRC-" + hashlib.md5(checksum_raw.encode()).hexdigest()[:8].upper()

    schema_doc = {
        "schema_version": "4.0.0",
        "device_id": dev_key,
        "zone_id": f"zone_{field.id:02d}" if field else "zone_01",
        "crop_profile": {
            "crop_name": crop_name,
            "stage": (field.health_status or "Vegetative") if field else "Vegetative",
        },
        "thresholds": {
            "min_moisture_pct": min_m,
            "target_moisture_pct": target_m,
            "critical_wilting_pct": 15.0,
            "saturation_cutoff_pct": 85.0,
            "max_ec_dsm": max_ec,
            "temp_min_c": 12.0,
            "temp_max_c": 38.0,
            "min_n_mg_kg": base["min_n"],
            "min_p_mg_kg": base["min_p"],
            "min_k_mg_kg": base["min_k"],
        },
        "actuation_rules": {
            "max_pump_runtime_sec": max_run,
            "soak_delay_sec": 180,
            "pulse_mode_enabled": False,
            "pulse_on_seconds": 120,
            "pulse_rest_seconds": 60,
        },
        "hardware_pins": {
            "moisture_adc_pin": 35,
            "dht_pin": 4,
            "pump_relay_pin": 23,
            "fertilizer_valve_pin": -1,
            "flow_sensor_pin": 27,
            "turbidity_pin": 34,
            "rs485_rx_pin": 16,
            "rs485_tx_pin": 17,
            "rs485_re_pin": 18,
            "rs485_de_pin": 19,
            "rs485_baud": 4800,
            "adc_dry_reading": 3300,
            "adc_wet_reading": 1400,
        },
        "edge_operating": {
            "check_interval_sec": 10,
            "telemetry_publish_interval_sec": 5,
            "schema_checksum": checksum,
        },
        "remote_actuation": {
            "pump_override": _PENDING_PUMP_CMD.get(dev_key),
            "fertilizer_override": _PENDING_VALVE_CMD.get(dev_key),
        },
    }
    return schema_doc, checksum


def apply_agent_control(
    db: Session,
    *,
    field_id: Optional[int] = None,
    device_id: Optional[str] = None,
    pump: Optional[bool] = None,
    crop_type: Optional[str] = None,
    min_moisture_pct: Optional[float] = None,
    target_moisture_pct: Optional[float] = None,
    max_pump_runtime_sec: Optional[int] = None,
    max_ec_dsm: Optional[float] = None,
) -> dict:
    """Queue Wi-Fi commands and automation threshold changes for the ESP32 node."""
    device, field = resolve_device_for_field(db, field_id=field_id, device_id=device_id)
    dev_keys = {device.device_id} if device else set()
    dev_keys.add("esp32-01")

    changes: list[str] = []
    if pump is not None:
        for k in dev_keys:
            _PENDING_PUMP_CMD[k] = bool(pump)
        evt = models.AutomationEvent(
            action=1 if pump else 0,
            action_name="AGENT_WIFI_PUMP_ON" if pump else "AGENT_WIFI_PUMP_OFF",
            pump=bool(pump),
            fertilizer=False,
            timestamp=datetime.utcnow(),
            device_id=device.id if device else 1,
            field_id=field.id if field else 1,
        )
        db.add(evt)
        changes.append(f"pump={'ON' if pump else 'OFF'} (queued for GPIO 23)")

    schema_updated = False
    if crop_type:
        clean_crop = crop_type.strip().lower()
        if field:
            field.crop_type = clean_crop
        for k in dev_keys:
            _CUSTOM_DEVICE_OVERRIDES.setdefault(k, {})["crop_type"] = clean_crop
            # Reset manual moisture override when switching crop profile unless explicitly provided
            if min_moisture_pct is None:
                _CUSTOM_DEVICE_OVERRIDES[k].pop("min_moisture_pct", None)
            if target_moisture_pct is None:
                _CUSTOM_DEVICE_OVERRIDES[k].pop("target_moisture_pct", None)
        schema_updated = True
        changes.append(f"crop={clean_crop.capitalize()}")

    if min_moisture_pct is not None:
        val = max(5.0, min(90.0, float(min_moisture_pct)))
        for k in dev_keys:
            _CUSTOM_DEVICE_OVERRIDES.setdefault(k, {})["min_moisture_pct"] = val
        schema_updated = True
        changes.append(f"min_moisture={val:.1f}%")

    if target_moisture_pct is not None:
        val = max(10.0, min(95.0, float(target_moisture_pct)))
        for k in dev_keys:
            _CUSTOM_DEVICE_OVERRIDES.setdefault(k, {})["target_moisture_pct"] = val
        schema_updated = True
        changes.append(f"target_moisture={val:.1f}%")

    if max_pump_runtime_sec is not None:
        val = max(15, min(900, int(max_pump_runtime_sec)))
        for k in dev_keys:
            _CUSTOM_DEVICE_OVERRIDES.setdefault(k, {})["max_pump_runtime_sec"] = val
        schema_updated = True
        changes.append(f"max_runtime={val}s")

    if max_ec_dsm is not None:
        val = max(0.5, min(10.0, float(max_ec_dsm)))
        for k in dev_keys:
            _CUSTOM_DEVICE_OVERRIDES.setdefault(k, {})["max_ec_dsm"] = val
        schema_updated = True
        changes.append(f"max_ec={val:.1f} dS/m")

    if schema_updated:
        for k in dev_keys:
            _SCHEMA_DIRTY[k] = True

    db.commit()
    schema_doc, checksum = build_schema_for_state(device, field)
    return {
        "ok": True,
        "changes": changes,
        "checksum": checksum,
        "schema": schema_doc,
    }


def _extract_token(authorization: Optional[str], x_esp_token: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if x_esp_token:
        return x_esp_token.strip()
    return None


@router.get("/schema")
def get_esp_schema(
    response: Response,
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
    x_esp_token: Optional[str] = Header(default=None, alias="X-ESP-TOKEN"),
    x_esp_checksum: Optional[str] = Header(default=None, alias="X-ESP-CHECKSUM"),
):
    """
    Returns the dynamic JSON schema tailored for the querying ESP32 device.
    Supports HTTP 304 Not Modified when X-ESP-CHECKSUM matches.
    """
    token = _extract_token(authorization, x_esp_token)
    device: Optional[models.Device] = None
    field: Optional[models.Field] = None

    if token:
        device = get_device_by_token(token, db)
    if device is None:
        device, field = resolve_device_for_field(db)
    elif device.field_id:
        field = db.query(models.Field).filter(models.Field.id == device.field_id).first()

    schema_doc, checksum = build_schema_for_state(device, field)

    # Deduplication check: return 304 if already current
    if x_esp_checksum and x_esp_checksum.strip() == checksum:
        response.status_code = status.HTTP_304_NOT_MODIFIED
        return Response(status_code=status.HTTP_304_NOT_MODIFIED)

    return schema_doc


@router.post("/control")
async def control_esp_automation(request: Request, db: Session = Depends(get_db)):
    """Queue pump ON/OFF and/or dynamic crop/threshold changes for ESP32 over Wi-Fi."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    pump_val = body.get("pump")
    if pump_val is None and body.get("command") in ("pump_on", "pump_off"):
        pump_val = body.get("command") == "pump_on"

    return apply_agent_control(
        db,
        field_id=body.get("field_id"),
        device_id=body.get("device_id"),
        pump=pump_val,
        crop_type=body.get("crop_type") or body.get("crop"),
        min_moisture_pct=body.get("min_moisture_pct"),
        target_moisture_pct=body.get("target_moisture_pct"),
        max_pump_runtime_sec=body.get("max_pump_runtime_sec"),
        max_ec_dsm=body.get("max_ec_dsm"),
    )


@router.post("/telemetry")
async def ingest_esp_telemetry(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Direct LAN / Cloud ingestion endpoint for ESP32 Field Nodes.
    Accepts raw JSON telemetry without requiring strict token headers.
    Auto-detects device, updates last_seen, records SensorReading and optional AutomationEvent.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    device_id_str = body.get("device_id") or "esp32-01"

    # Handle remote actuation dispatch from frontend UI or Agent (without creating fake sensor rows)
    if body.get("command") in ("valve_on", "valve_off") or "valve_active" in body:
        desired = body.get("command") == "valve_on" if "command" in body else bool(body.get("valve_active"))
        _PENDING_VALVE_CMD[device_id_str] = desired
        return {
            "ok": True,
            "queued": True,
            "device_id": device_id_str,
            "fertilizer_override": desired,
        }
    if body.get("command") in ("pump_on", "pump_off") or "pump_active" in body:
        desired = body.get("command") == "pump_on" if "command" in body else bool(body.get("pump_active"))
        _PENDING_PUMP_CMD[device_id_str] = desired
        return {
            "ok": True,
            "queued": True,
            "device_id": device_id_str,
            "pump_override": desired,
        }

    dev = db.query(models.Device).filter(models.Device.device_id == device_id_str).first()
    if not dev:
        dev = db.query(models.Device).filter(models.Device.device_id.like("%esp%")).first()

    dev_id = dev.id if dev else 1
    field_id = dev.field_id if (dev and dev.field_id) else 1

    now = datetime.utcnow()
    ec_val = body.get("ec_dsm") if body.get("ec_dsm") is not None else body.get("ec")
    reading = models.SensorReading(
        moisture=body.get("moisture"),
        temperature=body.get("temperature"),
        humidity=body.get("humidity"),
        soil_temperature=body.get("soil_temperature"),
        ph=body.get("ph"),
        ec_dsm=ec_val,
        nitrogen=body.get("nitrogen"),
        phosphorus=body.get("phosphorus"),
        potassium=body.get("potassium"),
        turbidity_ntu=body.get("turbidity_ntu"),
        flow_rate_lpm=body.get("flow_rate_lpm"),
        session_volume_L=body.get("session_volume_L"),
        total_volume_L=body.get("total_volume_L"),
        timestamp=now,
        device_id=dev_id,
        field_id=field_id,
    )
    db.add(reading)
    db.flush()

    if (
        body.get("action") is not None
        or body.get("action_name") is not None
        or body.get("pump")
        or body.get("fertilizer")
    ):
        event = models.AutomationEvent(
            action=body.get("action"),
            action_name=body.get("action_name"),
            pump=bool(body.get("pump")),
            fertilizer=bool(body.get("fertilizer")),
            flow_rate_lpm=body.get("flow_rate_lpm"),
            session_volume_L=body.get("session_volume_L"),
            total_volume_L=body.get("total_volume_L"),
            timestamp=now,
            device_id=dev_id,
            field_id=field_id,
        )
        db.add(event)
        db.flush()

    if dev:
        dev.last_seen = now
    db.commit()

    pending_valve = _PENDING_VALVE_CMD.pop(device_id_str, None)
    pending_pump = _PENDING_PUMP_CMD.pop(device_id_str, None)
    schema_changed = _SCHEMA_DIRTY.pop(device_id_str, False)
    return {
        "ok": True,
        "status": "REAL HARDWARE ONLINE",
        "reading_id": reading.id,
        "device_id": device_id_str,
        "field_id": field_id,
        "pump_override": pending_pump,
        "fertilizer_override": pending_valve,
        "schema_changed": schema_changed,
    }


@router.get("/status")
def get_esp_status(db: Session = Depends(get_db)):
    """Check hardware connectivity state for dashboard badge."""
    dev = db.query(models.Device).filter(models.Device.device_id == "esp32-01").first()
    latest_r = (
        db.query(models.SensorReading)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )
    is_online = False
    age_sec = None
    if latest_r and latest_r.timestamp:
        age_sec = (datetime.utcnow() - latest_r.timestamp).total_seconds()
        is_online = age_sec < 35
    return {
        "device_id": dev.device_id if dev else "esp32-01",
        "online": is_online,
        "age_seconds": round(age_sec, 1) if age_sec is not None else None,
        "last_seen": dev.last_seen if dev else (latest_r.timestamp if latest_r else None),
        "status": "REAL HARDWARE ONLINE" if is_online else "OFFLINE",
    }


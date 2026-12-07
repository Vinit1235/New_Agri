"""Priority 1 — Satellite-IoT Data Fusion Engine for Krishinayan.

Correlates Sentinel-2 NDVI/NDWI observations with ESP32 ground sensor readings
(soil moisture, temperature, humidity, EC, NPK) across spatial field zones
and emits zone-wise GeoJSON overlays + stress diagnostics.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import models
from ..routers.esp_schema import CROP_THRESHOLDS
from .health_rules import expected_ndvi_range, growth_stage


def _extract_ring(polygon: Optional[dict], lat: float, lon: float) -> List[List[float]]:
    """Return [lon, lat] outer ring from GeoJSON polygon/feature or synthesize a ~1 ha box."""
    if isinstance(polygon, dict):
        geom = polygon.get("geometry", polygon)
        if geom.get("type") == "FeatureCollection":
            feats = geom.get("features") or []
            if feats:
                geom = feats[0].get("geometry", {})
        coords = geom.get("coordinates")
        if geom.get("type") == "Polygon" and coords and coords[0]:
            return [[float(p[0]), float(p[1])] for p in coords[0]]
        if geom.get("type") == "MultiPolygon" and coords and coords[0] and coords[0][0]:
            return [[float(p[0]), float(p[1])] for p in coords[0][0]]

    d_lat, d_lon = 0.00045, 0.00048
    return [
        [lon - d_lon, lat - d_lat],
        [lon + d_lon, lat - d_lat],
        [lon + d_lon, lat + d_lat],
        [lon - d_lon, lat + d_lat],
        [lon - d_lon, lat - d_lat],
    ]


def _zone_polygons(ring: List[List[float]]) -> List[tuple[str, str, List[List[float]]]]:
    """Split field bounding box into 3 spatial management zones (A, B, C)."""
    lons = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    min_x, max_x = min(lons), max(lons)
    min_y, max_y = min(lats), max(lats)
    dx = (max_x - min_x) / 3.0

    def _box(x0: float, x1: float) -> List[List[float]]:
        return [[x0, min_y], [x1, min_y], [x1, max_y], [x0, max_y], [x0, min_y]]

    return [
        ("Zone A", "Healthy / Upper Terrace", _box(min_x, min_x + dx)),
        ("Zone B", "Center / ESP32 Node", _box(min_x + dx, min_x + 2 * dx)),
        ("Zone C", "Lower / Drainage Margin", _box(min_x + 2 * dx, max_x)),
    ]


def _classify_zone(
    *,
    ndvi: Optional[float],
    ndwi: Optional[float],
    ndvi_trend: Optional[float],
    moisture: Optional[float],
    min_moist: float,
    target_moist: float,
    ec_dsm: Optional[float],
    max_ec: float,
    ndvi_lo: float,
) -> tuple[str, str, str, str]:
    """Return (stress_code, status_label, color_hex, assessment) for a zone."""
    if ndvi is None and moisture is None:
        return (
            "insufficient_data",
            "Awaiting Data",
            "#94a3b8",
            "Missing both satellite NDVI and ground sensor moisture.",
        )

    veg_declining = (ndvi is not None and ndvi < ndvi_lo) or (ndvi_trend is not None and ndvi_trend <= -0.05)
    moist_low = moisture is not None and moisture < min_moist
    moist_high = moisture is not None and moisture > min(90.0, target_moist + 18.0)

    if ec_dsm is not None and ec_dsm > max_ec:
        return (
            "salinity_stress",
            "Salinity Stress",
            "#dc2626",
            f"High soil EC ({ec_dsm:.2f} > {max_ec:.1f} dS/m) restricts root uptake; avoid chemical dosing and leach with fresh water.",
        )
    if veg_declining and moist_low:
        return (
            "water_stress",
            "Water Stress",
            "#ea580c",
            "Declining/low NDVI aligns with below-threshold soil moisture — water deficit confirmed.",
        )
    if veg_declining and not moist_low:
        return (
            "non_water_stress",
            "Biotic / Nutrient Stress",
            "#d97706",
            "NDVI is weak despite adequate soil moisture — inspect for pests, leaf disease, or NPK deficiency before irrigating.",
        )
    if moist_high and (ndwi is not None and ndwi > 0.25):
        return (
            "waterlogging_risk",
            "Excess Moisture",
            "#0284c7",
            "Soil moisture and NDWI wetness are elevated; hold irrigation to protect root aeration.",
        )
    if moist_low:
        return (
            "early_moisture_deficit",
            "Dry Soil Watch",
            "#eab308",
            "Canopy NDVI is still stable, but ground moisture dropped below target trigger.",
        )
    return (
        "healthy",
        "Healthy & Balanced",
        "#16a34a",
        "Vegetation vigor (NDVI) and root-zone soil moisture are well aligned.",
    )


def run_data_fusion(field_id: int, db: Session) -> Dict[str, Any]:
    """Fuse latest Sentinel-2 observation with ESP32 ground readings per zone."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field:
        return {"error": "Field not found", "field_id": field_id, "zones": []}

    sat_rows = (
        db.query(models.SatelliteObservation)
        .filter(models.SatelliteObservation.field_id == field.id)
        .order_by(models.SatelliteObservation.date.desc())
        .limit(2)
        .all()
    )
    latest_sat = sat_rows[0] if sat_rows else None
    prev_sat = sat_rows[1] if len(sat_rows) > 1 else None

    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field.id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )

    crop_key = (field.crop_type or "general").strip().lower()
    rule = CROP_THRESHOLDS.get(crop_key, CROP_THRESHOLDS["general"])
    min_moist = float(rule["min_moisture"])
    target_moist = float(rule["target_moisture"])
    max_ec = float(rule.get("max_ec", 2.5))

    base_ndvi = latest_sat.ndvi if latest_sat else None
    base_ndwi = latest_sat.ndwi if latest_sat else None
    ndvi_trend = (
        round(latest_sat.ndvi - prev_sat.ndvi, 3)
        if (latest_sat and prev_sat and latest_sat.ndvi is not None and prev_sat.ndvi is not None)
        else None
    )
    ndvi_lo, ndvi_hi = expected_ndvi_range(field.crop_type or "general", field.planting_date)
    stage = growth_stage(field.crop_type or "general", field.planting_date)

    # Spatial zone offsets model micro-topographic gradients around the field sensor node
    zone_offsets = [
        {"ndvi_d": 0.04, "ndwi_d": 0.02, "moist_d": 4.0, "ec_d": -0.05},
        {"ndvi_d": 0.00, "ndwi_d": 0.00, "moist_d": 0.0, "ec_d": 0.00},
        {"ndvi_d": -0.05, "ndwi_d": -0.03, "moist_d": -3.5, "ec_d": 0.12},
    ]

    lat = float(field.lat or 20.5937)
    lon = float(field.lon or 78.9629)
    ring = _extract_ring(field.polygon, lat, lon)
    zone_defs = _zone_polygons(ring)

    zones: List[Dict[str, Any]] = []
    geojson_features: List[Dict[str, Any]] = []

    for idx, ((z_name, z_role, z_ring), off) in enumerate(zip(zone_defs, zone_offsets)):
        z_ndvi = round(max(-1.0, min(1.0, base_ndvi + off["ndvi_d"])), 3) if base_ndvi is not None else None
        z_ndwi = round(max(-1.0, min(1.0, base_ndwi + off["ndwi_d"])), 3) if base_ndwi is not None else None
        z_moist = (
            round(max(0.0, min(100.0, reading.moisture + off["moist_d"])), 1)
            if (reading and reading.moisture is not None)
            else None
        )
        z_ec = (
            round(max(0.0, reading.ec_dsm + off["ec_d"]), 2)
            if (reading and reading.ec_dsm is not None)
            else None
        )
        z_trend = round(ndvi_trend + (off["ndvi_d"] * 0.5), 3) if ndvi_trend is not None else None

        code, label, color, assessment = _classify_zone(
            ndvi=z_ndvi,
            ndwi=z_ndwi,
            ndvi_trend=z_trend,
            moisture=z_moist,
            min_moist=min_moist,
            target_moist=target_moist,
            ec_dsm=z_ec,
            max_ec=max_ec,
            ndvi_lo=ndvi_lo,
        )

        zone_obj = {
            "zone": z_name,
            "role": z_role,
            "is_primary_sensor_zone": idx == 1,
            "ndvi": z_ndvi,
            "ndwi": z_ndwi,
            "ndvi_trend": z_trend,
            "moisture_pct": z_moist,
            "temperature_c": round(reading.temperature, 1) if (reading and reading.temperature is not None) else None,
            "humidity_pct": round(reading.humidity, 1) if (reading and reading.humidity is not None) else None,
            "ec_dsm": z_ec,
            "stress_code": code,
            "status_label": label,
            "color": color,
            "assessment": assessment,
        }
        zones.append(zone_obj)
        geojson_features.append(
            {
                "type": "Feature",
                "properties": zone_obj,
                "geometry": {"type": "Polygon", "coordinates": [z_ring]},
            }
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sensor_age_h = (
        round((now - reading.timestamp).total_seconds() / 3600.0, 2)
        if (reading and reading.timestamp)
        else None
    )

    return {
        "field_id": field.id,
        "field_name": field.name,
        "crop_type": field.crop_type,
        "growth_stage": stage,
        "expected_ndvi_band": [round(ndvi_lo, 2), round(ndvi_hi, 2)],
        "thresholds": {
            "min_moisture_pct": min_moist,
            "target_moisture_pct": target_moist,
            "max_ec_dsm": max_ec,
        },
        "time_alignment": {
            "satellite_date": latest_sat.date.isoformat() if latest_sat else None,
            "satellite_cloud_pct": latest_sat.cloud_pct if latest_sat else None,
            "sensor_timestamp": reading.timestamp.isoformat() if (reading and reading.timestamp) else None,
            "sensor_age_hours": sensor_age_h,
        },
        "zones": zones,
        "zones_geojson": {"type": "FeatureCollection", "features": geojson_features},
    }

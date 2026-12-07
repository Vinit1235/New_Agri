"""Priority 4 — Historical Crop Health & Temporal Anomaly Detection.

Tracks historical NDVI, NDWI, soil moisture, temperature, and EC trajectories
from the database (SQLite/PostgreSQL) and flags unusual drops, reversals, or
stress anomalies per field/zone.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from .. import models
from ..routers.esp_schema import CROP_THRESHOLDS


def detect_historical_anomalies(
    field_id: int,
    db: Session,
    *,
    days: int = 60,
) -> Dict[str, Any]:
    """Analyze temporal NDVI/NDWI and IoT sensor time series to detect anomalies."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field:
        return {"error": "Field not found", "field_id": field_id, "anomalies": []}

    cutoff_dt = datetime.utcnow() - timedelta(days=days)
    sat_rows = (
        db.query(models.SatelliteObservation)
        .filter(models.SatelliteObservation.field_id == field.id)
        .order_by(models.SatelliteObservation.date.asc())
        .limit(30)
        .all()
    )
    sensor_rows = (
        db.query(models.SensorReading)
        .filter(
            models.SensorReading.field_id == field.id,
            models.SensorReading.timestamp >= cutoff_dt,
        )
        .order_by(models.SensorReading.timestamp.asc())
        .limit(200)
        .all()
    )

    anomalies: List[Dict[str, Any]] = []
    crop_key = (field.crop_type or "general").strip().lower()
    rule = CROP_THRESHOLDS.get(crop_key, CROP_THRESHOLDS["general"])
    max_ec = float(rule.get("max_ec", 2.5))

    # 1. Satellite NDVI / NDWI temporal checks
    ndvi_vals = [float(s.ndvi) for s in sat_rows if s.ndvi is not None]
    ndwi_vals = [float(s.ndwi) for s in sat_rows if s.ndwi is not None]
    moist_vals = [float(r.moisture) for r in sensor_rows if r.moisture is not None]
    temp_vals = [float(r.temperature) for r in sensor_rows if r.temperature is not None]

    sat_dropping = False
    if len(ndvi_vals) >= 2:
        latest_ndvi = ndvi_vals[-1]
        prev_ndvi = ndvi_vals[-2]
        delta = latest_ndvi - prev_ndvi
        if len(ndvi_vals) >= 3 and ndvi_vals[-2] > ndvi_vals[-3] and delta <= -0.06:
            sat_dropping = True
            anomalies.append(
                {
                    "type": "ndvi_trend_reversal",
                    "severity": "high",
                    "zone": "Zone B / Whole Field",
                    "title": "Vegetation health reversal detected",
                    "evidence": f"NDVI previously rose ({ndvi_vals[-3]:.2f} → {prev_ndvi:.2f}) then dropped to {latest_ndvi:.2f} ({delta:+.2f}).",
                    "detected_at": sat_rows[-1].date.isoformat(),
                }
            )
        elif delta <= -0.08:
            sat_dropping = True
            anomalies.append(
                {
                    "type": "ndvi_sudden_drop",
                    "severity": "moderate",
                    "zone": "Zone B / Zone C",
                    "title": "Sharp NDVI vegetation drop",
                    "evidence": f"Latest NDVI ({latest_ndvi:.2f}) fell {abs(delta):.2f} vs prior observation ({prev_ndvi:.2f}).",
                    "detected_at": sat_rows[-1].date.isoformat(),
                }
            )

    # 2. Soil moisture rapid drop & joint satellite-moisture anomaly
    if len(moist_vals) >= 3:
        m_latest = moist_vals[-1]
        m_baseline = statistics.mean(moist_vals[:-1])
        m_drop = m_latest - m_baseline
        if sat_dropping and m_drop <= -5.0:
            anomalies.append(
                {
                    "type": "joint_crop_moisture_stress",
                    "severity": "high",
                    "zone": "Zone B / Zone C",
                    "title": "Combined NDVI + soil moisture decline",
                    "evidence": f"NDVI dropped alongside soil moisture falling {abs(m_drop):.1f}% below recent mean ({m_baseline:.1f}% → {m_latest:.1f}%).",
                    "detected_at": sensor_rows[-1].timestamp.isoformat(),
                }
            )
        elif m_drop <= -12.0:
            anomalies.append(
                {
                    "type": "moisture_rapid_depletion",
                    "severity": "moderate",
                    "zone": "Zone B",
                    "title": "Rapid root-zone moisture depletion",
                    "evidence": f"Soil moisture dropped to {m_latest:.1f}% vs recent mean {m_baseline:.1f}%.",
                    "detected_at": sensor_rows[-1].timestamp.isoformat(),
                }
            )

    # 3. Temperature heat spike & EC salinity spike
    if len(temp_vals) >= 3:
        t_latest = temp_vals[-1]
        t_mean = statistics.mean(temp_vals[:-1])
        if t_latest >= 38.0 or (t_latest - t_mean >= 6.0):
            anomalies.append(
                {
                    "type": "thermal_stress_spike",
                    "severity": "moderate",
                    "zone": "All Zones",
                    "title": "Abnormal ambient temperature spike",
                    "evidence": f"Temperature jumped to {t_latest:.1f}°C (baseline {t_mean:.1f}°C).",
                    "detected_at": sensor_rows[-1].timestamp.isoformat(),
                }
            )

    ec_vals = [(r.timestamp, float(r.ec_dsm)) for r in sensor_rows if r.ec_dsm is not None]
    if ec_vals and ec_vals[-1][1] > max_ec:
        anomalies.append(
            {
                "type": "salinity_threshold_breach",
                "severity": "high",
                "zone": "Zone B / Zone C",
                "title": "Soil EC salinity exceeded crop safe ceiling",
                "evidence": f"EC reached {ec_vals[-1][1]:.2f} dS/m (safe limit <= {max_ec:.1f} dS/m).",
                "detected_at": ec_vals[-1][0].isoformat(),
            }
        )

    return {
        "field_id": field.id,
        "field_name": field.name,
        "window_days": days,
        "anomaly_count": len(anomalies),
        "overall_status": "anomaly_detected" if anomalies else "stable",
        "anomalies": anomalies,
        "history": {
            "satellite_points": [
                {
                    "date": s.date.isoformat(),
                    "ndvi": round(s.ndvi, 3) if s.ndvi is not None else None,
                    "ndwi": round(s.ndwi, 3) if s.ndwi is not None else None,
                    "cloud_pct": s.cloud_pct,
                }
                for s in sat_rows
            ],
            "sensor_points": [
                {
                    "timestamp": r.timestamp.isoformat(),
                    "moisture": round(r.moisture, 1) if r.moisture is not None else None,
                    "temperature": round(r.temperature, 1) if r.temperature is not None else None,
                    "ec_dsm": round(r.ec_dsm, 2) if r.ec_dsm is not None else None,
                }
                for r in sensor_rows[-40:]
            ],
        },
        "summary_stats": {
            "satellite_observations": len(sat_rows),
            "sensor_observations": len(sensor_rows),
            "mean_ndvi": round(statistics.mean(ndvi_vals), 3) if ndvi_vals else None,
            "mean_ndwi": round(statistics.mean(ndwi_vals), 3) if ndwi_vals else None,
            "mean_moisture": round(statistics.mean(moist_vals), 1) if moist_vals else None,
        },
    }

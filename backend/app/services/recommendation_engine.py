"""Priority 2 — Explainable AI Recommendation Engine for Krishinayan.

Every agricultural recommendation exposes concrete field evidence, explicit
confidence scoring, missing-data warnings, and bilingual (English + Hindi)
explanations optionally enriched by the 3-key Gemini pool.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import models
from . import gemini_pool
from .data_fusion_engine import run_data_fusion
from .weather import get_forecast


async def generate_explainable_recommendation(
    field_id: int,
    db: Session,
    *,
    use_gemini: bool = False,
) -> Dict[str, Any]:
    """Produce evidence-backed recommendations from fused satellite, IoT, and weather data."""
    fusion = run_data_fusion(field_id, db)
    if fusion.get("error"):
        return fusion

    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    reading = (
        db.query(models.SensorReading)
        .filter(models.SensorReading.field_id == field_id)
        .order_by(models.SensorReading.timestamp.desc())
        .first()
    )
    lat = float((field.lat if field and field.lat is not None else 20.5937))
    lon = float((field.lon if field and field.lon is not None else 78.9629))
    weather = await get_forecast(lat, lon)
    forecast = weather.get("forecast", [])
    rain_72h = round(sum(float(d.get("precipitation_mm", 0) or 0) for d in forecast[:3]), 1)

    zones = fusion["zones"]
    primary_zone = next((z for z in zones if z.get("is_primary_sensor_zone")), zones[0] if zones else {})
    stressed_zones = [z for z in zones if z["stress_code"] not in ("healthy", "insufficient_data")]

    min_m = fusion["thresholds"]["min_moisture_pct"]
    max_ec = fusion["thresholds"]["max_ec_dsm"]
    ndvi_lo = fusion["expected_ndvi_band"][0]

    missing_warnings: List[str] = []
    if fusion["time_alignment"]["satellite_date"] is None:
        missing_warnings.append("No Sentinel-2 satellite observation stored yet — canopy NDVI check skipped.")
    if not reading or reading.moisture is None:
        missing_warnings.append("No recent ESP32 soil moisture telemetry available.")
    if not reading or reading.temperature is None or reading.humidity is None:
        missing_warnings.append("DHT11 air temperature/humidity missing (check GPIO 4 wiring).")
    if not reading or reading.nitrogen is None:
        missing_warnings.append("RS485 7-in-1 NPK/pH/EC probe readings absent.")
    if forecast and forecast[0].get("source") == "fallback":
        missing_warnings.append("Live Open-Meteo unreachable — rainfall forecast uses deterministic baseline.")

    # Structured evidence list
    evidence: List[Dict[str, str]] = []
    moist = reading.moisture if (reading and reading.moisture is not None) else None
    if moist is not None:
        evidence.append(
            {
                "signal": "Soil Moisture (ESP32)",
                "observed": f"{moist:.1f}%",
                "threshold": f"Min {min_m:.0f}%",
                "status": "Below threshold" if moist < min_m else "Adequate",
            }
        )
    sat_ndvi = primary_zone.get("ndvi")
    sat_trend = primary_zone.get("ndvi_trend")
    if sat_ndvi is not None:
        t_lbl = f"{sat_trend:+.3f}" if sat_trend is not None else "N/A"
        evidence.append(
            {
                "signal": "Sentinel-2 NDVI",
                "observed": f"{sat_ndvi:.2f} (trend {t_lbl})",
                "threshold": f"Expected >= {ndvi_lo:.2f}",
                "status": "Declining / low" if (sat_ndvi < ndvi_lo or (sat_trend is not None and sat_trend <= -0.05)) else "Normal",
            }
        )
    evidence.append(
        {
            "signal": "72h Rainfall Forecast",
            "observed": f"{rain_72h:.1f} mm",
            "threshold": "< 8.0 mm = dry window",
            "status": "Rain expected" if rain_72h >= 8.0 else "Low rainfall",
        }
    )
    if reading and reading.ec_dsm is not None:
        evidence.append(
            {
                "signal": "Soil Salinity (EC)",
                "observed": f"{reading.ec_dsm:.2f} dS/m",
                "threshold": f"<= {max_ec:.1f} dS/m",
                "status": "High salinity" if reading.ec_dsm > max_ec else "Safe",
            }
        )

    # Rule-based core decision (never delegated to LLM guessing)
    focus_zone = stressed_zones[0]["zone"] if stressed_zones else "All Zones"
    if reading and reading.ec_dsm is not None and reading.ec_dsm > max_ec:
        headline = f"Salinity stress detected in {focus_zone}."
        action_text = "Hold chemical fertilizer injection and flush root zone with fresh water."
        action_hi = f"{focus_zone} में मिट्टी की लवणता (EC {reading.ec_dsm:.2f} dS/m) अधिक है। खाद रोकें और साफ पानी से सिंचाई करें।"
    elif moist is not None and moist < min_m and rain_72h >= 8.0:
        headline = f"Dry soil in {focus_zone}, but {rain_72h:.1f} mm rainfall forecast soon."
        action_text = "Delay full pump irrigation and reassess after expected rainfall."
        action_hi = f"{focus_zone} में नमी कम ({moist:.1f}%) है, पर 72 घंटों में {rain_72h:.1f} मिमी बारिश का अनुमान है। अभी सिंचाई टालें।"
    elif any(z["stress_code"] == "water_stress" for z in zones) or (moist is not None and moist < min_m):
        headline = f"Water stress detected in {focus_zone}."
        action_text = "Inspect the zone and run scheduled drip irrigation (confirm pump before start)."
        action_hi = f"{focus_zone} में पानी की कमी के संकेत हैं (नमी {moist if moist is not None else '--'}%)। ड्रिप सिंचाई चालू करने से पहले जांच करें।"
    elif any(z["stress_code"] == "non_water_stress" for z in zones):
        headline = f"Non-water vegetation stress detected in {focus_zone}."
        action_text = "Moisture is sufficient — inspect leaves for pests/disease or test soil NPK."
        action_hi = f"{focus_zone} में नमी ठीक है लेकिन फसल (NDVI) कमजोर दिख रही है। कीट/रोग या NPK की कमी की जांच करें।"
    else:
        headline = "Field conditions are currently balanced across monitored zones."
        action_text = "Continue scheduled monitoring; no immediate intervention needed."
        action_hi = "सभी क्षेत्रों में फसल और मिट्टी की नमी संतुलित है। नियमित निगरानी जारी रखें।"

    # Confidence scoring from actual sensor & satellite coverage
    signals_present = sum(
        [
            fusion["time_alignment"]["satellite_date"] is not None,
            moist is not None,
            reading is not None and reading.temperature is not None,
            reading is not None and reading.nitrogen is not None,
            not (forecast and forecast[0].get("source") == "fallback"),
        ]
    )
    conf_score = round(0.25 + 0.15 * signals_present, 2)
    conf_label = "High" if conf_score >= 0.8 else ("Moderate" if conf_score >= 0.55 else "Low")

    gemini_slot: Optional[str] = None
    if use_gemini and gemini_pool.get_key_queue():
        prompt = (
            "Rewrite this verified farm evidence concisely in 2 sentences (first English, then Hindi) "
            "WITHOUT inventing any new numbers:\n"
            f"Headline: {headline}\nAction: {action_text}\nEvidence: {evidence}\nConfidence: {conf_label}"
        )
        try:
            g_text, gemini_slot = gemini_pool.generate_with_failover(contents=prompt, model="gemini-2.0-flash")
            if g_text:
                action_text = g_text
        except Exception:
            gemini_slot = None

    return {
        "field_id": fusion["field_id"],
        "field_name": fusion["field_name"],
        "crop_type": fusion["crop_type"],
        "headline": headline,
        "recommendation": action_text,
        "explanation_hi": action_hi,
        "confidence": conf_label,
        "confidence_score": conf_score,
        "evidence": evidence,
        "missing_data_warnings": missing_warnings,
        "stressed_zones": [z["zone"] for z in stressed_zones],
        "gemini_slot_used": gemini_slot,
    }

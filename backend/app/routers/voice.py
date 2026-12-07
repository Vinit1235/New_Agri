"""/api/voice — Gemini-powered voice assistant for farmers.

Handles voice queries in Hindi, Marathi, Tamil, and English.
Responds with soil context-aware answers using live farm data.
Includes rate limiting and automatic failover to backup API key.
"""
from __future__ import annotations

from datetime import datetime
import re
import time
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AgentMemory, AutomationEvent, DiseaseDiagnosis, Field, IrrigationSchedule, SensorReading
from ..auth import get_current_user_optional
from ..schemas import AgentMemoryCreate, AgentMemoryOut, OkResponse
from ..services import gemini_pool, soil_model
from ..services.anomaly_detection import detect_historical_anomalies
from ..services.data_fusion_engine import run_data_fusion
from ..services.irrigation_decision_engine import evaluate_irrigation_decision, record_and_confirm_irrigation
from .esp_schema import CROP_THRESHOLDS, apply_agent_control, build_schema_for_state, resolve_device_for_field

router = APIRouter(prefix="/api/voice", tags=["voice"])

# Rate limiting: {ip: [(timestamp, count), ...]}
_rate_limiter: dict[str, list[float]] = {}
MAX_REQUESTS_PER_MINUTE = 15
MAX_REQUESTS_PER_HOUR = 80


class ChatRequest(BaseModel):
    """Voice chat request with text and optional sensor overrides."""
    text: str
    field_id: Optional[int] = None
    # Optional manual overrides for demo (if no DB data available)
    moisture: Optional[float] = None
    humidity: Optional[float] = None
    temperature: Optional[float] = None
    soil_temperature: Optional[float] = None
    ph: Optional[float] = None
    ec_dsm: Optional[float] = None
    nitrogen: Optional[float] = None
    phosphorus: Optional[float] = None
    potassium: Optional[float] = None
    last_action: Optional[str] = None
    language: Optional[str] = None
    
    @field_validator("text")
    @classmethod
    def validate_text_length(cls, v: str) -> str:
        """Limit input text to 500 characters to prevent abuse."""
        v = v.strip() if v else ""
        if len(v) == 0:
            raise ValueError("Question cannot be empty")
        if len(v) > 500:
            raise ValueError("Question too long - maximum 500 characters allowed")
        return v


class ChatResponse(BaseModel):
    """Voice/Text agent response including executed Wi-Fi automation actions."""
    answer: str
    context_used: dict
    actions_taken: list[dict[str, Any]] = []
    api_key_used: Optional[str] = None  # "primary", "backup", or "local_agent"
    rate_limit_remaining: Optional[int] = None


def check_rate_limit(ip: str) -> tuple[bool, int]:
    """
    Check if IP is within rate limits.
    Returns (is_allowed, remaining_requests).
    """
    now = time.time()
    
    # Clean old entries
    if ip in _rate_limiter:
        _rate_limiter[ip] = [t for t in _rate_limiter[ip] if now - t < 3600]  # Keep last hour
    else:
        _rate_limiter[ip] = []
    
    # Check per-minute limit
    recent_minute = [t for t in _rate_limiter[ip] if now - t < 60]
    if len(recent_minute) >= MAX_REQUESTS_PER_MINUTE:
        return False, 0
    
    # Check per-hour limit
    if len(_rate_limiter[ip]) >= MAX_REQUESTS_PER_HOUR:
        return False, 0
    
    # Add current request
    _rate_limiter[ip].append(now)
    
    remaining = MAX_REQUESTS_PER_HOUR - len(_rate_limiter[ip])
    return True, remaining


@router.get("/status")
def voice_agent_status():
    """Return Gemini 3-key failover queue readiness and active slot."""
    return gemini_pool.pool_status()


@router.get("/memories/{field_id}", response_model=List[AgentMemoryOut])
def list_agent_memories(field_id: int, db: Session = Depends(get_db)):
    """List persistent farmer notes saved by the voice/text agent."""
    return (
        db.query(AgentMemory)
        .filter(AgentMemory.field_id == field_id)
        .order_by(AgentMemory.created_at.desc())
        .limit(40)
        .all()
    )


@router.post("/memories/{field_id}", response_model=AgentMemoryOut)
def add_agent_memory(field_id: int, body: AgentMemoryCreate, db: Session = Depends(get_db)):
    """Persist a farm memory fact."""
    m = AgentMemory(field_id=field_id, category=body.category, fact_text=body.fact_text.strip(), created_at=datetime.utcnow())
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.delete("/memories/{field_id}/{memory_id}", response_model=OkResponse)
def delete_agent_memory(field_id: int, memory_id: int, db: Session = Depends(get_db)):
    m = db.query(AgentMemory).filter(AgentMemory.id == memory_id, AgentMemory.field_id == field_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Memory not found")
    db.delete(m)
    db.commit()
    return OkResponse(ok=True, message="Deleted")


def truncate_answer(text: str, max_words: int = 100) -> str:
    """
    Truncate answer to maximum word count to save API costs.
    Preserves sentence boundaries when possible.
    """
    words = text.split()
    if len(words) <= max_words:
        return text
    
    # Try to end at a sentence
    truncated = " ".join(words[:max_words])
    
    # Find last sentence-ending punctuation
    for punct in ['.', '।', '?', '!']:
        last_idx = truncated.rfind(punct)
        if last_idx > len(truncated) * 0.7:  # If we found one in last 30%
            return truncated[:last_idx + 1]
    
    # No good sentence boundary, just cut at word limit
    return truncated + "..."


def get_latest_reading(field_id: int, db: Session) -> Optional[SensorReading]:
    """Get the most recent sensor reading for a field."""
    return (
        db.query(SensorReading)
        .filter(SensorReading.field_id == field_id)
        .order_by(SensorReading.timestamp.desc())
        .first()
    )


def get_field_name(field_id: int, db: Session) -> str:
    """Get field name or return 'Unknown Field'."""
    field = db.query(Field).filter(Field.id == field_id).first()
    return field.name if field else "Unknown Field"


def _parse_hhmm(low: str) -> Optional[str]:
    """Extract 24-hour HH:MM from natural time expressions like '6:30 pm', '06:30', 'at 7 am'."""
    for m in re.finditer(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", low):
        hr = int(m.group(1))
        mn = int(m.group(2) or 0)
        ampm = (m.group(3) or "").lower()
        if mn >= 60 or hr > 24:
            continue
        if m.group(2) is None and not ampm and not re.search(rf"(?:at|@|बजे)\s*{m.group(1)}\b", low):
            continue
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr < 24:
            return f"{hr:02d}:{mn:02d}"
    return None


def _parse_and_execute_agent_actions(text: str, db: Session, field_id: Optional[int]) -> list[dict[str, Any]]:
    """Execute Wi-Fi pump control, schema edits, irrigation schedule CRUD, and farm memory actions."""
    low = text.lower()
    actions: list[dict[str, Any]] = []
    fid = field_id or 1

    # 1. Irrigation Schedule CRUD over Voice/Text
    is_schedule_cmd = any(w in low for w in ("schedule", "timer", "slot", "alarm", "सिंचाई समय", "वेळापत्रक"))
    if is_schedule_cmd:
        if any(w in low for w in ("delete", "remove", "clear", "cancel", "हटाओ", "रद्द")):
            rows = db.query(IrrigationSchedule).filter(IrrigationSchedule.field_id == fid).order_by(IrrigationSchedule.id.desc()).all()
            if rows:
                target = next((r for r in rows if r.name.lower() in low), rows[0])
                name_del = target.name
                db.delete(target)
                db.commit()
                actions.append({"tool": "manage_irrigation_schedule", "status": "deleted", "detail": f"Deleted schedule '{name_del}'"})
        elif any(w in low for w in ("pause", "disable", "mute", "रोको", "बंद")):
            rows = db.query(IrrigationSchedule).filter(IrrigationSchedule.field_id == fid).order_by(IrrigationSchedule.id.desc()).all()
            if rows:
                target = next((r for r in rows if r.name.lower() in low), rows[0])
                target.enabled = False
                db.commit()
                actions.append({"tool": "manage_irrigation_schedule", "status": "paused", "detail": f"Paused schedule '{target.name}' ({target.time_hhmm})"})
        elif any(w in low for w in ("resume", "enable", "activate", "शुरू", "सुरू")):
            rows = db.query(IrrigationSchedule).filter(IrrigationSchedule.field_id == fid).order_by(IrrigationSchedule.id.desc()).all()
            if rows:
                target = next((r for r in rows if r.name.lower() in low), rows[0])
                target.enabled = True
                db.commit()
                actions.append({"tool": "manage_irrigation_schedule", "status": "enabled", "detail": f"Enabled schedule '{target.name}' ({target.time_hhmm})"})
        elif any(w in low for w in ("create", "add", "set", "update", "change", "reschedule", "make", "new", "लगाओ", "सेट")) or _parse_hhmm(low) is not None:
            hhmm = _parse_hhmm(low) or "06:30"
            dur_sec = 120
            m_min_d = re.search(r"(\d+)\s*(?:min|minute|minutes|मिनट)", low)
            m_sec_d = re.search(r"(\d+)\s*(?:sec|second|seconds|सेकंड)", low)
            if m_min_d:
                dur_sec = max(15, min(600, int(m_min_d.group(1)) * 60))
            elif m_sec_d:
                dur_sec = max(15, min(600, int(m_sec_d.group(1))))

            days = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
            found_days = [d for d in days if d.lower() in low]
            if found_days:
                days = found_days
            elif "weekday" in low:
                days = ["MON", "TUE", "WED", "THU", "FRI"]
            elif "weekend" in low:
                days = ["SAT", "SUN"]

            label = "Morning Drip" if int(hhmm[:2]) < 12 else ("Afternoon Drip" if int(hhmm[:2]) < 17 else "Evening Drip")
            existing = (
                db.query(IrrigationSchedule)
                .filter(IrrigationSchedule.field_id == fid)
                .order_by(IrrigationSchedule.id.desc())
                .first()
            )
            if existing and any(w in low for w in ("update", "change", "reschedule")):
                existing.time_hhmm = hhmm
                existing.duration_sec = dur_sec
                existing.days_of_week = days
                existing.enabled = True
                db.commit()
                actions.append({"tool": "manage_irrigation_schedule", "status": "updated", "detail": f"Updated '{existing.name}' to {hhmm} for {dur_sec}s"})
            else:
                sched = IrrigationSchedule(
                    field_id=fid,
                    name=label,
                    time_hhmm=hhmm,
                    duration_sec=dur_sec,
                    days_of_week=days,
                    enabled=True,
                    weather_guard=True,
                    created_by="voice_agent",
                    created_at=datetime.utcnow(),
                )
                db.add(sched)
                db.commit()
                actions.append({"tool": "manage_irrigation_schedule", "status": "created", "detail": f"Scheduled '{label}' at {hhmm} for {dur_sec}s"})

    # 2. Persistent Farmer Memory
    m_mem = re.match(r"^(?:remember(?:\s+that)?|note(?:\s+that)?|save\s+note|याद रखो)[:\s]+(.+)", text.strip(), re.IGNORECASE)
    if m_mem:
        fact = m_mem.group(1).strip()
        db.add(AgentMemory(field_id=fid, category="observation", fact_text=fact, created_at=datetime.utcnow()))
        db.commit()
        actions.append({"tool": "save_or_recall_farm_memory", "status": "saved", "detail": f"Saved memory: {fact}"})

    # 3. Farmer Irrigation Confirmation via Voice
    if re.search(r"\bconfirm\s+irrigation\b|\bapprove\s+watering\b|सिंचाई\s*मंजूर", low):
        res = record_and_confirm_irrigation(db, field_id=fid, confirm=True, duration_sec=120)
        actions.append({"tool": "confirm_pending_irrigation", "status": "queued_for_esp32_wifi", "detail": f"Confirmed 120s drip (GPIO 23, event #{res.get('event_id')})"})

    # 4. Direct Pump ON/OFF + Crop + Threshold Overrides over Wi-Fi
    pump_cmd: Optional[bool] = None
    if re.search(r"\b(turn|switch)?\s*(water\s*)?(pump|motor|relay|irrigation)\s*(on|start)\b|\b(start|enable)\s+(the\s+)?(water\s*)?(pump|motor|irrigation)\b|पंप\s*(चालू|शुरू)|मोटर\s*(चालू|शुरू|सुरू)|पानी\s*चालू|பம்ப்\s*ஆன்", low):
        pump_cmd = True
    elif re.search(r"\b(turn|switch)?\s*(water\s*)?(pump|motor|relay|irrigation)\s*(off|stop)\b|\b(stop|disable)\s+(the\s+)?(water\s*)?(pump|motor|irrigation)\b|पंप\s*बंद|मोटर\s*बंद|पानी\s*बंद|பம்ப்\s*ஆஃப்", low):
        pump_cmd = False

    crop_cmd: Optional[str] = None
    if any(w in low for w in ("crop", "plant", "switch", "change", "set", "grow", "फसल", "पीक", "பயிர்")):
        for candidate in CROP_THRESHOLDS:
            if candidate != "general" and re.search(rf"\b{re.escape(candidate)}\b", low):
                crop_cmd = "rice" if candidate == "paddy" else candidate
                break

    min_m: Optional[float] = None
    target_m: Optional[float] = None
    max_run: Optional[int] = None
    max_ec: Optional[float] = None

    m_min = re.search(r"(?:min(?:imum)?\s*moisture|moisture\s*min)\s*(?:to|=|:)?\s*(\d+(?:\.\d+)?)", low)
    if m_min:
        min_m = float(m_min.group(1))
    m_tgt = re.search(r"(?:target\s*moisture|max(?:imum)?\s*moisture|moisture\s*target)\s*(?:to|=|:)?\s*(\d+(?:\.\d+)?)", low)
    if m_tgt:
        target_m = float(m_tgt.group(1))
    m_run = re.search(r"(?:max(?:imum)?\s*(?:pump\s*)?run(?:time)?|runtime)\s*(?:to|=|:)?\s*(\d+)", low)
    if m_run:
        max_run = int(m_run.group(1))
    m_ec = re.search(r"(?:max(?:imum)?\s*ec|salinity\s*limit)\s*(?:to|=|:)?\s*(\d+(?:\.\d+)?)", low)
    if m_ec:
        max_ec = float(m_ec.group(1))

    if any(v is not None for v in (pump_cmd, crop_cmd, min_m, target_m, max_run, max_ec)):
        res = apply_agent_control(
            db,
            field_id=fid,
            pump=pump_cmd,
            crop_type=crop_cmd,
            min_moisture_pct=min_m,
            target_moisture_pct=target_m,
            max_pump_runtime_sec=max_run,
            max_ec_dsm=max_ec,
        )
        for ch in res.get("changes", []):
            tool_nm = "control_pump_relay" if ch.startswith("pump=") else "switch_crop_and_thresholds"
            actions.append({"tool": tool_nm, "status": "queued_for_esp32_wifi", "detail": ch, "checksum": res.get("checksum")})

    return actions


def _build_local_agent_summary(context: dict, actions_taken: list[dict[str, Any]], query_text: str, language: Optional[str]) -> str:
    """Build deterministic multilingual summary when Gemini API key is unavailable or fails."""
    is_tamil = (language and language.lower().startswith("ta")) or any(0x0B80 <= ord(c) <= 0x0BFF for c in query_text)
    is_marathi = language and language.lower().startswith("mr")
    is_devanagari = any(0x0900 <= ord(c) <= 0x097F for c in query_text)

    act_str = "; ".join(a["detail"] for a in actions_taken) if actions_taken else ""
    npk_str = ""
    if context.get("nitrogen") is not None:
        npk_str = f" NPK={context['nitrogen']}/{context.get('phosphorus')}/{context.get('potassium')} mg/kg"
    ml_str = ""
    if context.get("ml_fertilizer"):
        ml_str = f" ML Recommender: {context['ml_fertilizer']}."

    if act_str:
        if is_devanagari or is_marathi:
            return f"Wi-Fi नियंत्रण अपडेट भेजा गया: {act_str}। मिट्टी की नमी {context.get('moisture', 0)}% ({context.get('active_crop', 'Tomato')})।{ml_str}"
        if is_tamil:
            return f"Wi-Fi கட்டளை அனுப்பப்பட்டது: {act_str}. மண் ஈரப்பதம் {context.get('moisture', 0)}%.{ml_str}"
        return f"Updated ESP32 over Wi-Fi: {act_str}. Current moisture {context.get('moisture', 0)}% ({context.get('active_crop', 'Tomato')}).{ml_str}"

    if is_tamil:
        return f"வயல் {context.get('field_name', 'Farm')}: ஈரப்பதம் {context.get('moisture', 0)}%, வெப்பநிலை {context.get('temperature', 0)}°C.{npk_str}{ml_str}"
    if is_marathi:
        return f"शेत {context.get('field_name', 'Farm')}: ओलावा {context.get('moisture', 0)}%, तापमान {context.get('temperature', 0)}°C.{npk_str}{ml_str}"
    if is_devanagari:
        return f"खेत {context.get('field_name', 'Farm')}: नमी {context.get('moisture', 0)}%, तापमान {context.get('temperature', 0)}°C.{npk_str}{ml_str}"
    return (
        f"{context.get('field_name', 'Farm')} ({context.get('active_crop', 'Tomato')}): "
        f"Moisture {context.get('moisture', 0)}%, Temp {context.get('temperature', 0)}°C, "
        f"Pump={'ON' if context.get('pump_on') else 'OFF'}.{npk_str}{ml_str}"
    )


@router.post("/chat", response_model=ChatResponse)
async def voice_chat(
    request: ChatRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_current_user_optional)
):
    """
    Process voice/text query with Gemini AI using live soil context.
    
    Features:
    - Rate limiting: 10 requests/minute, 50 requests/hour per IP
    - Input validation: Max 500 characters
    - Output truncation: Max 100 words to save costs
    - Automatic API key failover to backup
    
    Works in 3 modes:
    1. With field_id: Fetches real sensor data from DB
    2. With manual values: Uses provided moisture/ph/ec
    3. Demo mode: Uses placeholder values
    """
    
    # Rate limiting
    client_ip = http_request.client.host
    is_allowed, remaining = check_rate_limit(client_ip)
    
    if not is_allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Please wait before making more requests. "
                   f"Limit: {MAX_REQUESTS_PER_MINUTE} requests/minute, {MAX_REQUESTS_PER_HOUR} requests/hour."
        )
    
    # Determine data source & active ESP32 schema state
    device, field = resolve_device_for_field(db, field_id=request.field_id)
    target_field_id = field.id if field else request.field_id
    actions_taken = _parse_and_execute_agent_actions(request.text, db, target_field_id)
    schema_doc, _ = build_schema_for_state(device, field)

    context: dict[str, Any] = {
        "active_crop": schema_doc["crop_profile"]["crop_name"],
        "min_moisture_pct": schema_doc["thresholds"]["min_moisture_pct"],
        "target_moisture_pct": schema_doc["thresholds"]["target_moisture_pct"],
        "max_pump_runtime_sec": schema_doc["actuation_rules"]["max_pump_runtime_sec"],
        "actions_taken": [a["detail"] for a in actions_taken],
    }

    if target_field_id:
        reading = get_latest_reading(target_field_id, db)
        field_name = field.name if field else get_field_name(target_field_id, db)
        latest_evt = (
            db.query(AutomationEvent)
            .filter(AutomationEvent.field_id == target_field_id)
            .order_by(AutomationEvent.timestamp.desc())
            .first()
        )
        context["pump_on"] = bool(latest_evt.pump) if latest_evt else False

        if reading:
            context.update({
                "field_name": field_name,
                "moisture": round(reading.moisture, 1) if reading.moisture is not None else 0,
                "humidity": round(reading.humidity, 1) if reading.humidity is not None else 0,
                "temperature": round(reading.temperature, 1) if reading.temperature is not None else 0,
                "soil_temperature": round(reading.soil_temperature, 1) if reading.soil_temperature is not None else None,
                "ph": round(reading.ph, 2) if reading.ph is not None else None,
                "ec_dsm": round(reading.ec_dsm, 2) if reading.ec_dsm is not None else None,
                "nitrogen": round(reading.nitrogen, 0) if reading.nitrogen is not None else None,
                "phosphorus": round(reading.phosphorus, 0) if reading.phosphorus is not None else None,
                "potassium": round(reading.potassium, 0) if reading.potassium is not None else None,
                "turbidity_ntu": round(reading.turbidity_ntu, 1) if reading.turbidity_ntu is not None else None,
                "flow_rate_lpm": round(reading.flow_rate_lpm, 2) if reading.flow_rate_lpm is not None else None,
                "timestamp": reading.timestamp.strftime("%Y-%m-%d %H:%M"),
                "source": "live_database",
            })
            if reading.nitrogen is not None and reading.phosphorus is not None and reading.potassium is not None:
                fert = soil_model.recommend_fertilizer(
                    nitrogen=float(reading.nitrogen),
                    phosphorus=float(reading.phosphorus),
                    potassium=float(reading.potassium),
                    temperature=float(reading.temperature or 26.0),
                    humidity=float(reading.humidity or 60.0),
                    ph=float(reading.ph or 6.5),
                    moisture=float(reading.moisture or 35.0),
                    ec_dsm=float(reading.ec_dsm) if reading.ec_dsm is not None else None,
                    crop_type=context["active_crop"],
                )
                crop_rec = soil_model.recommend_crop(
                    nitrogen=float(reading.nitrogen),
                    phosphorus=float(reading.phosphorus),
                    potassium=float(reading.potassium),
                    temperature=float(reading.temperature or 26.0),
                    humidity=float(reading.humidity or 60.0),
                    ph=float(reading.ph or 6.5),
                )
                context["ml_fertilizer"] = fert.get("recommended_fertilizer")
                context["ml_dosage_kg_ha"] = fert.get("dosage_kg_ha")
                context["ml_recommended_crop"] = crop_rec.get("recommended_crop")
        else:
            context.update({
                "field_name": field_name,
                "moisture": request.moisture or 0,
                "humidity": request.humidity or 0,
                "temperature": request.temperature or 0,
                "ph": request.ph,
                "ec_dsm": request.ec_dsm,
                "nitrogen": request.nitrogen,
                "phosphorus": request.phosphorus,
                "potassium": request.potassium,
                "source": "no_data_available",
            })
    elif any([request.moisture, request.humidity, request.temperature, request.ph, request.nitrogen]):
        context.update({
            "field_name": "Demo Field",
            "moisture": request.moisture or 28.5,
            "humidity": request.humidity or 60.0,
            "temperature": request.temperature or 28.0,
            "ph": request.ph,
            "ec_dsm": request.ec_dsm,
            "nitrogen": request.nitrogen,
            "phosphorus": request.phosphorus,
            "potassium": request.potassium,
            "last_action": request.last_action or "Monitoring",
            "source": "manual_override",
        })
    else:
        context.update({
            "field_name": "Demo Field",
            "moisture": 28.5,
            "humidity": 60.0,
            "temperature": 28.0,
            "last_action": "Monitoring",
            "source": "demo_mode",
        })

    # Inject persistent agent context: schedules, zone fusion, anomalies, vision, memories
    if target_field_id:
        scheds = (
            db.query(IrrigationSchedule)
            .filter(IrrigationSchedule.field_id == target_field_id)
            .order_by(IrrigationSchedule.time_hhmm.asc())
            .all()
        )
        context["schedules"] = [
            {"id": s.id, "name": s.name, "time": s.time_hhmm, "duration_sec": s.duration_sec, "enabled": s.enabled}
            for s in scheds
        ]
        fusion = run_data_fusion(target_field_id, db)
        context["fusion_zones"] = [
            f"{z['zone']}: {z['status_label']}" for z in fusion.get("zones", [])
        ]
        anom = detect_historical_anomalies(target_field_id, db, days=30)
        context["anomaly_count"] = anom.get("anomaly_count", 0)
        wx_dec = await evaluate_irrigation_decision(target_field_id, db)
        context["irrigation_advice"] = f"{wx_dec.get('decision_code')} (72h rain {wx_dec.get('inputs', {}).get('rain_72h_mm', 0)}mm)"
        last_diag = (
            db.query(DiseaseDiagnosis)
            .filter(DiseaseDiagnosis.field_id == target_field_id)
            .order_by(DiseaseDiagnosis.created_at.desc())
            .first()
        )
        if last_diag:
            context["last_vision_scan"] = f"{last_diag.disease} ({last_diag.severity})"
        mems = (
            db.query(AgentMemory)
            .filter(AgentMemory.field_id == target_field_id)
            .order_by(AgentMemory.created_at.desc())
            .limit(8)
            .all()
        )
        context["saved_memories"] = [m.fact_text for m in mems]

    if not gemini_pool.get_key_queue():
        return ChatResponse(
            answer=_build_local_agent_summary(context, actions_taken, request.text, request.language),
            context_used=context,
            actions_taken=actions_taken,
            api_key_used="local_agent",
            rate_limit_remaining=remaining,
        )
    
    # Build Gemini prompt with agricultural context
    prompt = f"""You are SoilEdge, an intelligent farm voice assistant helping Indian farmers.

**LANGUAGE RULES:**
- Detect user's language (Hindi, Marathi, Tamil, or English) from their question{f" (preferred voice locale: {request.language})" if request.language else ""}
- Reply in the SAME language they used (using Tamil script for Tamil, Devanagari for Hindi/Marathi, Latin for English)
- Keep answers SHORT and PRACTICAL (2-3 sentences max)
- Use simple farming terms farmers understand

**CURRENT FARM DATA & ESP32 AUTOMATION STATE:**
Field: {context.get('field_name', 'Farm')} | Crop: {context.get('active_crop', 'Tomato')}
Active ESP32 Thresholds: MinMoisture={context.get('min_moisture_pct')}%, TargetMoisture={context.get('target_moisture_pct')}%, MaxPumpRun={context.get('max_pump_runtime_sec')}s
Pump State: {'ON' if context.get('pump_on') else 'OFF'}
Wi-Fi Actions Already Executed For This Message: {context.get('actions_taken') or 'None'}
Soil Moisture: {context.get('moisture', 0)}%
Air Humidity: {context.get('humidity', 0)}%
Temperature: {context.get('temperature', 0)}°C
{f"Soil Temp: {context['soil_temperature']}°C" if context.get('soil_temperature') is not None else ""}
{f"Soil pH: {context['ph']}" if context.get('ph') is not None else ""}
{f"Soil EC (Salinity): {context['ec_dsm']} dS/m" if context.get('ec_dsm') is not None else ""}
{f"Soil NPK (mg/kg): N={context['nitrogen']}, P={context['phosphorus']}, K={context['potassium']}" if context.get('nitrogen') is not None else ""}
{f"ML Fertilizer Recommendation: {context['ml_fertilizer']} (Urea/DAP/MOP kg/ha: {context.get('ml_dosage_kg_ha')})" if context.get('ml_fertilizer') else ""}
{f"ML Top Recommended Crop: {context['ml_recommended_crop']}" if context.get('ml_recommended_crop') else ""}
{f"Irrigation Schedules: {context['schedules']}" if context.get('schedules') else "Irrigation Schedules: None"}
{f"Satellite-IoT Zones: {context['fusion_zones']}" if context.get('fusion_zones') else ""}
{f"Weather Irrigation Decision: {context['irrigation_advice']}" if context.get('irrigation_advice') else ""}
{f"Anomalies Detected (30d): {context.get('anomaly_count', 0)}"}
{f"Last Crop Vision Scan: {context['last_vision_scan']}" if context.get('last_vision_scan') else ""}
{f"Saved Farmer Notes: {context['saved_memories']}" if context.get('saved_memories') else ""}
{f"Last Action: {context.get('last_action', 'Monitoring')}" if 'last_action' in context else ""}
{f"Data from: {context.get('timestamp', 'Now')}" if 'timestamp' in context else ""}

**AGRICULTURAL RULES YOU MUST FOLLOW:**
1. Low moisture (<20%) → Recommend irrigation immediately
2. High moisture (>60%) → Risk of waterlogging, stop watering
3. Low humidity (<30%) → Plants may face transpiration stress
4. High humidity (>80%) → Risk of fungal diseases
5. Temperature >40°C → Heat stress, recommend shade/irrigation
6. Temperature <10°C → Cold stress, recommend crop covers
7. EC >= 4.0 dS/m → High salinity, advise leaching before fertilizing
8. pH < 5.5 → Acidic (suggest lime); pH > 8.0 → Alkaline (suggest gypsum)
9. Never invent numbers - only use the data provided above

**FARMER'S QUESTION:**
{request.text}

**YOUR ANSWER (in same language as question):**
Keep your answer SHORT - maximum 2-3 sentences or 50 words."""
    
    try:
        answer, key_used = gemini_pool.generate_with_failover(contents=prompt, model="gemini-2.0-flash")
        answer = truncate_answer(answer, max_words=100)
        
        return ChatResponse(
            answer=answer,
            context_used=context,
            actions_taken=actions_taken,
            api_key_used=key_used,
            rate_limit_remaining=remaining
        )
    
    except Exception as e:
        error_msg = str(e)
        fallback = _build_local_agent_summary(context, actions_taken, request.text, request.language)
        
        return ChatResponse(
            answer=fallback,
            context_used={**context, "error": error_msg},
            actions_taken=actions_taken,
            api_key_used="local_agent",
            rate_limit_remaining=remaining
        )

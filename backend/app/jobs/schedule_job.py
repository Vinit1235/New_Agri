"""Background APScheduler job executing due farmer irrigation schedules."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from .. import models
from ..database import SessionLocal
from ..routers.esp_schema import CROP_THRESHOLDS, apply_agent_control
from ..services.irrigation_decision_engine import evaluate_irrigation_decision

logger = logging.getLogger("soiledge.schedule_job")

_sched_runner: BackgroundScheduler | None = None


def check_and_run_due_schedules() -> int:
    """Evaluate enabled schedules matching current weekday + HH:MM; queue GPIO 23 safely."""
    now = datetime.now()
    hhmm = now.strftime("%H:%M")
    day_code = now.strftime("%a").upper()[:3]

    db = SessionLocal()
    triggered = 0
    try:
        rows = (
            db.query(models.IrrigationSchedule)
            .filter(models.IrrigationSchedule.enabled.is_(True))
            .all()
        )
        for s in rows:
            if s.time_hhmm != hhmm:
                continue
            days = [str(d).upper()[:3] for d in (s.days_of_week or [])]
            if days and day_code not in days:
                continue
            if s.last_triggered_at and (datetime.utcnow() - s.last_triggered_at).total_seconds() < 90:
                continue

            # Guard against rain or salinity / over-moisture
            if s.weather_guard:
                try:
                    decision = asyncio.run(evaluate_irrigation_decision(s.field_id, db))
                    if decision.get("decision_code") in ("DELAY_RAIN_EXPECTED", "HOLD_OPTIMAL"):
                        s.last_triggered_at = datetime.utcnow()
                        db.add(
                            models.AutomationEvent(
                                action=0,
                                action_name=f"SCHEDULE_SKIPPED_{decision.get('decision_code')}:{s.name}",
                                pump=False,
                                fertilizer=False,
                                timestamp=datetime.utcnow(),
                                device_id=1,
                                field_id=s.field_id,
                            )
                        )
                        db.commit()
                        continue
                except Exception:
                    logger.exception("Weather guard check failed for schedule %s", s.id)

            # Check EC salinity cap before queuing
            reading = (
                db.query(models.SensorReading)
                .filter(models.SensorReading.field_id == s.field_id)
                .order_by(models.SensorReading.timestamp.desc())
                .first()
            )
            field = db.query(models.Field).filter(models.Field.id == s.field_id).first()
            crop_key = (field.crop_type if field and field.crop_type else "general").lower()
            max_ec = float(CROP_THRESHOLDS.get(crop_key, CROP_THRESHOLDS["general"]).get("max_ec", 2.5))
            if reading and reading.ec_dsm is not None and reading.ec_dsm > max_ec:
                logger.warning("Schedule '%s' skipped due to high salinity EC=%.2f", s.name, reading.ec_dsm)
                continue

            apply_agent_control(
                db,
                field_id=s.field_id,
                pump=True,
                max_pump_runtime_sec=int(s.duration_sec),
            )
            s.last_triggered_at = datetime.utcnow()
            db.commit()
            triggered += 1
            logger.info("Triggered irrigation schedule '%s' (%ds) on field %s", s.name, s.duration_sec, s.field_id)
    finally:
        db.close()
    return triggered


def start_schedule_runner() -> None:
    """Start 60s background irrigation schedule runner."""
    global _sched_runner
    if _sched_runner is not None and _sched_runner.running:
        return
    _sched_runner = BackgroundScheduler()
    _sched_runner.add_job(
        check_and_run_due_schedules,
        trigger=IntervalTrigger(seconds=60),
        id="check_irrigation_schedules",
        replace_existing=True,
    )
    _sched_runner.start()


def stop_schedule_runner() -> None:
    global _sched_runner
    if _sched_runner is not None:
        _sched_runner.shutdown(wait=False)
        _sched_runner = None

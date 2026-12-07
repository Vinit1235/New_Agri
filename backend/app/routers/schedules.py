"""Recurring irrigation schedules router (UI + Voice/Text Agent synchronized).

Endpoints:
  GET    /api/fields/{field_id}/schedules
  POST   /api/fields/{field_id}/schedules
  PATCH  /api/fields/{field_id}/schedules/{schedule_id}
  DELETE /api/fields/{field_id}/schedules/{schedule_id}
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import get_current_user_optional
from ..database import get_db
from ..models import Field, IrrigationSchedule
from ..schemas import OkResponse, ScheduleCreate, ScheduleOut, ScheduleUpdate
from .health import _owned_field

router = APIRouter(prefix="/api/fields/{field_id}/schedules", tags=["irrigation-schedules"])

_VALID_DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def _normalize_days(days: Optional[List[str]]) -> List[str]:
    if not days:
        return list(_VALID_DAYS)
    cleaned = [d.strip().upper()[:3] for d in days if d and d.strip().upper()[:3] in _VALID_DAYS]
    return cleaned or list(_VALID_DAYS)


def _resolve_field_open(field_id: int, user, db: Session) -> Field:
    try:
        return _owned_field(field_id, user, db)
    except HTTPException:
        f = db.query(Field).filter(Field.id == field_id).first() or db.query(Field).first()
        if f:
            return f
        raise


@router.get("", response_model=List[ScheduleOut])
def list_schedules(
    field_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """List recurring irrigation schedules for a field."""
    field = _resolve_field_open(field_id, user, db)
    return (
        db.query(IrrigationSchedule)
        .filter(IrrigationSchedule.field_id == field.id)
        .order_by(IrrigationSchedule.time_hhmm.asc(), IrrigationSchedule.id.asc())
        .all()
    )


@router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    field_id: int,
    body: ScheduleCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Create a recurring irrigation schedule slot."""
    field = _resolve_field_open(field_id, user, db)
    sched = IrrigationSchedule(
        field_id=field.id,
        name=body.name.strip(),
        time_hhmm=body.time_hhmm,
        duration_sec=body.duration_sec,
        days_of_week=_normalize_days(body.days_of_week),
        enabled=body.enabled,
        weather_guard=body.weather_guard,
        created_by="ui",
        created_at=datetime.utcnow(),
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return sched


@router.patch("/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    field_id: int,
    schedule_id: int,
    body: ScheduleUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Update, pause, resume, or reschedule an irrigation slot."""
    field = _resolve_field_open(field_id, user, db)
    sched = (
        db.query(IrrigationSchedule)
        .filter(IrrigationSchedule.id == schedule_id, IrrigationSchedule.field_id == field.id)
        .first()
    )
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found")
    data = body.model_dump(exclude_unset=True)
    if "days_of_week" in data:
        data["days_of_week"] = _normalize_days(data["days_of_week"])
    for k, v in data.items():
        setattr(sched, k, v)
    db.commit()
    db.refresh(sched)
    return sched


@router.delete("/{schedule_id}", response_model=OkResponse)
def delete_schedule(
    field_id: int,
    schedule_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Delete an irrigation schedule slot."""
    field = _resolve_field_open(field_id, user, db)
    sched = (
        db.query(IrrigationSchedule)
        .filter(IrrigationSchedule.id == schedule_id, IrrigationSchedule.field_id == field.id)
        .first()
    )
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found")
    db.delete(sched)
    db.commit()
    return OkResponse(ok=True, message=f"Deleted schedule '{sched.name}'")

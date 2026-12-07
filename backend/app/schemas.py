"""Pydantic schemas for request / response bodies."""
from __future__ import annotations

from datetime import datetime, date
from typing import Optional, List, Any, Dict, Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=255)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: Optional[str] = None
    created_at: datetime


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ---------------------------------------------------------------------------
# Field
# ---------------------------------------------------------------------------
class FieldBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    crop_type: str = Field(default="general", max_length=60)
    planting_date: Optional[date] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    polygon: Optional[Dict[str, Any]] = None


class FieldCreate(FieldBase):
    pass


class FieldUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    crop_type: Optional[str] = Field(default=None, max_length=60)
    planting_date: Optional[date] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    polygon: Optional[Dict[str, Any]] = None


class FieldOut(FieldBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    health_status: Optional[str] = None
    health_reason: Optional[str] = None
    health_updated_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------------
class DeviceRegister(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    name: Optional[str] = Field(default=None, max_length=120)
    field_id: Optional[int] = None


class DeviceLink(BaseModel):
    field_id: Optional[int] = None  # None = unlink


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    name: Optional[str] = None
    user_id: int
    field_id: Optional[int] = None
    last_seen: Optional[datetime] = None
    created_at: datetime


class DeviceWithToken(DeviceOut):
    """Returned ONLY at registration time. Plaintext token cannot be retrieved later."""

    token: str


# ---------------------------------------------------------------------------
# Telemetry (ESP32)
# ---------------------------------------------------------------------------
class TelemetryIn(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    moisture: Optional[float] = Field(default=None, ge=0, le=100)
    temperature: Optional[float] = Field(default=None, ge=-40, le=80)
    humidity: Optional[float] = Field(default=None, ge=0, le=100)
    # NPK 7-in-1 RS485 sensor fields
    soil_temperature: Optional[float] = Field(default=None, ge=-40, le=80)
    ph: Optional[float] = Field(default=None, ge=0, le=14)
    ec_dsm: Optional[float] = Field(default=None, ge=0, le=25)
    ec: Optional[float] = Field(default=None, ge=0, le=25)  # backwards-compat alias
    nitrogen: Optional[float] = Field(default=None, ge=0, le=2000)
    phosphorus: Optional[float] = Field(default=None, ge=0, le=2000)
    potassium: Optional[float] = Field(default=None, ge=0, le=2000)
    # v3.0 new sensor fields
    turbidity_ntu: Optional[float] = Field(default=None, ge=0)
    flow_rate_lpm: Optional[float] = Field(default=None, ge=0)
    session_volume_L: Optional[float] = Field(default=None, ge=0)
    total_volume_L: Optional[float] = Field(default=None, ge=0)
    action: Optional[int] = Field(default=None, ge=0, le=10)
    action_name: Optional[str] = Field(default=None, max_length=120)
    pump: bool = False
    fertilizer: bool = False
    timestamp: Optional[datetime] = None  # default: server time


class TelemetryAck(BaseModel):
    ok: bool = True
    reading_id: int
    event_id: Optional[int] = None
    field_id: Optional[int] = None
    fertilizer_override: Optional[bool] = None


# ---------------------------------------------------------------------------
# Readings / Events (frontend)
# ---------------------------------------------------------------------------
class ReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    moisture: Optional[float] = None
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    # NPK 7-in-1 RS485 sensor fields
    soil_temperature: Optional[float] = None
    ph: Optional[float] = None
    ec_dsm: Optional[float] = None
    nitrogen: Optional[float] = None
    phosphorus: Optional[float] = None
    potassium: Optional[float] = None
    # v3.0 new sensor fields
    turbidity_ntu: Optional[float] = None
    flow_rate_lpm: Optional[float] = None
    session_volume_L: Optional[float] = None
    total_volume_L: Optional[float] = None
    timestamp: datetime
    device_id: str  # joined from device table


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: Optional[int] = None
    action_name: Optional[str] = None
    pump: bool
    fertilizer: bool
    # v3.0 water volume tracking
    flow_rate_lpm: Optional[float] = None
    session_volume_L: Optional[float] = None
    total_volume_L: Optional[float] = None
    timestamp: datetime
    device_id: Optional[str] = None  # joined


# ---------------------------------------------------------------------------
# Satellite / Health
# ---------------------------------------------------------------------------
class SatelliteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    ndvi: Optional[float] = None
    ndwi: Optional[float] = None
    cloud_pct: Optional[float] = None
    health_status: Optional[str] = None
    reason: Optional[str] = None
    source: str


class HealthOut(BaseModel):
    field_id: int
    status: Literal["healthy", "moderate", "high_stress", "unknown"]
    reason: str
    ndvi: Optional[float] = None
    ndwi: Optional[float] = None
    cloud_pct: Optional[float] = None
    observed_at: Optional[date] = None
    soil: Optional[Dict[str, Any]] = None  # latest moisture/temperature/humidity


class HealthTrendPoint(BaseModel):
    date: date
    ndvi: Optional[float] = None
    ndwi: Optional[float] = None
    health_status: Optional[str] = None


class HealthTrendOut(BaseModel):
    field_id: int
    points: List[HealthTrendPoint]


# ---------------------------------------------------------------------------
# Dashboard overview
# ---------------------------------------------------------------------------
class FieldOverview(FieldOut):
    last_action_name: Optional[str] = None
    last_action_at: Optional[datetime] = None
    last_pump: Optional[bool] = None
    last_fertilizer: Optional[bool] = None
    device_online: bool = False
    device_id: Optional[str] = None
    last_seen: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Field tasks / calendar
# ---------------------------------------------------------------------------
class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    due_date: Optional[date] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    due_date: Optional[date] = None
    done: Optional[bool] = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: Optional[str] = None
    due_date: Optional[date] = None
    done: bool
    field_id: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Recurring Irrigation Schedules, Vision History & Agent Memory
# ---------------------------------------------------------------------------
class ScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    time_hhmm: str = Field(default="06:30", pattern=r"^\d{2}:\d{2}$")
    duration_sec: int = Field(default=120, ge=15, le=600)
    days_of_week: List[str] = Field(default_factory=lambda: ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"])
    enabled: bool = True
    weather_guard: bool = True


class ScheduleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    time_hhmm: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    duration_sec: Optional[int] = Field(default=None, ge=15, le=600)
    days_of_week: Optional[List[str]] = None
    enabled: Optional[bool] = None
    weather_guard: Optional[bool] = None


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_id: int
    name: str
    time_hhmm: str
    duration_sec: int
    days_of_week: List[str]
    enabled: bool
    weather_guard: bool
    created_by: str
    last_triggered_at: Optional[datetime] = None
    created_at: datetime


class DiagnosisHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_id: int
    crop_name: str
    disease: str
    confidence: float
    severity: str
    symptoms: Optional[str] = None
    treatment: Optional[str] = None
    source: str
    created_at: datetime


class AgentMemoryCreate(BaseModel):
    category: str = Field(default="observation", max_length=40)
    fact_text: str = Field(min_length=2, max_length=500)


class AgentMemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_id: int
    category: str
    fact_text: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Generic
# ---------------------------------------------------------------------------
class OkResponse(BaseModel):
    ok: bool = True
    message: Optional[str] = None

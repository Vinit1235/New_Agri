"""SQLAlchemy ORM models for SoilEdge Field System."""
from __future__ import annotations

from datetime import datetime, date
from typing import Optional, List

from sqlalchemy import (
    String, Integer, Float, Boolean, DateTime, Date, ForeignKey, Text, JSON, Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    fields: Mapped[List["Field"]] = relationship(
        "Field", back_populates="owner", cascade="all, delete-orphan"
    )
    devices: Mapped[List["Device"]] = relationship(
        "Device", back_populates="user", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# Field
# ---------------------------------------------------------------------------
class Field(Base):
    __tablename__ = "fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    crop_type: Mapped[str] = mapped_column(String(60), nullable=False, default="general")
    planting_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Optional polygon as GeoJSON dict, e.g. {"type":"Polygon","coordinates":[[...]]}
    polygon: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Cached latest health snapshot (denormalised for fast dashboard)
    health_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    health_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    health_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    owner: Mapped["User"] = relationship("User", back_populates="fields")
    devices: Mapped[List["Device"]] = relationship(
        "Device", back_populates="field", cascade="all, delete-orphan"
    )
    readings: Mapped[List["SensorReading"]] = relationship(
        "SensorReading", back_populates="field", cascade="all, delete-orphan"
    )
    events: Mapped[List["AutomationEvent"]] = relationship(
        "AutomationEvent", back_populates="field", cascade="all, delete-orphan"
    )
    satellite_observations: Mapped[List["SatelliteObservation"]] = relationship(
        "SatelliteObservation", back_populates="field", cascade="all, delete-orphan"
    )
    tasks: Mapped[List["FieldTask"]] = relationship(
        "FieldTask", back_populates="field", cascade="all, delete-orphan"
    )
    watershed_snapshot: Mapped[Optional["WatershedSnapshot"]] = relationship(
        "WatershedSnapshot", back_populates="field", uselist=False, cascade="all, delete-orphan"
    )
    irrigation_schedules: Mapped[List["IrrigationSchedule"]] = relationship(
        "IrrigationSchedule", back_populates="field", cascade="all, delete-orphan"
    )
    disease_diagnoses: Mapped[List["DiseaseDiagnosis"]] = relationship(
        "DiseaseDiagnosis", back_populates="field", cascade="all, delete-orphan"
    )
    agent_memories: Mapped[List["AgentMemory"]] = relationship(
        "AgentMemory", back_populates="field", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------------
class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    device_id: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    field_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fields.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped[Optional["Field"]] = relationship("Field", back_populates="devices")
    user: Mapped["User"] = relationship("User", back_populates="devices")


# ---------------------------------------------------------------------------
# Sensor reading (telemetry from ESP32)
# ---------------------------------------------------------------------------
class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    moisture: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temperature: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    humidity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # NPK 7-in-1 RS485 sensor fields
    soil_temperature: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ph: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ec_dsm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    nitrogen: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    phosphorus: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    potassium: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # v3.0 — new sensor fields
    turbidity_ntu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    flow_rate_lpm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    session_volume_L: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_volume_L: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), index=True
    )
    field_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fields.id", ondelete="SET NULL"), index=True, nullable=True
    )

    device: Mapped["Device"] = relationship("Device")
    field: Mapped[Optional["Field"]] = relationship("Field", back_populates="readings")


# ---------------------------------------------------------------------------
# Automation event (ESP32 decision: pump / fertilizer + action label)
# ---------------------------------------------------------------------------
class AutomationEvent(Base):
    __tablename__ = "automation_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    action: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    pump: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fertilizer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # v3.0 — water volume tracking
    flow_rate_lpm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    session_volume_L: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_volume_L: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), index=True
    )
    field_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fields.id", ondelete="SET NULL"), index=True, nullable=True
    )

    field: Mapped[Optional["Field"]] = relationship("Field", back_populates="events")
    device: Mapped["Device"] = relationship("Device")


# ---------------------------------------------------------------------------
# Satellite observation (NDVI / NDWI for a field)
# ---------------------------------------------------------------------------
class SatelliteObservation(Base):
    __tablename__ = "satellite_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    ndvi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ndwi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cloud_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    health_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="copernicus", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), index=True
    )
    field: Mapped["Field"] = relationship("Field", back_populates="satellite_observations")


# ---------------------------------------------------------------------------
# Field task / activity calendar
# ---------------------------------------------------------------------------
class FieldTask(Base):
    __tablename__ = "field_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, index=True, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped["Field"] = relationship("Field", back_populates="tasks")


# ---------------------------------------------------------------------------
# Watershed snapshot & detected water-structure GeoJSON (persisted per field)
# ---------------------------------------------------------------------------
class WatershedSnapshot(Base):
    __tablename__ = "watershed_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    micro_watershed_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fortnightly_runoff_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    annual_rainfall_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    drought_incidence_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    drought_risk: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    land_use_pct: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    census_waterbodies_within_5km: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(60), default="calibrated_watershed_fallback", nullable=False)
    # GeoJSON FeatureCollection of detected dug wells & farm ponds
    water_features_geojson: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    water_features_source: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped["Field"] = relationship("Field", back_populates="watershed_snapshot")


# ---------------------------------------------------------------------------
# Recurring Irrigation Schedules (editable via UI or Voice/Text Agent)
# ---------------------------------------------------------------------------
class IrrigationSchedule(Base):
    __tablename__ = "irrigation_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    time_hhmm: Mapped[str] = mapped_column(String(8), nullable=False, default="06:30")
    duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    days_of_week: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    weather_guard: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(40), default="ui", nullable=False)
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped["Field"] = relationship("Field", back_populates="irrigation_schedules")


# ---------------------------------------------------------------------------
# Crop Vision Leaf Disease Diagnoses (persisted history)
# ---------------------------------------------------------------------------
class DiseaseDiagnosis(Base):
    __tablename__ = "disease_diagnoses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), index=True, nullable=False
    )
    crop_name: Mapped[str] = mapped_column(String(60), default="general", nullable=False)
    disease: Mapped[str] = mapped_column(String(160), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    severity: Mapped[str] = mapped_column(String(40), default="none", nullable=False)
    symptoms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    treatment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(60), default="gemini-vision", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped["Field"] = relationship("Field", back_populates="disease_diagnoses")


# ---------------------------------------------------------------------------
# Persistent Farmer Agent Memory (voice/text facts across sessions)
# ---------------------------------------------------------------------------
class AgentMemory(Base):
    __tablename__ = "agent_memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("fields.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(40), default="observation", nullable=False)
    fact_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    field: Mapped["Field"] = relationship("Field", back_populates="agent_memories")


# Composite index used heavily for "latest reading for field" queries
Index("ix_readings_field_ts", SensorReading.field_id, SensorReading.timestamp.desc())
Index("ix_events_field_ts", AutomationEvent.field_id, AutomationEvent.timestamp.desc())
Index("ix_sat_field_date", SatelliteObservation.field_id, SatelliteObservation.date.desc())
Index("ix_diag_field_ts", DiseaseDiagnosis.field_id, DiseaseDiagnosis.created_at.desc())

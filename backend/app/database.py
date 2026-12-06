"""SQLAlchemy database setup."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from .config import get_settings

settings = get_settings()

# SQLite needs check_same_thread=False because FastAPI uses thread pool
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def get_db() -> Session:
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables and seed default demo accounts."""
    from . import models  # noqa: F401  (side-effect import)
    from .auth import hash_password

    Base.metadata.create_all(bind=engine)

    # Ensure incremental columns exist on pre-existing SQLite DBs
    if settings.database_url.startswith("sqlite"):
        with engine.begin() as conn:
            sr_cols = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(sensor_readings)").fetchall()
            }
            for col in (
                "humidity",
                "turbidity_ntu",
                "flow_rate_lpm",
                "session_volume_L",
                "total_volume_L",
                "soil_temperature",
                "ph",
                "ec_dsm",
                "nitrogen",
                "phosphorus",
                "potassium",
            ):
                if col not in sr_cols:
                    conn.exec_driver_sql(f'ALTER TABLE sensor_readings ADD COLUMN "{col}" FLOAT')

            ae_cols = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(automation_events)").fetchall()
            }
            for col in ("flow_rate_lpm", "session_volume_L", "total_volume_L"):
                if col not in ae_cols:
                    conn.exec_driver_sql(f'ALTER TABLE automation_events ADD COLUMN "{col}" FLOAT')

            dev_cols = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(devices)").fetchall()
            }
            if "user_id" not in dev_cols:
                conn.exec_driver_sql('ALTER TABLE devices ADD COLUMN "user_id" INTEGER DEFAULT 1 NOT NULL')
                conn.exec_driver_sql(
                    "UPDATE devices SET user_id = COALESCE("
                    "(SELECT user_id FROM fields WHERE fields.id = devices.field_id), 1)"
                )

    # Ensure default farmer account exists
    db = SessionLocal()
    try:
        farmer = db.query(models.User).filter(models.User.email == "farmer@soiledge.com").first()
        if not farmer:
            farmer = models.User(
                email="farmer@soiledge.com",
                password_hash=hash_password("farmer123"),
                full_name="Krishi Farmer",
            )
            db.add(farmer)
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


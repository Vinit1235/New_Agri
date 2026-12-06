"""
SoilEdge USB Serial Bridge
==========================
Reads JSON telemetry from ESP32 over USB Serial and saves it directly
to the backend database — no WiFi needed on the ESP32.

Usage:
    python usb_bridge.py --port COM3 --device-id esp32-field-01

Find your COM port:
    Windows: Device Manager → Ports (COM & LPT)
    Or run:  python usb_bridge.py --list
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime

import serial
import serial.tools.list_ports

# Add backend to path so we can import app modules
sys.path.insert(0, ".")

from app.database import SessionLocal, init_db
from app import models

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("usb_bridge")


def list_ports():
    """Print all available COM ports."""
    ports = serial.tools.list_ports.comports()
    if not ports:
        print("No COM ports found.")
        return
    print("\nAvailable COM ports:")
    for p in ports:
        print(f"  {p.device}  —  {p.description}")
    print()


def get_or_create_device(db, device_id: str) -> models.Device:
    """Get existing device or create a placeholder one."""
    device = db.query(models.Device).filter(
        models.Device.device_id == device_id
    ).first()

    if not device:
        log.info("Device '%s' not found in DB — creating placeholder.", device_id)
        # Create a placeholder device (no token needed for USB)
        device = models.Device(
            device_id=device_id,
            name=f"USB Device ({device_id})",
            token_hash="usb-direct",  # no token needed for USB bridge
        )
        db.add(device)
        db.commit()
        db.refresh(device)
        log.info("Created device id=%d", device.id)

    return device


def save_reading(db, device: models.Device, data: dict):
    """Save sensor reading and automation event to database."""
    ts = datetime.utcnow()

    # Save sensor reading
    ec_val = data.get("ec_dsm") if data.get("ec_dsm") is not None else data.get("ec")
    reading = models.SensorReading(
        moisture=data.get("moisture"),
        temperature=data.get("temperature"),
        humidity=data.get("humidity"),
        soil_temperature=data.get("soil_temperature"),
        ph=data.get("ph"),
        ec_dsm=ec_val,
        nitrogen=data.get("nitrogen"),
        phosphorus=data.get("phosphorus"),
        potassium=data.get("potassium"),
        turbidity_ntu=data.get("turbidity_ntu"),
        flow_rate_lpm=data.get("flow_rate_lpm"),
        session_volume_L=data.get("session_volume_L"),
        total_volume_L=data.get("total_volume_L"),
        timestamp=ts,
        device_id=device.id,
        field_id=device.field_id,
    )
    db.add(reading)
    db.flush()

    # Save automation event if action data present
    event = None
    if data.get("action") is not None:
        event = models.AutomationEvent(
            action=data.get("action"),
            action_name=data.get("action_name"),
            pump=data.get("pump", False),
            fertilizer=data.get("fertilizer", False),
            timestamp=ts,
            device_id=device.id,
            field_id=device.field_id,
        )
        db.add(event)
        db.flush()

    # Update last seen
    device.last_seen = ts
    db.commit()

    log.info(
        "Saved  reading_id=%d  Temp=%.1f  Moisture=%.1f%%  pH=%.2f  EC=%.2f  action=%s  pump=%s  fert=%s",
        reading.id,
        data.get("temperature", 0),
        data.get("moisture", 0),
        data.get("ph", 0),
        data.get("ec", 0),
        data.get("action_name", "—"),
        "ON" if data.get("pump") else "OFF",
        "ON" if data.get("fertilizer") else "OFF",
    )


def run_bridge(port: str, baud: int, device_id: str):
    """Main loop — read JSON lines from ESP32 and save to DB."""
    log.info("Initialising database...")
    init_db()

    db = SessionLocal()
    device = get_or_create_device(db, device_id)
    log.info("Using device: %s (db id=%d)", device.device_id, device.id)

    log.info("Opening serial port %s at %d baud...", port, baud)
    try:
        ser = serial.Serial(port, baud, timeout=2)
    except serial.SerialException as e:
        log.error("Cannot open port %s: %s", port, e)
        log.error("Run with --list to see available ports.")
        db.close()
        return

    log.info("Connected! Waiting for ESP32 data...\n")

    try:
        while True:
            try:
                raw = ser.readline().decode("utf-8", errors="ignore").strip()
            except serial.SerialException as e:
                log.error("Serial read error: %s — reconnecting in 5s", e)
                time.sleep(5)
                continue

            if not raw:
                continue

            # Only process lines that look like JSON telemetry
            if not raw.startswith("{"):
                # Print non-JSON lines (debug output from ESP32) as-is
                print(f"  ESP32: {raw}")
                continue

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                log.warning("Invalid JSON: %s", raw)
                continue

            # Validate required fields
            required = ["moisture", "temperature", "ph", "ec"]
            if not all(k in data for k in required):
                log.warning("Missing fields in: %s", data)
                continue

            save_reading(db, device, data)

    except KeyboardInterrupt:
        log.info("\nStopped by user.")
    finally:
        ser.close()
        db.close()


def main():
    parser = argparse.ArgumentParser(description="SoilEdge USB Serial Bridge")
    parser.add_argument("--port",      default="COM3",         help="Serial port (e.g. COM3)")
    parser.add_argument("--baud",      default=115200, type=int, help="Baud rate (default 115200)")
    parser.add_argument("--device-id", default="esp32-field-01", help="Device ID in database")
    parser.add_argument("--list",      action="store_true",    help="List available COM ports")
    args = parser.parse_args()

    if args.list:
        list_ports()
        return

    run_bridge(args.port, args.baud, args.device_id)


if __name__ == "__main__":
    main()

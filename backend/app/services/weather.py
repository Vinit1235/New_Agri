"""7-day weather forecast using Open-Meteo (free, no API key required)."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("soiledge.weather")

_BASE_URL = "https://api.open-meteo.com/v1/forecast"
_TIMEOUT = 10.0

# Fallback data when network unavailable
_FALLBACK_DAYS = 7


def _make_fallback(days: int = _FALLBACK_DAYS) -> List[Dict[str, Any]]:
    """Return deterministic synthetic forecast when Open-Meteo is unreachable."""
    import random

    rng = random.Random(42)  # fixed seed for reproducibility
    result = []
    from datetime import date, timedelta

    base = date.today()
    for i in range(days):
        d = base + timedelta(days=i)
        result.append(
            {
                "date": d.isoformat(),
                "temp_min": round(18 + rng.uniform(-3, 3), 1),
                "temp_max": round(28 + rng.uniform(-3, 5), 1),
                "precipitation_mm": round(rng.uniform(0, 8), 1),
                "wind_speed_kmh": round(rng.uniform(5, 25), 1),
                "weather_code": rng.choice([0, 1, 2, 3, 61, 80]),
                "source": "fallback",
            }
        )
    return result


def weather_code_label(code: int) -> str:
    """Human-readable label for WMO weather code."""
    mapping = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Foggy",
        48: "Rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Slight showers",
        81: "Moderate showers",
        82: "Heavy showers",
        95: "Thunderstorm",
    }
    return mapping.get(code, "Unknown")


def irrigation_recommendation(forecast: List[Dict[str, Any]]) -> str:
    """Return an irrigation recommendation based on 3-day precipitation forecast."""
    total_rain_3d = sum(f.get("precipitation_mm", 0) for f in forecast[:3])
    if total_rain_3d >= 20:
        return "Skip irrigation — heavy rainfall (≥20 mm) expected in 3 days."
    if total_rain_3d >= 8:
        return "Reduce irrigation — moderate rainfall (8–20 mm) expected."
    if total_rain_3d >= 3:
        return "Light irrigation recommended — only light rain (<8 mm) expected."
    return "Full irrigation recommended — no significant rainfall expected."


async def get_forecast(lat: float, lon: float, days: int = _FALLBACK_DAYS) -> Dict[str, Any]:
    """Fetch *days*-day forecast for *(lat, lon)* from Open-Meteo.

    Returns a dict with keys:
      - ``forecast`` — list of daily dicts
      - ``irrigation_recommendation`` — text advice
    Falls back gracefully when network is unavailable.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": [
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "wind_speed_10m_max",
            "weather_code",
        ],
        "timezone": "auto",
        "forecast_days": days,
    }
    forecast: List[Dict[str, Any]] = []
    source = "open-meteo"

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(_BASE_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

        daily = data.get("daily", {})
        dates: List[str] = daily.get("time", [])
        t_max: List[Optional[float]] = daily.get("temperature_2m_max", [])
        t_min: List[Optional[float]] = daily.get("temperature_2m_min", [])
        precip: List[Optional[float]] = daily.get("precipitation_sum", [])
        wind: List[Optional[float]] = daily.get("wind_speed_10m_max", [])
        codes: List[Optional[int]] = daily.get("weather_code", [])

        for i, d in enumerate(dates):
            code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
            forecast.append(
                {
                    "date": d,
                    "temp_min": t_min[i] if i < len(t_min) else None,
                    "temp_max": t_max[i] if i < len(t_max) else None,
                    "precipitation_mm": precip[i] if i < len(precip) else None,
                    "wind_speed_kmh": wind[i] if i < len(wind) else None,
                    "weather_code": code,
                    "weather_label": weather_code_label(code),
                    "source": source,
                }
            )
    except Exception as exc:
        logger.warning("Open-Meteo request failed (%s), using fallback forecast", exc)
        forecast = _make_fallback(days)
        source = "fallback"

    return {
        "lat": lat,
        "lon": lon,
        "forecast": forecast,
        "irrigation_recommendation": irrigation_recommendation(forecast),
        "source": source,
    }

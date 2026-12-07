# SoilEdge / Krishi — Complete API Reference & External Keys Required

## 1. External API Keys & Environment Variables (`backend/.env`)

| Variable | Status in `backend/.env` | Purpose | Required? |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | **SET** | Primary Gemini 2.0 Flash key (Voice/Text Agent + Disease Vision) | Recommended |
| `GEMINI_API_KEY_1` | **SET** | Backup #1 in 3-key failover queue (auto-switches on `429` rate limit) | Recommended |
| `GEMINI_API_KEY_2` | **EMPTY / ADD** | Backup #2 in 3-key failover queue (auto-switches on `429` rate limit) | Recommended for 3-key queue |
| `COPERNICUS_CLIENT_ID` | **SET** | Copernicus Data Space Sentinel-2 NDVI/NDWI OAuth client ID | Optional (falls back to cached/mock) |
| `COPERNICUS_CLIENT_SECRET` | **SET** | Copernicus Data Space Sentinel-2 OAuth secret | Optional |
| `CORESTACK_API_KEY` | **NOT SET** | CoRE Stack watershed features API (local OpenStreetMap/GeoJSON fallback works without it) | Optional |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `ALERT_EMAIL` | **NOT SET** | Email alert dispatch | Optional |
| `ALERT_PHONE`, `CALLMEBOT_APIKEY` | **NOT SET** | WhatsApp alert dispatch via CallMeBot | Optional |
| `SECRET_KEY`, `DATABASE_URL` | **SET** | JWT signing key & SQLite/PostgreSQL connection string | Required (`DATABASE_URL=sqlite:///./soiledge.db`) |

*(Weather data uses Open-Meteo in `weather.py` — no API key required.)*

---

## 2. Existing Backend Endpoints (Present in FastAPI)

### Authentication & Fields
- `POST /api/auth/register` — Register farmer account (`email`, `password`, `full_name`) -> JWT
- `POST /api/auth/login` / `POST /api/auth/login-json` — Login -> JWT
- `GET /api/auth/me` — Current authenticated user profile
- `GET /api/fields` — List user's fields with latest health snapshot
- `POST /api/fields` — Create field (`name`, `crop_type`, `lat`, `lon`, `polygon`)
- `GET /api/fields/{field_id}` / `PUT /api/fields/{field_id}` / `DELETE /api/fields/{field_id}` — Read/update/delete field
- `GET /api/compare` — Side-by-side multi-field comparison

### ESP32 Telemetry, Schema & Wi-Fi Control
- `GET /api/esp/schema` — Dynamic JSON crop/threshold/pin schema for ESP32 (`304 Not Modified` via `X-ESP-CHECKSUM`)
- `POST /api/esp/telemetry` — ESP32 LAN telemetry ingestion + remote actuation ACK (`pump_override`, `schema_changed`)
- `POST /api/esp/control` — Queue Wi-Fi pump ON/OFF (`GPIO 23`), switch crop, or update `min_moisture_pct`, `target_moisture_pct`, `max_pump_runtime_sec`, `max_ec_dsm`
- `GET /api/esp/status` — Hardware online/offline heartbeat status
- `POST /api/telemetry` — Token-authenticated telemetry ingest (`Authorization: Bearer <device_token>`)
- `POST /api/devices/register`, `POST /api/devices/{device_pk}/link`, `GET /api/devices` — Device provisioning
- `GET /api/fields/{field_id}/readings/latest`, `GET /api/fields/{field_id}/readings`, `GET /api/fields/{field_id}/events` — Sensor history & pump events
- `WS /api/ws/fields/{field_id}/live` — Real-time telemetry WebSocket stream
- `GET /api/serial/ports`, `POST /api/serial/connect`, `POST /api/serial/disconnect`, `GET /api/serial/stream`, `GET /api/serial/log`, `GET /api/serial/status` — USB Serial bridge

### Voice + Text Agent, Schedules, Settings & Disease Vision (3-Key Gemini `429` Failover)
- `POST /api/voice/chat` — Voice (STT/TTS) & Text Agent (Hindi/Marathi/Tamil/English) with 10 agentic tools: live telemetry, pump ON/OFF (`GPIO 23`), crop/threshold switching, **irrigation schedule CRUD (`create/update/pause/resume/delete`)**, weather irrigation confirmation, ML fertilizer/crop, zone fusion & anomalies, last Crop Vision diagnosis, and persistent farm memory.
- `GET /api/voice/status` — Shows how many Gemini keys are configured (`0..3`), active slot, and `429` cooldown timers.
- `GET/POST/DELETE /api/voice/memories/{field_id}` — Persistent farmer notes stored in SQLite/PostgreSQL.
- `GET/POST/PATCH/DELETE /api/fields/{field_id}/schedules` — Recurring irrigation schedules (synchronized between UI, Voice Agent, and 60s background weather/salinity-guarded runner).
- `GET/POST /api/settings/gemini-queue`, `POST /api/settings/gemini-test` — Safe masked inspection, server-side `.env` updates, and live probe for the 3-key Gemini `429` queue (`GEMINI_API_KEY`, `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`).
- `POST /api/fields/{field_id}/disease-detect`, `GET /api/fields/{field_id}/disease-history` — Leaf Vision upload analyzed via the 3-key Gemini queue and persisted to `disease_diagnoses`.

### Krishinayan Decision-Support Engines (4 High-Priority Research Modules)
- `GET /api/fields/{field_id}/fusion` — Priority 1: Zone-level Sentinel-2 NDVI/NDWI + ESP32 IoT data fusion (`zones` + Leaflet `zones_geojson`)
- `GET /api/fields/{field_id}/recommendations/explainable` — Priority 2: Evidence-backed recommendations with confidence score, missing-data warnings, and Hindi/English explanations
- `GET /api/fields/{field_id}/irrigation-decision` — Priority 3: Weather-aware irrigation evaluation (`DELAY_RAIN_EXPECTED` / `IRRIGATE_HIGH_PRIORITY` / `IRRIGATE_RECOMMENDED`)
- `POST /api/fields/{field_id}/irrigation-confirm` — Farmer confirmation gate (`confirm: true/false`) logging `AutomationEvent` and queuing `GPIO 23` pump
- `GET /api/fields/{field_id}/anomalies` — Priority 4: Historical NDVI, NDWI, moisture, temperature, and EC anomaly detection + time-series trajectories
- `GET /api/fields/{field_id}/krishinayan-brief` — Unified Observe → Correlate → Explain → Act → Learn brief

### Machine Learning, Satellite, Weather & Watershed
- `GET /api/model/info` — Loaded CART + `crop_model.joblib` + `fertilizer_model.joblib` + `yield_npk_model.joblib` metrics
- `POST /api/model/score` — 4-feature Soil Health & Irrigation CART classifier
- `GET/POST /api/model/fertilizer-recommend` (& `/{field_id}`) — RandomForest fertilizer class + ICAR `kg/ha` Urea/DAP/MOP dosages
- `GET/POST /api/model/crop-recommend` (& `/{field_id}`) — Top-3 suitable Indian crops (`crop_model.joblib`)
- `GET/POST /api/model/water-balance` (& `/{field_id}`) — FAO-56 / ET0 irrigation water balance
- `GET /api/fields/{field_id}/yield-prediction` — Hybrid Yield + NPK fertility regressor forecast
- `GET /api/fields/{field_id}/health`, `GET /api/fields/{field_id}/health/trend` — Soil + Satellite crop health score
- `GET /api/fields/{field_id}/satellite`, `POST /api/fields/{field_id}/satellite/refresh`, `GET /api/fields/{field_id}/satellite/raster/{layer_type}` — Sentinel-2 NDVI/NDWI
- `GET /api/fields/{field_id}/weather` — 7-day forecast (Open-Meteo)
- `GET /api/fields/{field_id}/watershed`, `POST /api/fields/{field_id}/geojson`, `GET /api/fields/{field_id}/watershed/geojson`, `POST /api/fields/{field_id}/detect-water-features`, `POST /api/fields/{field_id}/scan-geolocation-water` — Watershed wells & GeoJSON persistence
- `GET/POST/DELETE /api/tasks`, `POST /api/fields/{field_id}/alerts/test`, `GET /api/server/health` — Tasks, alerts & server health

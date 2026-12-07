# 🌿 SoilEdge AI Studio Blueprint — Liquid Glass Edition
> **Master Application Prompt & Technical Blueprint for Google AI Studio / Next-Gen App Builders**  
> Use this comprehensive specification to generate, build, or deploy the complete **SoilEdge Smart Agriculture & IoT Field System** with a state-of-the-art **Liquid Glass (Neu-Glassmorphic)** design system.

---

## 📑 Table of Contents
1. [System Overview & Architecture](#1-system-overview--architecture)
2. [Editable Variables & API Credentials Hub](#2-editable-variables--api-credentials-hub)
3. [Liquid Glass Design System Specification](#3-liquid-glass-design-system-specification)
4. [Complete Feature Matrix (Website Parity)](#4-complete-feature-matrix-website-parity)
   - [4.1 Executive Farm Command Dashboard](#41-executive-farm-command-dashboard)
   - [4.2 Smart Watering & Irrigation Hub](#42-smart-watering--irrigation-hub)
   - [4.3 Multispectral Satellite Crop Health (NDVI / NDWI)](#43-multispectral-satellite-crop-health-ndvi--ndwi)
   - [4.4 Smart Fertigation & Nutrition Advisory](#44-smart-fertigation--nutrition-advisory)
   - [4.5 AI Yield Prediction Engine](#45-ai-yield-prediction-engine)
   - [4.6 Multilingual Gemini Voice Assistant](#46-multilingual-gemini-voice-assistant)
   - [4.7 Field Mapping, ESP32 Pairing & Authentication](#47-field-mapping-esp32-pairing--authentication)
5. [Backend API Integration Specification](#5-backend-api-integration-specification)
6. [Ready-to-Use Liquid Glass CSS Tokens & Components](#6-ready-to-use-liquid-glass-css-tokens--components)
7. [AI Studio Generation Prompt (Copy & Paste)](#7-ai-studio-generation-prompt-copy--paste)

---

## 1. System Overview & Architecture

**SoilEdge** is an end-to-end precision agriculture intelligence platform bridging physical IoT field nodes, Copernicus Sentinel-2 satellite observation, on-chip edge analytics, and Google Gemini AI agronomy.

```mermaid
graph TD
    subgraph Edge Hardware
        ESP32[ESP32 Node] -->|Soil Moisture ADC| S1[Capacitive Soil Sensor]
        ESP32 -->|Temp & RH| S2[DHT11 Sensor]
        ESP32 -->|GPIO 26 Relay| Pump[Irrigation Pump]
        ESP32 -->|Edge Math| EdgeCalc[VPD, Dew Point, Depletion, Hysteresis]
    end

    subgraph Backend FastAPI
        API[FastAPI Gateway :8000]
        DB[(SQLite / PostgreSQL)]
        SentinelJob[Sentinel-2 Scheduler]
        GeminiService[Gemini 1.5/2.0 Flash Voice AI]
    end

    subgraph Liquid Glass Frontend
        Dashboard[Executive Dashboard]
        Watering[Smart Watering Hub]
        SatHealth[Satellite NDVI / NDWI]
        Fertigation[Smart Fertilizer]
        YieldApp[AI Yield Forecaster]
        VoiceWidget[Floating Liquid Voice AI]
    end

    ESP32 -->|POST /api/telemetry| API
    API --> DB
    SentinelJob -->|Copernicus Data Space| Copernicus[Sentinel-2 L2A API]
    Frontend -->|REST + JWT| API
    VoiceWidget -->|POST /api/voice/chat| GeminiService
```

---

## 2. Editable Variables & API Credentials Hub

> 📋 **Copy-Paste Config Block**: Paste your keys and configuration values directly into this JavaScript object when embedding into AI Studio or your frontend environment.

```javascript
// =============================================================================
// SOIL-EDGE SYSTEM CONFIGURATION & CREDENTIALS HUB
// =============================================================================
export const SOIL_EDGE_CONFIG = {
  // --- Network & Backend URLs ---
  BACKEND_BASE_URL: "http://localhost:8000",       // Local Dev: http://localhost:8000 | LAN: http://10.235.221.52:8000
  PRODUCTION_API_URL: "https://api.soiledge.farm", // Set when deploying to production cloud
  WEBSOCKET_TELEMETRY_URL: "ws://localhost:8000/ws/telemetry",

  // --- Authentication Tokens & IDs ---
  USER_JWT_TOKEN: "PASTE_YOUR_USER_JWT_TOKEN_HERE",       // Bearer token from /api/auth/token
  DEVICE_ID: "esp32-01",                                 // Your ESP32 node identifier
  DEVICE_AUTH_TOKEN: "esp32_secret_token_123",           // Device authorization token
  ACTIVE_FIELD_ID: 1,                                    // Default active field ID

  // --- External Cloud & AI API Keys ---
  GEMINI_API_KEY: "PASTE_GOOGLE_GEMINI_API_KEY_HERE",    // For AI Studio Voice Assistant & Crop Advisory
  WEATHER_API_KEY: "PASTE_OPENWEATHERMAP_API_KEY_HERE",  // OpenWeatherMap or WeatherAPI.com
  MAPBOX_ACCESS_TOKEN: "PASTE_MAPBOX_PUBLIC_TOKEN_HERE", // Optional: If using Mapbox GL instead of OSM

  // --- Copernicus Sentinel-2 Satellite Credentials ---
  COPERNICUS_CLIENT_ID: "PASTE_COPERNICUS_CLIENT_ID_HERE",
  COPERNICUS_CLIENT_SECRET: "PASTE_COPERNICUS_SECRET_HERE",
  SENTINEL_REFRESH_INTERVAL_DAYS: 5,

  // --- Edge Agronomic Math & Hardware Calibration ---
  SOIL_SENSOR_DRY_ADC: 3300,  // Sensor in dry air (~3200-3500)
  SOIL_SENSOR_WET_ADC: 1400,  // Sensor submerged in water (~1300-1600)
  
  // --- Smart Hysteresis & Safety Thresholds ---
  IRRIGATION_HYSTERESIS: {
    MOISTURE_LOW_TRIGGER: 25.0,  // Turn ON pump when moisture drops below this %
    MOISTURE_HIGH_TRIGGER: 60.0, // Turn OFF pump when moisture reaches or exceeds this %
    PERMANENT_WILTING_POINT: 15.0, // Critical wilting point for typical loam crops
    MAX_CONTINUOUS_RUN_SEC: 180, // 3 Minutes fail-safe auto-cutout limit
    SAFETY_COOLDOWN_SEC: 600,    // 10 Minutes cooldown lockout after safety cutout
  },

  // --- Vapor Pressure Deficit (VPD) Thresholds (kPa) ---
  VPD_THRESHOLDS: {
    LOW_UNDER_TRANSPIRATION: 0.40, // < 0.4 kPa: High humidity, mold hazard
    OPTIMAL_MIN: 0.40,             // 0.4 - 1.2 kPa: Ideal vegetative growth
    OPTIMAL_MAX: 1.20,
    MILD_STRESS_MAX: 1.60,         // 1.2 - 1.6 kPa: Moderate water pull
    SEVERE_STRESS: 1.60,           // > 1.6 kPa: Stomata close, heat stress
  },

  // --- Default Field Polygon (GeoJSON format: [Longitude, Latitude]) ---
  DEFAULT_FIELD_GEOJSON: {
    type: "Polygon",
    coordinates: [[
      [73.8567, 18.5204],
      [73.8580, 18.5204],
      [73.8580, 18.5215],
      [73.8567, 18.5215],
      [73.8567, 18.5204]
    ]]
  }
};
```

---

## 3. Liquid Glass Design System Specification

The application must implement a **Liquid Glass (Neu-Glassmorphic)** aesthetic. It feels fluid, ultra-modern, luminous, and tactile.

### Core Visual Principles
1. **Glassmorphic Multi-Layering**:
   - Translucent frosted glass layers with `backdrop-filter: blur(20px) saturate(190%)`.
   - Subtle specular highlight border: `1px solid rgba(255, 255, 255, 0.12)`.
   - Dynamic soft shadows with colored glow falloffs: `box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37), inset 0 0 1px 1px rgba(255, 255, 255, 0.1)`.
2. **Deep Obsidian & Fluid Mesh Background**:
   - Canvas background: Dark slate `#080d19` with ambient, animated radial gradient meshes (`#059669` emerald glow, `#0284c7` sky cyan glow, `#4f46e5` deep indigo).
3. **Chromatic & Iridescent Accents**:
   - **Emerald Vitality**: `#10b981` / `#34d399` (Healthy crops, optimal moisture, active pumps).
   - **Cyber Cyan**: `#06b6d4` / `#38bdf8` (Atmospheric humidity, NDWI water canopy, live sync).
   - **Radiant Amber**: `#f59e0b` / `#fbbf24` (Transpiration stress, wilting warnings, soil drying).
   - **Neon Rose / Coral**: `#f43f5e` / `#ef4444` (Fungal spore alert, safety cutout lockout).
4. **Organic Fluid Components**:
   - Rounded corners: `border-radius: 20px` on cards, `9999px` on floating pills and action docks.
   - Interactive hover transitions: `transform: translateY(-3px) scale(1.01)`, dynamic border illumination.
   - Fluid wave animations for soil moisture meters and liquid fill indicators.

---

## 4. Complete Feature Matrix (Website Parity)

The generated app must contain **every single feature** currently present across all SoilEdge website modules:

### 4.1 Executive Farm Command Dashboard
* **Field Switcher Dock**: Dropdown / pill selector allowing instant switching between registered farm plots (Field 1: North Plot, Field 2: Vineyard, etc.).
* **Live IoT Telemetry Cards (Soil Moisture + DHT11)**:
  * **Soil Moisture Card**: Live % value, circular or horizontal liquid progress wave, raw ADC display, sensor voltage (0–3.3V).
  * **Microclimate Card**: Ambient Temperature (°C) and Relative Humidity (%) with real-time comfortable range gauge.
  * **Vapor Pressure Deficit (VPD) Card**: Real-time calculated kPa with transpirational status badge (*Optimal*, *Under-transpiration*, *Severe Stress*).
  * **Dew Point & Fungal Disease Risk Card**: Magnus calculated $T_{dew}$, condensation margin $(T - T_{dew})$, risk classification (*LOW*, *MODERATE*, *HIGH Mold Alert*).
  * **Soil Depletion Rate Card**: Rolling moisture loss rate ($\Delta M / \Delta t$ in %/hr) with estimated hours remaining before the **15% crop wilting point**.
* **Live Actuator Dock (Smart Pump Remote Control)**:
  * Pump State: Glowing green `RUNNING` or grey `IDLE`.
  * Mode Switch: Toggle between `AUTOMATIC (Hysteresis)` and `MANUAL OVERRIDE`.
  * Manual Pulse Button: Trigger a 60-second watering pulse directly from UI.
  * Fail-Safe Cutout Banner: Shows countdown timer or red `LOCKOUT ENGAGED` if run timer exceeded 3 minutes.
* **Interactive GIS Map Component**:
  * Leaflet / Mapbox map displaying the farm boundary polygon in glowing emerald glass lines.
  * Node pin showing ESP32 status (Online / Last Seen pulse).
  * Satellite layer toggle: Normal Satellite vs. False-Color NDVI Overlay.
* **Microclimate Forecast Widget**: 7-day temperature, rainfall probability, and ET (evapotranspiration) outlook.
* **Live Automation Event Stream**: Real-time feed showing system actions (*"Pump started: Moisture dropped to 23.4%"*, *"Target reached: 60.1% pump stopped"*).

---

### 4.2 Smart Watering & Irrigation Hub
* **Hysteresis Dual-Threshold Controller**:
  * Visual dual-slider allowing farmers to customize the **Turn-ON limit** (e.g. 25%) and **Turn-OFF target** (e.g. 60%).
  * Real-time diagram illustrating hysteresis gap to explain how relay chatter is prevented.
* **Fail-Safe Safety Protection Panel**:
  * **Continuous Run Limiter**: Configurable cutoff timer (default 3 minutes).
  * **Cooldown Period**: 10-minute lockout timer to prevent motor overheating.
  * Manual Reset button to clear safety lockouts.
* **Soil Depletion & Wilting Simulator**:
  * Interactive graph showing moisture trend curve dipping toward the permanent wilting threshold.
  * Weather-adjusted moisture forecast (factors in ambient humidity, temperature, and VPD).
* **Volumetric Water Analytics**: Daily and weekly liters consumed, estimated cost savings compared to traditional flood irrigation.

---

### 4.3 Multispectral Satellite Crop Health (NDVI / NDWI)
* **Sentinel-2 L2A Ingestion Engine**:
  * Displays latest satellite acquisition date and cloud cover percentage.
  * Multi-band formula calculation:
    $$\text{NDVI} = \frac{\text{B08 (NIR)} - \text{B04 (Red)}}{\text{B08 (NIR)} + \text{B04 (Red)}}$$
    $$\text{NDWI} = \frac{\text{B08 (NIR)} - \text{B11 (SWIR)}}{\text{B08 (NIR)} + \text{B11 (SWIR)}}$$
* **Interactive Heatmaps**:
  * 5-Class NDVI Color Gradient:
    * `0.00 – 0.20`: Bare Soil / Rocks (Red/Brown)
    * `0.20 – 0.40`: Sparse / Stressed Vegetation (Amber)
    * `0.40 – 0.60`: Moderate Health (Yellow-Green)
    * `0.60 – 0.80`: Dense Healthy Canopy (Emerald Green)
    * `0.80 – 1.00`: Peak Biomass Vigor (Deep Vibrant Green)
* **NDWI Canopy Water Stress Map**: Blue-spectrum heatmap detecting internal leaf dehydration before physical wilting occurs.
* **Health Summary Index**: Overall field score (0–100) combining satellite NDVI and IoT ground moisture.

---

### 4.4 Smart Fertigation & Nutrition Advisory
* **Crop Growth Stage Tracker**: Select active crop (Wheat, Cotton, Rice, Maize, Tomato, Sugarcane) and vegetative stage (Seedling, Vegetative, Flowering, Yield Formation).
* **Soil Nutrition Status**:
  * Soil Moisture Availability Index.
  * Climate Transpiration Index (VPD based nutrient uptake capacity).
* **Targeted Fertigation Recommendations**:
  * Recommended N-P-K nutrient ratios tailored to current stage.
  * Recommended liquid organic fertilizer recipes (e.g., Jeevamrutha, seaweed extract).
  * Solenoid valve pulse scheduler (micro-fertigation pulses to prevent root burn).

---

### 4.5 AI Yield Prediction Engine
* **Harvest Yield Forecaster**:
  * Projects estimated yield in **Quintals per Hectare** or **Tons per Acre**.
  * Dynamic confidence interval bar (e.g. $42.5 \pm 3.2$ Q/Ha with 92% confidence).
* **Contributing Factor Breakdown**:
  * Weighted contribution chart: Satellite NDVI Biomass (40%), Soil Moisture Consistency (35%), Microclimate VPD Stress Days (25%).
* **Historical Benchmark Comparison**: Side-by-side comparison against regional average and previous season yields.
* **Yield Loss Mitigation Recommendations**: Actionable suggestions to boost yield before harvest window closes.

---

### 4.6 Multilingual Gemini Voice Assistant
* **Floating Liquid Glass Voice Widget**:
  * Accessible from any page via a floating glowing orb in the bottom-right corner.
  * Expands into an iridescent glass modal with animated voice waveform.
* **Multilingual Speech & Text**:
  * Supports English, Hindi (हिंदी), Marathi (मराठी), Gujarati (ગુજરાતી), and regional agrarian dialects.
  * Voice recording via Web Speech API / MediaRecorder + native browser Text-to-Speech audio reply.
* **Full Context-Aware AI Grounding**:
  * Automatically injects current field telemetry into Gemini prompt:
    * Current Soil Moisture, Temperature, Humidity, VPD, Dew Point.
    * Latest Pump Status and Hysteresis mode.
    * Latest Sentinel NDVI score.
  * Sample Queries Handled:
    * *"Why is the water pump running right now?"*
    * *"Is my wheat crop experiencing fungal risk?"*
    * *"How many hours until my soil reaches wilting point?"*
    * *"What is my predicted harvest yield?"*

---

### 4.7 Field Mapping, ESP32 Pairing & Authentication
* **JWT User Authentication**: Sleek liquid glass login and registration modal with password hashing and JWT token storage.
* **Field Boundary Polygon Creator**:
  * Interactive map tool to draw field boundaries by clicking vertices.
  * GeoJSON export and import support.
* **ESP32 Node Device Pairing**:
  * Form to register a new hardware device ID (e.g., `esp32-01`).
  * Generates secret device token with one-click copy button for Arduino IDE sketch configuration.

---

## 5. Backend API Integration Specification (Verified APK & Web Endpoints)

The mobile APK and web client communicate with the FastAPI backend using standard REST endpoints with JSON payloads:

### Complete Endpoint Directory (All 19 FastAPI Routes)

| Category | Method | Exact Endpoint Path | Purpose / Description | Headers / Auth |
|---|---|---|---|---|
| **Server** | `GET` | `/api/health` | Backend liveness probe & DB connection check | None |
| **Auth** | `POST` | `/api/auth/register` | Register new user (`email`, `password`, `full_name`) $\rightarrow$ returns JWT | `Content-Type: application/json` |
| **Auth** | `POST` | `/api/auth/login-json` | Mobile JSON login (`email`, `password`) $\rightarrow$ returns JWT `access_token` | `Content-Type: application/json` |
| **Auth** | `POST` | `/api/auth/login` | OAuth2 form login (`username`, `password`) | `application/x-www-form-urlencoded` |
| **Auth** | `GET` | `/api/auth/me` | Fetch authenticated farmer profile (`id`, `email`, `full_name`) | `Authorization: Bearer <token>` |
| **Fields** | `GET` | `/api/fields` | List all user fields with last action event & device online status | `Authorization: Bearer <token>` |
| **Fields** | `POST` | `/api/fields` | Create new field with GeoJSON polygon (`name`, `crop_type`, `polygon`) | `Authorization: Bearer <token>` |
| **Fields** | `GET` | `/api/fields/{field_id}` | Fetch field metadata, boundary polygon & GPS coords | `Authorization: Bearer <token>` |
| **Fields** | `PUT` / `PATCH` | `/api/fields/{field_id}` | Update field details (`name`, `crop_type`, `planting_date`, `polygon`) | `Authorization: Bearer <token>` |
| **Fields** | `DELETE` | `/api/fields/{field_id}` | Delete a field and cascade unlinks | `Authorization: Bearer <token>` |
| **Data** | `GET` | `/api/fields/{field_id}/readings/latest` | **Latest live sensor telemetry** (`moisture`, `temperature`, `humidity`) | `Authorization: Bearer <token>` |
| **Data** | `GET` | `/api/fields/{field_id}/readings` | Historical telemetry series (Query: `?limit=500&from=...&to=...`) | `Authorization: Bearer <token>` |
| **Data** | `GET` | `/api/fields/{field_id}/events` | Automation events & pump history (Query: `?limit=200`) | `Authorization: Bearer <token>` |
| **Health** | `GET` | `/api/fields/{field_id}/health` | **Combined Health Score**, status verdict, NDVI & soil context | `Authorization: Bearer <token>` |
| **Health** | `GET` | `/api/fields/{field_id}/satellite` | Sentinel-2 multispectral NDVI/NDWI observations list (`?limit=90`) | `Authorization: Bearer <token>` |
| **Health** | `GET` | `/api/fields/{field_id}/health/trend` | Historical health scores & NDVI trends for charting (`?days=90`) | `Authorization: Bearer <token>` |
| **Health** | `GET` | `/api/fields/{field_id}/satellite/raster/{layer_type}` | **Live Sentinel-2 PNG Raster Overlay** (`ndvi`, `ndwi`, `true_color`) | `Authorization: Bearer <token>` |
| **Health** | `POST` | `/api/fields/{field_id}/satellite/refresh`| Trigger on-demand Sentinel-2 satellite observation pull | `Authorization: Bearer <token>` |
| **Devices**| `POST` | `/api/devices/register` | Register ESP32 field node (`device_id`, `name`, `field_id`) $\rightarrow$ returns token | `Authorization: Bearer <token>` |
| **Devices**| `POST` | `/api/devices/{device_pk}/link` | Link / unlink device to field (`field_id: int \| null`) | `Authorization: Bearer <token>` |
| **Devices**| `GET` | `/api/devices` | List registered ESP32 nodes and online status | `Authorization: Bearer <token>` |
| **Edge** | `POST` | `/api/telemetry` | ESP32 hardware telemetry ingestion | `Authorization: Bearer <device_token>` |
| **Voice** | `POST` | `/api/voice/chat` | Multilingual Gemini Voice Assistant query (`text`, `field_id`) | `Authorization: Bearer <token>` (optional) |
| **Model** | `GET` | `/api/model/info` | Edge Decision Tree AI metadata & accuracy report | `Authorization: Bearer <token>` |
| **Model** | `POST` | `/api/model/score` | Re-score moisture & temp on server (`moisture`, `temperature`) | `Authorization: Bearer <token>` |

---

### 📱 Android APK Networking & Setup Rules

When packaging the app into an Android APK (via Flutter, React Native, Capacitor, or WebView wrapper), note these critical requirements:

1. **Host Address Configuration**:
   * **Android Emulator**: Use `http://10.0.2.2:8000` (points to the developer host PC).
   * **Physical Android Device (Wi-Fi)**: Use your local IP: `http://10.235.221.52:8000` (ensure PC firewall allows incoming traffic on port 8000).
   * **Production Cloud**: Use `https://your-api-domain.com`.
   * **⚠️ Never use `http://localhost:8000` inside an APK**, because on Android `localhost` refers to the mobile phone itself!

2. **Android Cleartext HTTP Traffic**:
   Because the local development backend uses `http://` (not `https://`), add the following to `android/app/src/main/AndroidManifest.xml`:
   ```xml
   <application
       android:usesCleartextTraffic="true"
       ... >
   ```
3. **Required Android Permissions**:
   ```xml
   <uses-permission android:name="android.permission.INTERNET" />
   <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
   <uses-permission android:name="android.permission.RECORD_AUDIO" /> <!-- For Voice Assistant -->
   ```

---

### 📦 Complete Request & Response Schemas

#### 1. Authentication (`POST /api/auth/login-json`)
```json
// Request Body
{
  "email": "farmer@example.com",
  "password": "SecretPassword123"
}

// Response (200 OK)
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 604800,
  "user": {
    "id": 1,
    "email": "farmer@example.com",
    "full_name": "Ramesh Patil",
    "created_at": "2026-09-10T08:00:00Z"
  }
}
```

#### 2. Field Registration (`POST /api/fields`)
```json
// Request Body
{
  "name": "North Field - Wheat Plot",
  "crop_type": "Wheat",
  "planting_date": "2026-11-15",
  "lat": 18.5204,
  "lon": 73.8567,
  "polygon": {
    "type": "Polygon",
    "coordinates": [[
      [73.8567, 18.5204],
      [73.8580, 18.5204],
      [73.8580, 18.5215],
      [73.8567, 18.5215],
      [73.8567, 18.5204]
    ]]
  }
}
```

#### 3. ESP32 Node Registration (`POST /api/devices/register`)
```json
// Request Body
{
  "device_id": "esp32-01",
  "name": "Field 1 Root Node",
  "field_id": 1
}

// Response (201 Created) — Plaintext token is returned ONLY once!
{
  "id": 1,
  "device_id": "esp32-01",
  "name": "Field 1 Root Node",
  "field_id": 1,
  "last_seen": null,
  "created_at": "2026-09-10T08:30:00Z",
  "token": "d7a4b89f2e1c45a0b987654321fedcba0123456789abcdef"
}
```

#### 4. ESP32 Hardware Telemetry Ingestion (`POST /api/telemetry`)
* **Header**: `Authorization: Bearer <device_token>` or `X-Device-Token: <device_token>`
```json
// Request Payload (from ESP32)
{
  "device_id": "esp32-01",
  "moisture": 24.5,
  "temperature": 28.4,
  "humidity": 62.0,
  "pump": true,
  "fertilizer": false,
  "action_name": "HYSTERESIS_IRRIGATION_ON",
  "timestamp": "2026-09-10T10:00:00Z"
}

// Response (201 Created)
{
  "ok": true,
  "reading_id": 142,
  "event_id": 89,
  "field_id": 1
}
```

#### 5. Combined Field Health Score (`GET /api/fields/{field_id}/health`)
```json
// Response (200 OK)
{
  "field_id": 1,
  "status": "healthy",
  "reason": "NDVI 0.68 within optimal range for vegetative wheat stage",
  "ndvi": 0.68,
  "ndwi": 0.22,
  "cloud_pct": 4.2,
  "observed_at": "2026-09-08",
  "soil": {
    "moisture": 48.2,
    "temperature": 27.5,
    "humidity": 64.0,
    "timestamp": "2026-09-10T10:00:00"
  }
}
```

#### 6. Multilingual Gemini Voice Chat (`POST /api/voice/chat`)
```json
// Request Payload
{
  "text": "मेरी गेहूं की फसल की नमी कैसी है?",
  "field_id": 1,
  "moisture": 24.5,
  "temperature": 28.4,
  "humidity": 62.0
}

// Response (200 OK)
{
  "answer": "आपकी मिट्टी की नमी 24.5% है जो न्यूनतम 25% सीमा से कम है। सिंचाई पंप स्वचालित रूप से चालू कर दिया गया है।",
  "context_used": {
    "field_name": "North Field - Wheat Plot",
    "moisture": 24.5,
    "humidity": 62.0,
    "temperature": 28.4,
    "source": "live_database"
  },
  "api_key_used": "primary",
  "rate_limit_remaining": 49
}
```

#### 7. On-Chip Decision Tree Model Scoring (`POST /api/model/score`)
```json
// Request Payload
{
  "temperature": 29.5,
  "moisture": 18.2,
  "humidity": 55.0
}

// Response (200 OK)
{
  "action": 1,
  "action_name": "Moisture Low - Irrigation Required",
  "pump": true,
  "fertilizer": false
}
```

---

## 6. Ready-to-Use Liquid Glass CSS Tokens & Components

Inject these CSS tokens into the application's root stylesheet to achieve the authentic Liquid Glass visual finish:

```css
:root {
  /* Canvas & Mesh Palette */
  --bg-canvas: #060a12;
  --bg-gradient: radial-gradient(circle at 20% 15%, rgba(16, 185, 129, 0.12) 0%, transparent 40%),
                 radial-gradient(circle at 80% 80%, rgba(6, 182, 212, 0.10) 0%, transparent 45%),
                 radial-gradient(circle at 50% 50%, rgba(15, 23, 42, 0.95) 0%, #060a12 100%);

  /* Liquid Glass Surfaces */
  --glass-surface: rgba(18, 26, 43, 0.60);
  --glass-surface-hover: rgba(28, 39, 64, 0.75);
  --glass-surface-active: rgba(35, 49, 80, 0.85);
  --glass-border: rgba(255, 255, 255, 0.12);
  --glass-border-glow: rgba(56, 189, 248, 0.35);

  /* Shadows & Specular Lights */
  --glass-blur: blur(24px) saturate(190%);
  --glass-shadow: 0 12px 40px 0 rgba(0, 0, 0, 0.45), inset 0 1px 1px 0 rgba(255, 255, 255, 0.15);
  --glass-glow-emerald: 0 0 25px rgba(16, 185, 129, 0.35);
  --glass-glow-cyan: 0 0 25px rgba(6, 182, 212, 0.35);
  --glass-glow-amber: 0 0 25px rgba(245, 158, 11, 0.35);
  --glass-glow-rose: 0 0 25px rgba(244, 63, 94, 0.35);

  /* Functional Accents */
  --accent-emerald: #10b981;
  --accent-cyan: #06b6d4;
  --accent-sky: #38bdf8;
  --accent-amber: #f59e0b;
  --accent-rose: #f43f5e;
  --text-primary: #f8fafc;
  --text-secondary: #94a3b8;
  --text-tertiary: #64748b;
}

/* Base Body Background */
body {
  background: var(--bg-canvas);
  background-image: var(--bg-gradient);
  background-attachment: fixed;
  color: var(--text-primary);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", sans-serif;
  margin: 0;
  padding: 0;
  min-height: 100vh;
}

/* Master Liquid Glass Card */
.liquid-glass-card {
  background: var(--glass-surface);
  backdrop-filter: var(--glass-blur);
  -webkit-backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
  border-radius: 20px;
  padding: 24px;
  transition: all 0.35s cubic-bezier(0.16, 1, 0.3, 1);
  position: relative;
  overflow: hidden;
}

.liquid-glass-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.35), transparent);
}

.liquid-glass-card:hover {
  background: var(--glass-surface-hover);
  border-color: var(--glass-border-glow);
  transform: translateY(-4px);
  box-shadow: 0 16px 48px 0 rgba(0, 0, 0, 0.55), inset 0 1px 2px 0 rgba(255, 255, 255, 0.25);
}

/* Floating Navigation Dock */
.liquid-dock {
  background: rgba(15, 23, 42, 0.70);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
  border-radius: 9999px;
  padding: 8px 16px;
  display: flex;
  align-items: center;
  gap: 8px;
}

/* Status Badges */
.glass-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 9999px;
  font-size: 12px;
  font-weight: 600;
  backdrop-filter: blur(8px);
}

.badge-optimal {
  background: rgba(16, 185, 129, 0.15);
  color: #34d399;
  border: 1px solid rgba(16, 185, 129, 0.3);
  box-shadow: var(--glass-glow-emerald);
}

.badge-warning {
  background: rgba(245, 158, 11, 0.15);
  color: #fbbf24;
  border: 1px solid rgba(245, 158, 11, 0.3);
  box-shadow: var(--glass-glow-amber);
}

.badge-danger {
  background: rgba(244, 63, 94, 0.15);
  color: #f87171;
  border: 1px solid rgba(244, 63, 94, 0.3);
  box-shadow: var(--glass-glow-rose);
}
```

---

## 7. AI Studio Generation Prompt (Copy & Paste)

> 💡 **How to Use**: Copy the prompt below and paste it directly into **Google AI Studio**, **Claude 3.7 Sonnet**, or your preferred AI code builder to generate the full working application!

```text
You are an expert full-stack developer and world-class UI/UX designer.
Create a complete, responsive, single-page application for "SoilEdge" — a next-generation Smart Agriculture & IoT Field Station platform.

AESTHETIC REQUIREMENTS:
- Design System: Ultra-premium "Liquid Glass" (Neu-Glassmorphism).
- Background: Deep obsidian (#060a12) with fluid ambient radiant gradient orbs (#10b981 emerald, #06b6d4 cyan, #4f46e5 indigo).
- Cards: backdrop-filter: blur(24px) saturate(190%), border: 1px solid rgba(255,255,255,0.12), soft inner specular highlight, smooth hover lifts.
- Floating glass dock navigation bar with glowing icons and pill tabs.
- Typography: Clean modern sans-serif (Inter or system-ui), sharp high-contrast numbers, luminous color-coded status badges.

CONFIGURATION & API CREDENTIALS SECTION:
Include a dedicated, fully-editable JS configuration object at the top of the script:
const SOIL_EDGE_CONFIG = {
  BACKEND_BASE_URL: "http://localhost:8000",
  USER_JWT_TOKEN: "YOUR_JWT_TOKEN",
  DEVICE_ID: "esp32-01",
  ACTIVE_FIELD_ID: 1,
  GEMINI_API_KEY: "YOUR_GEMINI_API_KEY",
  IRRIGATION_HYSTERESIS: { MOISTURE_LOW_TRIGGER: 25.0, MOISTURE_HIGH_TRIGGER: 60.0, MAX_CONTINUOUS_RUN_SEC: 180 },
  DEFAULT_FIELD_GEOJSON: { type: "Polygon", coordinates: [[[73.8567, 18.5204], [73.8580, 18.5204], [73.8580, 18.5215], [73.8567, 18.5215], [73.8567, 18.5204]]] }
};

EDGE AGRONOMIC MATH FORMULAS TO IMPLEMENT:
1. Dew Point (°C) via Magnus Formula:
   gamma = (17.27 * T) / (237.7 + T) + Math.log(RH / 100);
   Tdew = (237.7 * gamma) / (17.27 - gamma);
   Margin = T - Tdew; (If Margin < 2.5°C -> High Mold/Fungal Risk)
2. Vapor Pressure Deficit (VPD in kPa):
   VPsat = 0.61078 * Math.exp((17.27 * T) / (T + 237.3));
   VPair = VPsat * (RH / 100);
   VPD = VPsat - VPair; (Optimal: 0.40 - 1.20 kPa, Stress > 1.60 kPa)
3. Soil Moisture Depletion Rate:
   Rate = (Moisture_previous - Moisture_current) / (time_hours);
   HoursToWilting = (Moisture_current - 15.0) / Rate;

FEATURES TO IMPLEMENT IN TABS/VIEWS:
1. Executive Dashboard:
   - Live Telemetry Cards: Soil Moisture % (with liquid wave animation), Ambient Temp °C, Relative Humidity %.
   - Edge Math Analytics: Vapor Pressure Deficit (VPD in kPa) with stress badge, Dew Point (°C) with Fungal Mold risk badge, Soil Depletion Rate (%/hr) and hours remaining to Wilting Point (15%).
   - Actuator Remote Control: Pump status indicator (RUNNING/IDLE), Manual 60s Pulse button, Hysteresis Auto-Mode toggle, Fail-Safe 3-minute cutoff timer and 10-minute cooldown lockout indicator.
   - Interactive GIS Field Map: Leaflet map displaying field polygon, ESP32 node marker, and layer toggle for Live Sentinel-2 Raster Overlay (/api/fields/{id}/satellite/raster/{layer_type}).
   - 7-Day Microclimate Weather Forecast widget.
   - Live Automation Activity Feed.

2. Smart Watering Hub:
   - Interactive dual-slider to customize Hysteresis thresholds (Turn-ON < 25%, Turn-OFF >= 60%).
   - Fail-Safe Safety Protection panel with real-time countdown timer.
   - Dynamic soil moisture depletion curve forecasting exact time to wilting point.
   - Volumetric water analytics and cost savings calculator.

3. Satellite Crop Health (NDVI / NDWI):
   - Sentinel-2 multi-spectral NDVI canopy vigor heatmap (5-zone color gradient from bare soil to dense biomass).
   - NDWI canopy moisture stress heatmap.
   - Composite Health Index score (0-100) combining satellite and soil moisture data.
   - On-demand satellite refresh button calling POST /api/fields/{id}/satellite/refresh.

4. Smart Fertilizer Advisory:
   - Crop selector (Wheat, Cotton, Rice, Maize, Tomato, Sugarcane) and growth stage selector.
   - Targeted N-P-K nutrient ratios and liquid organic fertilizer recipes.
   - Micro-fertigation solenoid pulse schedule.

5. AI Yield Prediction Engine:
   - Projected harvest yield in Quintals/Hectare with dynamic confidence intervals.
   - Contributing factor breakdown: Satellite NDVI Biomass (40%), Soil Moisture (35%), Microclimate VPD (25%).
   - Historical benchmark comparison and actionable mitigation tips.

6. Multilingual Gemini Voice Assistant:
   - Floating liquid glass orb in bottom-right corner expanding into an interactive voice/chat modal.
   - Language support for Hindi (हिंदी), Marathi (मराठी), and English with automatic language detection.
   - Full context grounding: automatically injects live soil moisture, temp, humidity, VPD, and pump status into questions.
   - Web Speech API voice input and Text-to-Speech audio response.

7. ESP32 Node Device Pairing & Settings Modal:
   - Form to register new ESP32 device ID, generating secret device token with one-click copy for Arduino sketch.

RESILIENCE & OFFLINE FALLBACK:
If the FastAPI backend is not running or endpoints return an error, the application MUST automatically switch into an interactive Simulation / Fallback mode with oscillating realistic sensor readings so all tabs, gauges, charts, and voice assistant features remain 100% interactive!
```

---

## 8. Krishinayan Precision Decision-Support & AI Studio v4 Master Specification (Aligned to Verified Hardware)

### Top 4 Research-Grade Intelligence Engines (Implemented in FastAPI)
1. **Satellite–IoT Data Fusion (`GET /api/fields/{id}/fusion`):** Correlates Sentinel-2 NDVI/NDWI with ESP32 soil moisture, temperature, humidity, EC, and NPK across spatial management zones (Zone A, Zone B, Zone C) and renders zone-level stress GeoJSON on Leaflet maps (distinguishing `water_stress` vs `non_water_stress` biotic/nutrient stress).
2. **Explainable AI Recommendations (`GET /api/fields/{id}/recommendations/explainable`):** Generates evidence-backed verdicts with exact sensor/satellite/weather thresholds, `confidence` (`High`/`Moderate`/`Low`), `missing_data_warnings`, and Hindi + English explanations (using 3-key Gemini `429` failover pool when enabled).
3. **Weather-Aware Smart Irrigation (`GET /api/fields/{id}/irrigation-decision`, `POST /api/fields/{id}/irrigation-confirm`):** Combines soil moisture triggers, Open-Meteo 72h rainfall forecast, and FAO-56 Penman-Monteith ET0 (`DELAY_RAIN_EXPECTED` vs `IRRIGATE_HIGH_PRIORITY`), enforcing explicit farmer confirmation before queuing ESP32 `GPIO 23` pump actuation and logging `AutomationEvent`.
4. **Historical Crop Health & Anomaly Detection (`GET /api/fields/{id}/anomalies`):** Tracks historical NDVI, NDWI, soil moisture, temperature, and EC in SQLite/PostgreSQL to flag sudden NDVI reversals, combined NDVI+moisture declines, thermal spikes, and salinity breaches.

*(Scope discipline: Keep this focused on verified agricultural data — do NOT add blockchain, multi-agent swarms, custom LLM training, or drone pipelines.)*

### Verified Hardware Pinout (Replaces Legacy Diagram Pins for ESP32 Node)
- **Single 5V Relay (`GPIO 23`):** K1 Water Pump / DC Motor (active-LOW, 180s continuous watchdog + 600s lockout). *No physical relay on `GPIO 22`.*
- **Built-in LED (`GPIO 2`):** Mirrors pump relay state (`HIGH` = ON).
- **HW-103 Soil Moisture (`GPIO 35`, ADC1):** Direct 3.3V analog (`3300` dry → `1400` wet).
- **DHT11 Temp & Humidity (`GPIO 4`):** Direct 3.3V digital.
- **Turbidity Probe (`GPIO 34`, ADC1):** Direct 3.3V analog, PCB switch on `A`, no external resistor divider (`TURB_DIVIDER_RATIO = 1.0`, `2.80V` clear → `1.60V` muddy).
- **YF-S201 Flow Sensor (`GPIO 27`):** Direct 3.3V with internal `INPUT_PULLUP` (`7.5` pulses/s per L/min).
- **7-in-1 NPK RS485 Probe (`12V`) + MAX485 (`3.3V`):** `RO → GPIO 16 (RX2)`, `DI → GPIO 17 (TX2)`, `RE → GPIO 18`, `DE → GPIO 19` (auto-detects `4800`/`9600` bps and contiguous/scattered Modbus maps).

### AI Studio PWA / React-Express Target Architecture Highlights
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, `vite-plugin-pwa`, mobile-first Light High-Clarity Palettes (`Garden #059669`, `Terracotta #C26D45`, `Nordic #0284C7`), zero horizontal overflow (`overflow-x: clip`, `min-w-0`), 5 views (`Monitor`, `Automation & Edge`, `Crop Vision`, `Voice AI — Sprout`, `Hardware Setup`).
- **Gemini Key Isolation & Queue:** Never import `@google/genai` into browser client files; keep all Gemini calls server-side behind `/api/voice/*` & `/api/fields/*/disease-detect` using the 3-key `429` failover queue (`GEMINI_API_KEY`, `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`), managed safely in Settings via `GET/POST /api/settings/gemini-queue` and `POST /api/settings/gemini-test`.
- **Voice Schedule CRUD & Persistent DB History:** Support creating, updating, pausing, resuming, and deleting recurring irrigation schedules over Voice/Text (`POST /api/voice/chat` ↔ `/api/fields/{id}/schedules`), persistent Crop Vision history (`GET /api/fields/{id}/disease-history`), and server-synced Agent Memory (`/api/voice/memories/{id}`).
- **16 Indian ICAR Crop Presets:** Tomato, Wheat, Rice/Paddy, Cotton, Sugarcane, Maize, Potato, Chilli, Onion, Chickpea/Chana, Mustard, Groundnut, Soybean, Banana, Mango, Grapes.
- **Reference Web/PWA Farmer App:** Served directly at `/app.html` (`frontend/app.html`) with local SVG visuals (`assets/crop-hero.svg`, `assets/leaf-vision-guide.svg`, `assets/esp32-relay-guide.svg`).


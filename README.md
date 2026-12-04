---
title: Krishi Smart Agriculture Platform
emoji: 🌾
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: 4.44.0
app_file: app.py
pinned: false
license: mit
short_description: AI-Powered Crop Health Monitoring with Satellite Data
hardware: zero-a10g
---

# 🌾 Krishi - Smart Agriculture Platform

AI-powered smart agriculture platform with real-time satellite monitoring, IoT integration, and precision farming insights.

## 🚀 Features

- **🛰️ Satellite Monitoring**: Real-time NDVI & NDWI analysis using Copernicus Sentinel-2 L2A data
- **📊 Crop Health Analysis**: AI-powered vegetation health and water stress detection
- **💧 Smart Irrigation**: Automated watering based on soil moisture and weather data
- **🌱 Precision Fertilization**: Optimize nutrient application with ML recommendations
- **📈 Yield Prediction**: Machine learning-based crop yield forecasting
- **🗣️ Voice Assistant**: Multi-language voice control (Hindi & English)
- **📱 IoT Integration**: ESP32 sensor data streaming
- **🌙 Dark Mode**: Beautiful dark theme support
- **📥 Data Export**: CSV/JSON export and satellite image downloads

## 🎯 Quick Start

### Online Access

Visit the deployed Space: [https://huggingface.co/spaces/Swippe/krishinayan](https://huggingface.co/spaces/Swippe/krishinayan)

### Local Development

```bash
# Clone the repository
git clone https://huggingface.co/spaces/Swippe/krishinayan
cd krishinayan

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp backend/.env.example backend/.env
# Edit backend/.env with your Copernicus credentials

# Run the application
python app.py
```

Access the app at:
- Gradio UI: http://localhost:7860/gradio
- Dashboard: http://localhost:7860/dashboard
- API Docs: http://localhost:7860/docs

## 📡 Copernicus Setup

To enable real satellite data:

1. Create account at [Copernicus Data Space](https://dataspace.copernicus.eu/)
2. Generate OAuth credentials in Dashboard → User Settings
3. Add to `backend/.env`:
```env
COPERNICUS_CLIENT_ID=your_client_id
COPERNICUS_CLIENT_SECRET=your_secret
```

## 🗺️ Usage

### 1. Dashboard
- View live sensor data from your fields
- Monitor soil moisture, temperature, humidity
- Control irrigation and fertilizer systems

### 2. Crop Health Maps
- Interactive Leaflet maps with NDVI/NDWI overlays
- Draw field boundaries or import GeoJSON
- Download satellite imagery

### 3. API Integration

```python
import requests

# Login
response = requests.post("https://your-space.hf.space/api/auth/login", json={
    "email": "farmer@example.com",
    "password": "password123"
})
token = response.json()["access_token"]

# Get satellite data
headers = {"Authorization": f"Bearer {token}"}
satellite_data = requests.get(
    "https://your-space.hf.space/api/fields/1/satellite",
    headers=headers
).json()

print(f"NDVI: {satellite_data[0]['ndvi']}")
print(f"NDWI: {satellite_data[0]['ndwi']}")
```

## 🏗️ Architecture

```
├── app.py                 # Main Gradio application
├── backend/
│   ├── app/
│   │   ├── main.py       # FastAPI application
│   │   ├── models.py     # SQLAlchemy models
│   │   ├── routers/      # API endpoints
│   │   └── services/     # Business logic
│   │       └── sentinel.py  # Satellite data service
├── frontend/
│   ├── dashboard.html
│   ├── crop-health.html
│   └── js/config.js
└── docs/                 # Build documentation
```

## 🛠️ Technology Stack

- **Backend**: FastAPI, SQLAlchemy, Python 3.11+
- **Frontend**: HTML/CSS/JS, Leaflet.js, Chart.js
- **UI**: Gradio 4.44.0
- **Satellite**: Copernicus Sentinel Hub, rasterio
- **IoT**: ESP32, MicroPython
- **AI**: Google Gemini API
- **Database**: SQLite (dev), PostgreSQL (prod)

## 📊 API Endpoints

### Authentication
- `POST /api/auth/register` - Create account
- `POST /api/auth/login` - Login

### Fields
- `GET /api/fields` - List fields
- `POST /api/fields` - Create field
- `PUT /api/fields/{id}` - Update field

### Satellite
- `GET /api/fields/{id}/satellite` - Get observations
- `GET /api/fields/{id}/satellite/raster/ndvi` - NDVI map
- `POST /api/fields/{id}/satellite/refresh` - Refresh data

### Health
- `GET /api/fields/{id}/health` - Current health
- `GET /api/fields/{id}/health/trend` - Trend data

## 🧪 Testing

Real satellite data verified:
- NDVI: 0.096 (Punjab, India - October 2024)
- NDWI: -0.111
- Source: Copernicus Sentinel-2 L2A

## 🤝 Contributing

Contributions welcome! Please read our contributing guidelines.

## 📄 License

MIT License - See LICENSE file

## 🙏 Acknowledgments

- Copernicus Data Space Ecosystem for satellite data
- European Space Agency (ESA) for Sentinel-2 mission
- Hugging Face for Spaces platform

## 📞 Contact

- Email: support@krishi.com
- GitHub: https://github.com/krishi/platform
- Website: https://krishi.com

---

Made with ❤️ for farmers worldwide 🌾

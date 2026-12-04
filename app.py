"""
Krishi Smart Agriculture Platform - Hugging Face Deployment
Main Gradio app for serving the full-stack application
"""
import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
import sys
import os
from pathlib import Path
import threading

# Add backend to path
backend_path = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_path))

# Import FastAPI app from backend
from backend.app.main import app as fastapi_app

# Create Gradio interface
def create_gradio_interface():
    """Create the Gradio UI for the application"""
    
    with gr.Blocks(
        title="Krishi - Smart Agriculture Platform",
        theme=gr.themes.Soft(
            primary_hue="green",
            secondary_hue="blue",
        ),
        css="""
        .container { max-width: 1400px; margin: auto; }
        .header { text-align: center; padding: 2rem; background: linear-gradient(135deg, #2E7D32, #43A047); color: white; border-radius: 12px; margin-bottom: 2rem; }
        .feature-card { border: 1px solid #e0e0e0; border-radius: 12px; padding: 1.5rem; margin: 1rem 0; }
        """
    ) as demo:
        
        gr.HTML("""
            <div class="header">
                <h1>🌾 Krishi - Smart Agriculture Platform</h1>
                <p style="font-size: 1.2rem; margin-top: 0.5rem;">
                    AI-Powered Crop Health Monitoring with Satellite NDVI/NDWI Analysis
                </p>
            </div>
        """)
        
        with gr.Tabs():
            with gr.Tab("🏠 Home"):
                gr.Markdown("""
                ## Welcome to Krishi Smart Agriculture Platform
                
                Krishi is a comprehensive smart agriculture platform that provides:
                
                - 🛰️ **Real-time Satellite Monitoring** - NDVI & NDWI analysis using Copernicus Sentinel-2 data
                - 📊 **Crop Health Analysis** - AI-powered insights on vegetation health and water stress
                - 💧 **Smart Irrigation** - Automated watering based on soil moisture and weather data
                - 🌱 **Precision Fertilization** - Optimize nutrient application
                - 📈 **Yield Prediction** - ML-based crop yield forecasting
                - 🗣️ **Voice Assistant** - Multi-language voice control for farmers
                
                ### Getting Started
                
                1. Click on "Dashboard" tab to access the full web application
                2. Create an account or login to start monitoring your fields
                3. Add your field boundaries using the interactive map
                4. Connect your ESP32 devices for real-time sensor data
                
                ### Technology Stack
                
                - **Backend**: FastAPI + Python
                - **Frontend**: HTML/CSS/JavaScript with Leaflet.js
                - **Satellite Data**: Copernicus Sentinel Hub API
                - **IoT**: ESP32 with soil sensors
                - **AI**: Gemini API for voice assistant
                """)
                
                with gr.Row():
                    gr.HTML("""
                        <div class="feature-card">
                            <h3>🛰️ Satellite Data</h3>
                            <p>Real Copernicus Sentinel-2 L2A imagery with 10m resolution</p>
                            <ul>
                                <li>NDVI: Vegetation health index</li>
                                <li>NDWI: Water stress detection</li>
                                <li>5-day revisit frequency</li>
                                <li>Cloud filtering with SCL band</li>
                            </ul>
                        </div>
                    """)
                    
                    gr.HTML("""
                        <div class="feature-card">
                            <h3>📊 Real-time Monitoring</h3>
                            <p>Live sensor data from your fields</p>
                            <ul>
                                <li>Soil moisture & temperature</li>
                                <li>Air humidity</li>
                                <li>Water flow & turbidity</li>
                                <li>ESP32 IoT integration</li>
                            </ul>
                        </div>
                    """)
                    
                    gr.HTML("""
                        <div class="feature-card">
                            <h3>🤖 AI-Powered</h3>
                            <p>Machine learning insights</p>
                            <ul>
                                <li>Crop health predictions</li>
                                <li>Disease detection</li>
                                <li>Yield forecasting</li>
                                <li>Voice assistant (Hindi & English)</li>
                            </ul>
                        </div>
                    """)
            
            with gr.Tab("🌾 Dashboard"):
                gr.HTML("""
                    <div style="text-align: center; padding: 2rem;">
                        <h2>Access Full Dashboard</h2>
                        <p style="margin: 1rem 0;">Click the button below to open the full web application</p>
                        <a href="/dashboard" target="_blank" style="
                            display: inline-block;
                            padding: 1rem 2rem;
                            background: linear-gradient(135deg, #2E7D32, #43A047);
                            color: white;
                            text-decoration: none;
                            border-radius: 50px;
                            font-weight: bold;
                            font-size: 1.1rem;
                            margin: 1rem;
                        ">
                            🚀 Open Dashboard
                        </a>
                    </div>
                    <iframe src="/dashboard" width="100%" height="800" style="border: 1px solid #ddd; border-radius: 12px;"></iframe>
                """)
            
            with gr.Tab("🗺️ Crop Health Maps"):
                gr.HTML("""
                    <div style="text-align: center; padding: 2rem;">
                        <h2>NDVI & NDWI Satellite Maps</h2>
                        <p style="margin: 1rem 0;">Interactive satellite imagery with real-time crop health analysis</p>
                        <a href="/crop-health" target="_blank" style="
                            display: inline-block;
                            padding: 1rem 2rem;
                            background: linear-gradient(135deg, #1565C0, #1E88E5);
                            color: white;
                            text-decoration: none;
                            border-radius: 50px;
                            font-weight: bold;
                            font-size: 1.1rem;
                            margin: 1rem;
                        ">
                            🛰️ View Maps
                        </a>
                    </div>
                    <iframe src="/crop-health" width="100%" height="800" style="border: 1px solid #ddd; border-radius: 12px;"></iframe>
                """)
            
            with gr.Tab("📊 API Documentation"):
                gr.Markdown("""
                ## API Endpoints
                
                ### Authentication
                - `POST /api/auth/register` - Create new account
                - `POST /api/auth/login` - Login and get JWT token
                
                ### Fields Management
                - `GET /api/fields` - List all fields
                - `POST /api/fields` - Create new field
                - `PUT /api/fields/{id}` - Update field
                - `DELETE /api/fields/{id}` - Delete field
                
                ### Satellite Data
                - `GET /api/fields/{id}/satellite` - Get satellite observations
                - `GET /api/fields/{id}/satellite/raster/ndvi` - Get NDVI map image
                - `GET /api/fields/{id}/satellite/raster/ndwi` - Get NDWI map image
                - `POST /api/fields/{id}/satellite/refresh` - Refresh satellite data
                
                ### Health Analysis
                - `GET /api/fields/{id}/health` - Get current health status
                - `GET /api/fields/{id}/health/trend` - Get health trend chart data
                
                ### Sensor Data
                - `GET /api/fields/{id}/readings/latest` - Latest sensor reading
                - `GET /api/fields/{id}/readings` - Historical readings
                - `POST /api/telemetry` - Submit IoT sensor data
                
                ### Interactive API Docs
                - [Swagger UI](/docs) - Interactive API documentation
                - [ReDoc](/redoc) - Alternative API documentation
                
                ## Example Usage
                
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
                """)
            
            with gr.Tab("ℹ️ About"):
                gr.Markdown("""
                ## About Krishi Platform
                
                **Version:** 1.0.0  
                **Last Updated:** November 26, 2026  
                **Developer:** Krishi Team  
                
                ### Features Implemented
                
                ✅ Real-time satellite NDVI/NDWI monitoring  
                ✅ Copernicus Sentinel-2 L2A integration  
                ✅ Interactive Leaflet maps with polygon drawing  
                ✅ ESP32 IoT sensor integration  
                ✅ Smart irrigation automation  
                ✅ Precision fertilizer recommendations  
                ✅ AI yield prediction models  
                ✅ Multi-language voice assistant  
                ✅ Dark mode support  
                ✅ Data export (CSV/JSON)  
                ✅ RESTful API with JWT authentication  
                
                ### Technologies Used
                
                - **Backend**: FastAPI 0.115.0, SQLAlchemy, Python 3.11+
                - **Frontend**: Vanilla JavaScript, Leaflet.js, Chart.js
                - **Satellite**: Copernicus Sentinel Hub API, rasterio
                - **IoT**: ESP32, MicroPython
                - **AI**: Google Gemini API
                - **Database**: SQLite (dev), PostgreSQL (prod)
                
                ### Contact & Support
                
                - 📧 Email: support@krishi.com
                - 🌐 Website: https://krishi.com
                - 📱 GitHub: https://github.com/krishi/platform
                
                ### License
                
                MIT License - Open source for agricultural innovation
                """)
        
        gr.HTML("""
            <div style="text-align: center; padding: 2rem; margin-top: 2rem; border-top: 1px solid #e0e0e0;">
                <p style="color: #666;">
                    © 2026 Krishi Platform. Made with ❤️ for farmers worldwide.
                </p>
            </div>
        """)
        
    return demo

# Mount FastAPI app
app = FastAPI(title="Krishi Smart Agriculture Platform")

# Mount static files
frontend_path = Path(__file__).parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")

# Mount backend API
app.mount("/api", fastapi_app)

# Serve frontend pages
@app.get("/")
async def root():
    return RedirectResponse(url="/gradio")

@app.get("/dashboard")
async def dashboard():
    return FileResponse(str(frontend_path / "dashboard.html"))

@app.get("/crop-health")
async def crop_health():
    return FileResponse(str(frontend_path / "crop-health.html"))

@app.get("/smart-watering")
async def smart_watering():
    return FileResponse(str(frontend_path / "smart-watering.html"))

@app.get("/smart-fertilizer")
async def smart_fertilizer():
    return FileResponse(str(frontend_path / "smart-fertilizer.html"))

@app.get("/ai-yield-prediction")
async def ai_yield():
    return FileResponse(str(frontend_path / "ai-yield-prediction.html"))

@app.get("/voice-assistant")
async def voice_assistant():
    return FileResponse(str(frontend_path / "voice-assistant.html"))

# Mount Gradio interface
demo = create_gradio_interface()
app = gr.mount_gradio_app(app, demo, path="/gradio")

# For local development
if __name__ == "__main__":
    print("🌾 Starting Krishi Smart Agriculture Platform...")
    print("📍 Gradio UI: http://localhost:7860/gradio")
    print("📍 Dashboard: http://localhost:7860/dashboard")
    print("📍 API Docs: http://localhost:7860/docs")
    
    uvicorn.run(app, host="0.0.0.0", port=7860)

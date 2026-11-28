"""Test the raster API endpoints that frontend uses"""
import httpx
from app.services.sentinel import _get_copernicus_token, fetch_satellite_raster
from app.database import SessionLocal
from app import models

def test_raster():
    db = SessionLocal()
    try:
        field = db.query(models.Field).first()
        print(f"Testing field: {field.name}")
        
        # Test NDVI raster
        print("\n📡 Fetching NDVI raster...")
        ndvi_data = fetch_satellite_raster(field, "ndvi")
        print(f"✓ NDVI raster: {len(ndvi_data)} bytes")
        
        # Test NDWI raster  
        print("\n📡 Fetching NDWI raster...")
        ndwi_data = fetch_satellite_raster(field, "ndwi")
        print(f"✓ NDWI raster: {len(ndwi_data)} bytes")
        
        print("\n✅ Raster APIs working!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    test_raster()
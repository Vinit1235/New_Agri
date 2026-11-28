"""Debug script to test satellite NDVI/NDWI fetching"""
import sys
from datetime import date
from app.services.sentinel import CopernicusClient, field_geometry
from app.config import get_settings
from app.database import SessionLocal
from app import models

def test_satellite_fetch():
    db = SessionLocal()
    try:
        # Get first field
        field = db.query(models.Field).first()
        if not field:
            print("❌ No fields found in database")
            return
        
        print(f"✓ Testing field: {field.name} (ID: {field.id})")
        print(f"  Crop: {field.crop_type}")
        print(f"  Location: lat={field.lat}, lon={field.lon}")
        
        # Test geometry extraction
        try:
            geom = field_geometry(field)
            print(f"✓ Geometry extracted: {geom['type']}")
        except Exception as e:
            print(f"❌ Geometry error: {e}")
            return
        
        # Test Copernicus client
        settings = get_settings()
        print(f"\n✓ Copernicus credentials configured:")
        print(f"  Client ID: {settings.copernicus_client_id[:10]}...")
        print(f"  Token URL: {settings.copernicus_token_url}")
        print(f"  Process URL: {settings.copernicus_process_url}")
        
        client = CopernicusClient()
        print(f"\n📡 Fetching indices from Copernicus...")
        
        try:
            result = client.fetch_indices(field)
            print(f"\n✓ SUCCESS!")
            print(f"  NDVI: {result.ndvi}")
            print(f"  NDWI: {result.ndwi}")
            print(f"  Cloud %: {result.cloud_pct}")
            print(f"  Scene date: {result.scene_date}")
            print(f"  Source: {result.source}")
            
        except Exception as e:
            print(f"\n❌ FETCH FAILED: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            
    finally:
        db.close()

if __name__ == "__main__":
    test_satellite_fetch()

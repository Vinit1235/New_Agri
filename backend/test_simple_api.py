"""Quick test to see what exact error we're getting"""
import json
import httpx
from datetime import date, timedelta
from app.services.sentinel import _get_copernicus_token, field_geometry
from app.config import get_settings
from app.database import SessionLocal
from app import models

def test_simple():
    db = SessionLocal()
    try:
        field = db.query(models.Field).first()
        token = _get_copernicus_token()
        geometry = field_geometry(field)
        
        # Test with simple bbox instead of polygon
        bbox = [geometry["coordinates"][0][0][0],  # min lon
                geometry["coordinates"][0][0][1],  # min lat
                geometry["coordinates"][0][2][0],  # max lon
                geometry["coordinates"][0][2][1]]  # max lat
        
        end_date = date(2024, 10, 31)
        start_date = (end_date - timedelta(days=15))
        
        # Try with simplest possible request
        body = {
            "input": {
                "bounds": {
                    "bbox": bbox,
                    "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}
                },
                "data": [
                    {
                        "type": "SENTINEL-2-L2A",
                        "dataFilter": {
                            "timeRange": {
                                "from": f"{start_date.isoformat()}T00:00:00Z",
                                "to": f"{end_date.isoformat()}T23:59:59Z"
                            },
                            "maxCloudCoverage": 30
                        }
                    }
                ]
            },
            "output": {
                "width": 10,
                "height": 10,
                "responses": [
                    {"identifier": "default", "format": {"type": "image/png"}}
                ]
            },
            "evalscript": """
//VERSION=3
function setup() {
  return {
    input: ["B04", "B08"],
    output: { bands: 3 }
  };
}
function evaluatePixel(sample) {
  return [sample.B04 * 3, sample.B08 * 3, 255];
}
"""
        }
        
        print(f"Testing with bbox: {bbox}")
        print(f"Date range: {start_date} to {end_date}")
        
        resp = httpx.post(
            "https://sh.dataspace.copernicus.eu/api/v1/process",
            json=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=30.0
        )
        
        print(f"Status: {resp.status_code}")
        print(f"Response: {resp.text[:500]}")
        
    finally:
        db.close()

if __name__ == "__main__":
    test_simple()
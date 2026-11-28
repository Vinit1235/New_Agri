"""Detailed debug for Copernicus API"""
import json
import httpx
from datetime import date, timedelta
from app.services.sentinel import _get_copernicus_token, field_geometry
from app.config import get_settings
from app.database import SessionLocal
from app import models

def test_process_api():
    """Test Process API with detailed error logging"""
    db = SessionLocal()
    try:
        field = db.query(models.Field).first()
        if not field:
            print("❌ No fields found")
            return
        
        token = _get_copernicus_token()
        print(f"✓ Got token: {token[:20]}...")
        
        geometry = field_geometry(field)
        print(f"✓ Geometry: {json.dumps(geometry, indent=2)}")
        
        settings = get_settings()
        today = date.today()
        start = (today - timedelta(days=settings.copernicus_lookback_days)).isoformat()
        end = today.isoformat()
        
        print(f"✓ Date range: {start} to {end}")
        
        # Test Statistical API
        stats_body = {
            "input": {
                "bounds": {
                    "geometry": geometry,
                    "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}
                },
                "data": [
                    {
                        "type": "sentinel-2-l2a",
                        "dataFilter": {
                            "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
                            "maxCloudCoverage": settings.copernicus_max_cloud_pct,
                        },
                    }
                ],
            },
            "aggregation": {
                "timeRange": {
                    "from": f"{start}T00:00:00Z",
                    "to": f"{end}T23:59:59Z"
                },
                "aggregationInterval": {
                    "of": "P1D"
                },
                "evalscript": """
//VERSION=3
function setup() {
  return {
    input: [
      { bands: ["B03", "B04", "B08", "B11"], units: "REFLECTANCE" },
      { bands: ["SCL"] }
    ],
    output: [
      { id: "ndvi", bands: 1 },
      { id: "ndwi", bands: 1 }
    ]
  };
}

function evaluatePixel(sample) {
  // Filter clouds, shadows, snow
  if (sample.SCL === 0 || sample.SCL === 1 || sample.SCL === 3 || 
      sample.SCL === 8 || sample.SCL === 9 || sample.SCL === 10 || sample.SCL === 11) {
    return { ndvi: [null], ndwi: [null] };
  }
  
  var ndvi = (sample.B08 - sample.B04) / (sample.B08 + sample.B04 + 0.00001);
  var ndwi = (sample.B03 - sample.B08) / (sample.B03 + sample.B08 + 0.00001);
  
  return {
    ndvi: [ndvi],
    ndwi: [ndwi]
  };
}
""",
                "resx": 10,
                "resy": 10
            },
            "calculations": {
                "ndvi": {
                    "statistics": {
                        "default": {
                            "percentiles": {
                                "k": [50]
                            }
                        }
                    }
                },
                "ndwi": {
                    "statistics": {
                        "default": {
                            "percentiles": {
                                "k": [50]
                            }
                        }
                    }
                }
            }
        }
        
        print("\n📡 Testing Statistical API...")
        stats_url = "https://sh.dataspace.copernicus.eu/api/v1/statistics"
        
        try:
            resp = httpx.post(
                stats_url,
                json=stats_body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=60.0,
            )
            
            print(f"Response status: {resp.status_code}")
            print(f"Response headers: {dict(resp.headers)}")
            
            if resp.status_code != 200:
                print(f"❌ Error response body:")
                print(resp.text)
            else:
                data = resp.json()
                print(f"\n✓ SUCCESS! Response:")
                print(json.dumps(data, indent=2))
                
        except Exception as e:
            print(f"❌ Request failed: {e}")
            import traceback
            traceback.print_exc()
            
    finally:
        db.close()

if __name__ == "__main__":
    test_process_api()

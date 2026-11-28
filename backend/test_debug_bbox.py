"""Debug the exact request that's failing"""
import json
import httpx
from datetime import date, timedelta
from app.services.sentinel import _get_copernicus_token, _geometry_to_bbox, field_geometry
from app.config import get_settings
from app.database import SessionLocal
from app import models

def test_debug():
    db = SessionLocal()
    try:
        field = db.query(models.Field).first()
        token = _get_copernicus_token()
        geometry = field_geometry(field)
        
        # Convert to bbox
        bbox = _geometry_to_bbox(geometry)
        print(f"✓ BBox: {bbox}")
        
        settings = get_settings()
        end_date = date(2024, 10, 31)
        start_date = (end_date - timedelta(days=settings.copernicus_lookback_days))
        
        # Simple evalscript without SCL band
        evalscript = """//VERSION=3
function setup() {
  return {
    input: ["B03", "B04", "B08", "B11"],
    output: { bands: 2, sampleType: "FLOAT32" }
  };
}
function evaluatePixel(sample) {
  var ndvi = (sample.B08 - sample.B04) / (sample.B08 + sample.B04 + 0.00001);
  var ndwi = (sample.B03 - sample.B08) / (sample.B03 + sample.B08 + 0.00001);
  return [ndvi, ndwi];
}"""
        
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
                            "maxCloudCoverage": settings.copernicus_max_cloud_pct,
                        },
                    }
                ],
            },
            "output": {
                "width": 32,
                "height": 32,
                "responses": [
                    {"identifier": "default", "format": {"type": "image/tiff"}}
                ],
            },
            "evalscript": evalscript,
        }
        
        print(f"✓ Date range: {start_date} to {end_date}")
        
        resp = httpx.post(
            "https://sh.dataspace.copernicus.eu/api/v1/process",
            json=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            timeout=60.0,
        )
        
        print(f"✓ Status: {resp.status_code}")
        
        if resp.status_code != 200:
            print(f"❌ Error: {resp.text}")
        else:
            print(f"✓ SUCCESS! Got {len(resp.content)} bytes")
            
            # Try to parse TIFF
            import numpy as np
            from io import BytesIO
            import rasterio
            
            with rasterio.open(BytesIO(resp.content)) as dataset:
                data = dataset.read()
                ndvi_band = data[0, :, :]
                ndwi_band = data[1, :, :]
                
                ndvi_valid = ndvi_band[~np.isnan(ndvi_band)]
                ndwi_valid = ndwi_band[~np.isnan(ndwi_band)]
                
                if len(ndvi_valid) > 0:
                    mean_ndvi = float(np.mean(ndvi_valid))
                    mean_ndwi = float(np.mean(ndwi_valid))
                    print(f"✓ NDVI: {mean_ndvi:.3f}, NDWI: {mean_ndwi:.3f}")
                else:
                    print("❌ No valid pixels")
            
    except httpx.HTTPStatusError as e:
        print(f"❌ HTTP Error: {e.response.status_code}")
        print(f"   Response: {e.response.text}")
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    test_debug()
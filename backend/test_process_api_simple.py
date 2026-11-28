"""Test simple Process API for NDVI/NDWI retrieval"""
import json
import httpx
import numpy as np
from datetime import date, timedelta
from io import BytesIO
from PIL import Image
from app.services.sentinel import _get_copernicus_token, field_geometry
from app.config import get_settings
from app.database import SessionLocal
from app import models

def test_process_simple():
    """Test Process API with single-band statistical output"""
    db = SessionLocal()
    try:
        field = db.query(models.Field).first()
        if not field:
            print("❌ No fields found")
            return
        
        token = _get_copernicus_token()
        geometry = field_geometry(field)
        
        settings = get_settings()
        today = date.today()
        start = (today - timedelta(days=settings.copernicus_lookback_days)).isoformat()
        end = today.isoformat()
        
        print(f"✓ Fetching for date range: {start} to {end}")
        
        # Simple evalscript that returns mean NDVI and NDWI as pixel values
        evalscript = """
//VERSION=3
function setup() {
  return {
    input: [
      { bands: ["B03", "B04", "B08", "B11"], units: "REFLECTANCE" },
      { bands: ["SCL"] }
    ],
    output: { 
      bands: 2,
      sampleType: "FLOAT32"
    }
  };
}

function evaluatePixel(sample) {
  // Filter clouds
  if (sample.SCL === 0 || sample.SCL === 1 || sample.SCL === 3 || 
      sample.SCL === 8 || sample.SCL === 9 || sample.SCL === 10 || sample.SCL === 11) {
    return [NaN, NaN];
  }
  
  var ndvi = (sample.B08 - sample.B04) / (sample.B08 + sample.B04 + 0.00001);
  var ndwi = (sample.B03 - sample.B08) / (sample.B03 + sample.B08 + 0.00001);
  
  return [ndvi, ndwi];
}
"""
        
        body = {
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
            "output": {
                "width": 32,
                "height": 32,
                "responses": [
                    {"identifier": "default", "format": {"type": "image/tiff"}}
                ],
            },
            "evalscript": evalscript,
        }
        
        print("\n📡 Testing Process API...")
        url = "https://sh.dataspace.copernicus.eu/api/v1/process"
        
        try:
            resp = httpx.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=60.0,
            )
            
            print(f"Response status: {resp.status_code}")
            
            if resp.status_code != 200:
                print(f"❌ Error response body:")
                print(resp.text)
            else:
                print(f"\n✓ SUCCESS! Received {len(resp.content)} bytes of TIFF data")
                
                # Try to parse TIFF and extract mean values
                try:
                    from PIL import Image
                    import numpy as np
                    
                    img = Image.open(BytesIO(resp.content))
                    data = np.array(img)
                    
                    print(f"Image shape: {data.shape}")
                    print(f"Data type: {data.dtype}")
                    
                    # For multi-band TIFF
                    if len(data.shape) == 3 and data.shape[2] >= 2:
                        ndvi_band = data[:, :, 0]
                        ndwi_band = data[:, :, 1]
                        
                        # Filter out NaN values
                        ndvi_valid = ndvi_band[~np.isnan(ndvi_band)]
                        ndwi_valid = ndwi_band[~np.isnan(ndwi_band)]
                        
                        if len(ndvi_valid) > 0 and len(ndwi_valid) > 0:
                            mean_ndvi = np.mean(ndvi_valid)
                            mean_ndwi = np.mean(ndwi_valid)
                            
                            print(f"\n🌾 Extracted values:")
                            print(f"  Mean NDVI: {mean_ndvi:.3f}")
                            print(f"  Mean NDWI: {mean_ndwi:.3f}")
                            print(f"  Valid pixels: {len(ndvi_valid)} / {data.shape[0] * data.shape[1]}")
                            print(f"  Cloud-free %: {100 * len(ndvi_valid) / (data.shape[0] * data.shape[1]):.1f}%")
                        else:
                            print("❌ No valid pixel data found (all cloudy)")
                    else:
                        print(f"⚠️  Unexpected image format: {data.shape}")
                        
                except Exception as e:
                    print(f"❌ Failed to parse TIFF: {e}")
                    import traceback
                    traceback.print_exc()
                
        except Exception as e:
            print(f"❌ Request failed: {e}")
            import traceback
            traceback.print_exc()
            
    finally:
        db.close()

if __name__ == "__main__":
    test_process_simple()

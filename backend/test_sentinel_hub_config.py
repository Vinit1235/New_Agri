"""Check Sentinel Hub configurations"""
import httpx
from app.services.sentinel import _get_copernicus_token

def test_config():
    """List available configurations"""
    token = _get_copernicus_token()
    print(f"✓ Got token")
    
    # Try listing configurations
    try:
        resp = httpx.get(
            "https://sh.dataspace.copernicus.eu/configuration/v1/wms/instances",
            headers={"Authorization": f"Bearer {token}"},
            timeout=30.0,
        )
        print(f"\n📋 Configurations response: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"Configurations: {data}")
        else:
            print(f"Error: {resp.text}")
    except Exception as e:
        print(f"❌ Failed to get configurations: {e}")
    
    # Try a simple FIS (Feature Info Service) request with different collection names
    test_collections = [
        "SENTINEL-2-L2A",
        "S2L2A",
        "sentinel-2-l2a",
        "COPERNICUS/S2",
    ]
    
    for coll in test_collections:
        print(f"\n🔍 Testing collection: {coll}")
        body = {
            "input": {
                "bounds": {
                    "bbox": [75.84, 30.89, 75.85, 30.90],
                    "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}
                },
                "data": [
                    {
                        "type": coll,
                        "dataFilter": {
                            "timeRange": {"from": "2024-10-01T00:00:00Z", "to": "2024-10-31T23:59:59Z"},
                        },
                    }
                ],
            },
            "output": {
                "width": 10,
                "height": 10,
                "responses": [
                    {"identifier": "default", "format": {"type": "image/png"}}
                ],
            },
            "evalscript": """
//VERSION=3
function setup() {
  return {
    input: ["B04", "B03", "B02"],
    output: { bands: 3 }
  };
}

function evaluatePixel(sample) {
  return [sample.B04 * 2.5, sample.B03 * 2.5, sample.B02 * 2.5];
}
""",
        }
        
        try:
            resp = httpx.post(
                "https://sh.dataspace.copernicus.eu/api/v1/process",
                json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=30.0,
            )
            if resp.status_code == 200:
                print(f"  ✓ SUCCESS with {coll}! ({len(resp.content)} bytes)")
                break
            else:
                print(f"  ❌ Failed: {resp.status_code} - {resp.text[:100]}")
        except Exception as e:
            print(f"  ❌ Error: {e}")

if __name__ == "__main__":
    test_config()

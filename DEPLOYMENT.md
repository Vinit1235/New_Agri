# 🚀 Deployment Guide - Krishi Platform

This guide covers deploying the Krishi Smart Agriculture Platform to Hugging Face Spaces.

## Prerequisites

1. **Hugging Face Account**: Sign up at https://huggingface.co
2. **Git**: Installed on your system
3. **Hugging Face CLI**: Install with:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://hf.co/cli/install.ps1 | iex"
   ```

## Method 1: Deploy via Hugging Face Web Interface (Easiest)

### Step 1: Create New Space

1. Go to https://huggingface.co/new-space
2. Fill in details:
   - **Space name**: `krishinayan`
   - **License**: MIT
   - **SDK**: Gradio
   - **SDK version**: 4.44.0
   - **Visibility**: Public or Private

### Step 2: Upload Files

1. Click "Files" tab in your new Space
2. Upload these files:
   - `app.py`
   - `requirements.txt`
   - `README.md`
   - `.gitignore`
3. Upload folders:
   - `backend/` (entire folder)
   - `frontend/` (entire folder)
   - `docs/` (optional)

### Step 3: Configure Environment

1. Click "Settings" in your Space
2. Add "Repository secrets":
   - `COPERNICUS_CLIENT_ID`: Your Copernicus client ID
   - `COPERNICUS_CLIENT_SECRET`: Your Copernicus secret
   - `SECRET_KEY`: Generate a secure key
   - `GEMINI_API_KEY`: Your Gemini API key (optional)

### Step 4: Wait for Build

- Space will automatically build (takes 3-5 minutes)
- Check "Logs" tab for build progress
- Once complete, your Space is live!

---

## Method 2: Deploy via Git (Advanced)

### Step 1: Clone Your Space

```powershell
# Login to Hugging Face
huggingface-cli login

# Clone the Space repository
git clone https://huggingface.co/spaces/Swippe/krishinayan
cd krishinayan
```

### Step 2: Copy Your Files

```powershell
# Copy all project files
Copy-Item -Path "C:\Users\VINIT\Desktop\Smile_Clinc\New_Agri\*" -Destination "." -Recurse -Force

# Remove test files
Remove-Item test_*.py -ErrorAction SilentlyContinue
Remove-Item debug_*.py -ErrorAction SilentlyContinue
```

### Step 3: Configure Git LFS (for large files)

```powershell
git lfs install
git lfs track "*.db"
git lfs track "*.pkl"
git lfs track "*.h5"
```

### Step 4: Commit and Push

```powershell
git add .
git commit -m "Initial deployment of Krishi platform"
git push
```

### Step 5: Add Environment Variables

Go to your Space settings and add:
- `COPERNICUS_CLIENT_ID`
- `COPERNICUS_CLIENT_SECRET`
- `SECRET_KEY`
- `GEMINI_API_KEY`

---

## Method 3: Deploy via Hugging Face CLI

```powershell
# Create space
huggingface-cli repo create --type space --space_sdk gradio krishinayan

# Navigate to project
cd C:\Users\VINIT\Desktop\Smile_Clinc\New_Agri

# Add remote
git remote add hf https://huggingface.co/spaces/Swippe/krishinayan

# Push
git push hf main
```

---

## Post-Deployment Configuration

### 1. Database Setup

The app uses SQLite by default. For production:

```python
# In backend/app/config.py, update:
database_url: str = os.getenv("DATABASE_URL", "sqlite:///./soiledge.db")
```

For PostgreSQL on Hugging Face:
```bash
# Add to Space secrets
DATABASE_URL=postgresql://user:password@host:5432/dbname
```

### 2. Initialize Database

The database auto-initializes on first run, but you can manually trigger:

```python
# In app.py, the FastAPI app handles migrations automatically
# Or connect via terminal and run:
python -c "from backend.app.database import init_db; init_db()"
```

### 3. Create Admin Account

Via API after deployment:
```python
import requests

response = requests.post("https://swippe-krishinayan.hf.space/api/auth/register", json={
    "email": "admin@krishi.com",
    "password": "secure_password_123",
    "full_name": "Admin User"
})
print(response.json())
```

---

## Verification Checklist

After deployment, verify:

- [ ] Gradio UI loads at `/gradio`
- [ ] Dashboard loads at `/dashboard`
- [ ] Crop health maps load at `/crop-health`
- [ ] API docs accessible at `/docs`
- [ ] Login/Registration works
- [ ] Satellite data fetching works (check logs)
- [ ] Dark mode toggle works
- [ ] Data export buttons work
- [ ] Mobile responsive design

---

## Troubleshooting

### Build Fails

**Issue**: `rasterio` installation fails

**Solution**: Make sure `Dockerfile` includes GDAL dependencies:
```dockerfile
RUN apt-get update && apt-get install -y gdal-bin libgdal-dev g++
```

### Satellite Data Not Loading

**Issue**: "Dataset with id: 1 not found"

**Solution**: Check environment variables are set correctly:
```bash
# In Space settings, verify:
COPERNICUS_CLIENT_ID=sh-xxxxx
COPERNICUS_CLIENT_SECRET=xxxxx
```

### Database Locked

**Issue**: SQLite database locked error

**Solution**: Use PostgreSQL for production or enable WAL mode:
```python
# In database.py
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False, "timeout": 30}
)
```

### Memory Issues

**Issue**: Out of memory during raster processing

**Solution**: Reduce image resolution in `sentinel.py`:
```python
"output": {
    "width": 16,  # Reduced from 32
    "height": 16,
}
```

---

## Monitoring & Logs

### View Logs

1. Go to your Space
2. Click "Logs" tab
3. Monitor for errors

### Common Log Messages

✅ Good:
```
INFO: Application startup complete
Extracted real satellite data: NDVI=0.096
```

❌ Issues:
```
ERROR: Failed to fetch satellite data
HTTPError: 400 Bad Request
```

---

## Scaling & Performance

### For Heavy Usage

1. **Use PostgreSQL**: More concurrent connections
2. **Enable Caching**: Cache satellite imagery
3. **Background Jobs**: Use Celery for satellite refresh
4. **CDN**: Serve static files via CDN

### Recommended Spaces Hardware

- **Free Tier**: CPU Basic (sufficient for <100 users)
- **Small Scale**: CPU Upgrade (100-1000 users)
- **Medium Scale**: GPU T4 small (1000+ users)
- **Large Scale**: GPU A10G (10k+ users)

---

## Security Best Practices

1. **Never commit secrets** to git
2. **Use environment variables** for all credentials
3. **Enable HTTPS** (automatic on Hugging Face)
4. **Rate limit API** endpoints
5. **Validate all inputs** (already implemented)
6. **Use secure password hashing** (bcrypt - already implemented)

---

## Updating Your Deployment

```powershell
# Make changes locally
cd C:\Users\VINIT\Desktop\Smile_Clinc\New_Agri

# Test locally
python app.py

# Commit changes
git add .
git commit -m "Update: description of changes"

# Push to Hugging Face
git push hf main
```

Space will automatically rebuild and redeploy!

---

## Support

- **Hugging Face Spaces Docs**: https://huggingface.co/docs/hub/spaces
- **Gradio Docs**: https://gradio.app/docs/
- **FastAPI Docs**: https://fastapi.tiangolo.com/

---

## Next Steps

1. ✅ Deploy to Hugging Face Spaces
2. 🔄 Set up automated satellite data refresh (every 5 days)
3. 📧 Add email notifications for critical alerts
4. 📱 Build mobile app (React Native)
5. 🌍 Add multi-language support (Hindi, Marathi, Punjabi)

---

Happy Farming! 🌾

# 🚀 Krishi Deployment Instructions

## Step 1: Login to Hugging Face

Open Git Bash and run:

```bash
cd /c/Users/VINIT/Desktop/Smile_Clinc/New_Agri

# Login with your token
huggingface-cli login
```

When prompted, paste your Hugging Face access token (get one from https://huggingface.co/settings/tokens)

## Step 2: Clone Your Space Repository

```bash
# Clone the space (creates a new folder)
git clone https://huggingface.co/spaces/Swippe/krishinayan
cd krishinayan
```

## Step 3: Copy Your Project Files

```bash
# Go back to project root
cd ..

# Copy all files to the space folder
cp -r backend/ krishinayan/
cp -r frontend/ krishinayan/
cp -r docs/ krishinayan/
cp app.py krishinayan/
cp requirements.txt krishinayan/
cp README.md krishinayan/
cp .gitignore krishinayan/
```

## Step 4: Push to Hugging Face

```bash
cd krishinayan

# Add all files
git add .

# Commit
git commit -m "Initial deployment of Krishi Smart Agriculture Platform"

# Push to space
git push
```

## Step 5: Configure Environment Variables

After pushing, go to your Space settings:
https://huggingface.co/spaces/Swippe/krishinayan/settings

Add these secrets:

```
COPERNICUS_CLIENT_ID=sh-ad37d01c-4f66-457f-ac76-fa335f882079
COPERNICUS_CLIENT_SECRET=r5NDKrNAUxyveDxHlZl6dhvUfpOeoY2r
GEMINI_API_KEY=AIzaSyAhSmqxgh1QGT6xbt-CcOh_KMsEQRs-6Vc
SECRET_KEY=your-new-secret-key-here-generate-random-string
```

## Step 6: Wait for Build

Your Space will build automatically (3-5 minutes). Check the logs at:
https://huggingface.co/spaces/Swippe/krishinayan

## Step 7: Test Your Deployment

Once built, visit:
https://huggingface.co/spaces/Swippe/krishinayan

Test features:
- ✅ Gradio UI loads
- ✅ Dashboard accessible
- ✅ Crop health maps work
- ✅ Satellite data retrieves NDVI/NDWI
- ✅ Login/registration works

## Troubleshooting

### Space fails to build
- Check logs for missing dependencies
- Verify all files copied correctly
- Check README.md metadata is correct

### Satellite data returns fallback
- Ensure environment variables are set in Space settings
- Check Copernicus credentials are valid
- Wait a few minutes for env vars to take effect (may need to restart Space)

### 500 errors
- Check logs in Space
- Verify database is initialized
- Check all required env vars are present

## Alternative: One-Command Deploy Script

If you prefer automation, run:

```bash
cd /c/Users/VINIT/Desktop/Smile_Clinc/New_Agri
bash deploy.sh
```

This will handle steps 2-4 automatically.

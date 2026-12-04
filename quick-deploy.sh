#!/bin/bash
# Quick deployment script for Krishi to Hugging Face Spaces

echo "🌾 Krishi Smart Agriculture Platform - Quick Deploy"
echo "=================================================="

# Check if logged in
echo "Checking Hugging Face login status..."
hf whoami > /dev/null 2>&1
if [ $? -ne 0 ]; then
    echo "❌ Not logged in to Hugging Face"
    echo "Please login first with your token:"
    echo ""
    echo "  huggingface-cli login"
    echo ""
    echo "Your token: Get one from https://huggingface.co/settings/tokens"
    exit 1
fi

echo "✅ Logged in as: $(hf whoami)"

# Space details
SPACE_NAME="Swippe/krishinayan"
SPACE_DIR="krishinayan"

echo ""
echo "📦 Cloning Space: $SPACE_NAME"

# Remove existing clone if present
if [ -d "$SPACE_DIR" ]; then
    echo "⚠️  Found existing directory, removing..."
    rm -rf "$SPACE_DIR"
fi

# Clone the space
git clone https://huggingface.co/spaces/$SPACE_NAME
if [ $? -ne 0 ]; then
    echo "❌ Failed to clone space. Make sure it exists at:"
    echo "   https://huggingface.co/spaces/$SPACE_NAME"
    exit 1
fi

echo ""
echo "📋 Copying project files..."

# Copy files
cp -r backend/ $SPACE_DIR/
cp -r frontend/ $SPACE_DIR/
cp -r docs/ $SPACE_DIR/
cp app.py $SPACE_DIR/
cp requirements.txt $SPACE_DIR/
cp README.md $SPACE_DIR/
cp .gitignore $SPACE_DIR/ 2>/dev/null || true

echo "✅ Files copied successfully"

# Navigate to space directory
cd $SPACE_DIR

echo ""
echo "📝 Committing changes..."

# Git operations
git add .
git status

echo ""
read -p "Proceed with commit and push? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "❌ Deployment cancelled"
    exit 1
fi

git commit -m "Deploy Krishi Smart Agriculture Platform

Features:
- Real-time satellite NDVI/NDWI monitoring
- Copernicus Sentinel-2 L2A integration
- IoT sensor integration (ESP32)
- AI-powered crop health analysis
- Interactive maps with Leaflet.js
- Dark mode support
- Data export (CSV/JSON)
- RESTful API with JWT auth
"

echo ""
echo "🚀 Pushing to Hugging Face Spaces..."
git push

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Deployment successful!"
    echo ""
    echo "🎉 Your Space is building at:"
    echo "   https://huggingface.co/spaces/$SPACE_NAME"
    echo ""
    echo "⚙️  IMPORTANT: Configure environment variables in Space settings:"
    echo "   https://huggingface.co/spaces/$SPACE_NAME/settings"
    echo ""
    echo "   Required secrets:"
    echo "   - COPERNICUS_CLIENT_ID"
    echo "   - COPERNICUS_CLIENT_SECRET"
    echo "   - GEMINI_API_KEY"
    echo "   - SECRET_KEY"
    echo ""
    echo "⏱️  Build time: ~3-5 minutes"
    echo ""
    echo "📊 View logs:"
    echo "   https://huggingface.co/spaces/$SPACE_NAME/logs"
else
    echo ""
    echo "❌ Push failed. Check the error above."
    exit 1
fi

#!/bin/bash
# Krishi Platform - Deployment Script for Git Bash

echo "🌾 Krishi Platform - Deployment Script"
echo "======================================="
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Check if HF CLI is installed
echo -e "${YELLOW}Checking Hugging Face CLI...${NC}"
if ! command -v huggingface-cli &> /dev/null; then
    echo -e "${RED}❌ Hugging Face CLI not found.${NC}"
    echo -e "${YELLOW}Please install it: pip install huggingface_hub[cli]${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Hugging Face CLI found${NC}"

# Login check
echo ""
echo -e "${YELLOW}Checking authentication...${NC}"
if ! huggingface-cli whoami &> /dev/null; then
    echo -e "${RED}❌ Not logged in to Hugging Face${NC}"
    echo -e "${YELLOW}Please login first: huggingface-cli login${NC}"
    echo ""
    read -p "Press Enter to login now..."
    huggingface-cli login
fi
echo -e "${GREEN}✅ Authenticated${NC}"

# Ask for Space name
echo ""
read -p "Enter your Hugging Face Space name (e.g., username/krishinayan): " SPACE_NAME
if [ -z "$SPACE_NAME" ]; then
    echo -e "${RED}❌ Space name cannot be empty. Exiting...${NC}"
    exit 1
fi

SPACE_URL="https://huggingface.co/spaces/$SPACE_NAME"

# Clean up test files
echo ""
echo -e "${YELLOW}Cleaning up test files...${NC}"
rm -f test_*.py debug_*.py
rm -f backend/test_*.py backend/*.db
rm -f backend/ndvi_map_*.png backend/ndwi_map_*.png
echo -e "${GREEN}✅ Cleanup complete${NC}"

# Initialize git if needed
if [ ! -d ".git" ]; then
    echo ""
    echo -e "${YELLOW}Initializing git repository...${NC}"
    git init
    git branch -M main
    echo -e "${GREEN}✅ Git initialized${NC}"
fi

# Add HF remote
echo ""
echo -e "${YELLOW}Adding Hugging Face remote...${NC}"
REMOTE_NAME="hf"
REMOTE_URL="https://huggingface.co/spaces/$SPACE_NAME"

if git remote get-url $REMOTE_NAME &> /dev/null; then
    echo -e "${YELLOW}⚠️  Remote '$REMOTE_NAME' already exists. Updating...${NC}"
    git remote set-url $REMOTE_NAME $REMOTE_URL
else
    git remote add $REMOTE_NAME $REMOTE_URL
fi
echo -e "${GREEN}✅ Remote configured: $REMOTE_URL${NC}"

# Stage all files
echo ""
echo -e "${YELLOW}Staging files...${NC}"
git add .
echo -e "${GREEN}✅ Files staged${NC}"

# Commit
echo ""
read -p "Enter commit message (default: Deploy Krishi platform): " COMMIT_MSG
COMMIT_MSG=${COMMIT_MSG:-"Deploy Krishi platform"}

git commit -m "$COMMIT_MSG"
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Changes committed${NC}"
else
    echo -e "${YELLOW}⚠️  No changes to commit or already committed${NC}"
fi

# Push
echo ""
echo -e "${YELLOW}Pushing to Hugging Face Spaces...${NC}"
echo -e "${CYAN}This may take a few moments...${NC}"

git push $REMOTE_NAME main --force

if [ $? -eq 0 ]; then
    echo ""
    echo -e "${GREEN}✅✅✅ DEPLOYMENT SUCCESSFUL! ✅✅✅${NC}"
    echo ""
    echo -e "${CYAN}Your Space is deploying at:${NC}"
    echo -e "${NC}🌐 $SPACE_URL${NC}"
    echo ""
    echo -e "${YELLOW}⏳ Building usually takes 3-5 minutes...${NC}"
    echo ""
    echo -e "${CYAN}📋 Next steps:${NC}"
    echo "1. Go to $SPACE_URL/settings"
    echo "2. Add these environment variables:"
    echo "   - COPERNICUS_CLIENT_ID"
    echo "   - COPERNICUS_CLIENT_SECRET"
    echo "   - SECRET_KEY (generate a secure key)"
    echo "   - GEMINI_API_KEY (optional)"
    echo ""
    echo "3. Wait for build to complete"
    echo "4. Test your Space!"
    echo ""
    echo -e "${CYAN}📖 Full guide: See DEPLOYMENT.md${NC}"
else
    echo ""
    echo -e "${RED}❌ Deployment failed!${NC}"
    echo -e "${YELLOW}Please check the error messages above.${NC}"
    echo ""
    echo -e "${CYAN}Common issues:${NC}"
    echo "1. Space doesn't exist - create it first at https://huggingface.co/new-space"
    echo "2. Not logged in - run: huggingface-cli login"
    echo "3. No push access - check Space permissions"
fi

echo ""
read -p "Press Enter to exit..."

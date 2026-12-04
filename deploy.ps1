# Krishi Platform - Quick Deployment Script for Hugging Face Spaces
# Run this script to deploy to Hugging Face Spaces

Write-Host "🌾 Krishi Platform - Deployment Script" -ForegroundColor Green
Write-Host "=======================================" -ForegroundColor Green
Write-Host ""

# Check if HF CLI is installed
Write-Host "Checking Hugging Face CLI..." -ForegroundColor Yellow
if (-not (Get-Command "huggingface-cli" -ErrorAction SilentlyContinue)) {
    Write-Host "❌ Hugging Face CLI not found. Installing..." -ForegroundColor Red
    powershell -ExecutionPolicy ByPass -c "irm https://hf.co/cli/install.ps1 | iex"
    Write-Host "✅ Hugging Face CLI installed!" -ForegroundColor Green
} else {
    Write-Host "✅ Hugging Face CLI found" -ForegroundColor Green
}

# Login check
Write-Host ""
Write-Host "Checking authentication..." -ForegroundColor Yellow
$loginCheck = huggingface-cli whoami 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Not logged in. Please login to Hugging Face..." -ForegroundColor Red
    huggingface-cli login
} else {
    Write-Host "✅ Already logged in as: $loginCheck" -ForegroundColor Green
}

# Ask for Space name
Write-Host ""
$spaceName = Read-Host "Enter your Hugging Face Space name (e.g., username/krishinayan)"
if ([string]::IsNullOrWhiteSpace($spaceName)) {
    Write-Host "❌ Space name cannot be empty. Exiting..." -ForegroundColor Red
    exit 1
}

# Check if Space exists
Write-Host ""
Write-Host "Checking if Space exists..." -ForegroundColor Yellow
$spaceUrl = "https://huggingface.co/spaces/$spaceName"

# Clean up test files
Write-Host ""
Write-Host "Cleaning up test files..." -ForegroundColor Yellow
Remove-Item -Path "test_*.py" -ErrorAction SilentlyContinue
Remove-Item -Path "debug_*.py" -ErrorAction SilentlyContinue
Remove-Item -Path "backend/test_*.py" -ErrorAction SilentlyContinue
Remove-Item -Path "backend/*.db" -ErrorAction SilentlyContinue
Remove-Item -Path "backend/ndvi_map_*.png" -ErrorAction SilentlyContinue
Remove-Item -Path "backend/ndwi_map_*.png" -ErrorAction SilentlyContinue
Write-Host "✅ Cleanup complete" -ForegroundColor Green

# Initialize git if needed
if (-not (Test-Path ".git")) {
    Write-Host ""
    Write-Host "Initializing git repository..." -ForegroundColor Yellow
    git init
    git branch -M main
    Write-Host "✅ Git initialized" -ForegroundColor Green
}

# Add HF remote
Write-Host ""
Write-Host "Adding Hugging Face remote..." -ForegroundColor Yellow
$remoteName = "hf"
$remoteUrl = "https://huggingface.co/spaces/$spaceName"

$existingRemote = git remote get-url $remoteName 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "⚠️  Remote '$remoteName' already exists. Updating..." -ForegroundColor Yellow
    git remote set-url $remoteName $remoteUrl
} else {
    git remote add $remoteName $remoteUrl
}
Write-Host "✅ Remote configured: $remoteUrl" -ForegroundColor Green

# Stage all files
Write-Host ""
Write-Host "Staging files..." -ForegroundColor Yellow
git add .
Write-Host "✅ Files staged" -ForegroundColor Green

# Commit
Write-Host ""
$commitMsg = Read-Host "Enter commit message (default: Deploy Krishi platform)"
if ([string]::IsNullOrWhiteSpace($commitMsg)) {
    $commitMsg = "Deploy Krishi platform"
}

git commit -m $commitMsg
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Changes committed" -ForegroundColor Green
} else {
    Write-Host "⚠️  No changes to commit or already committed" -ForegroundColor Yellow
}

# Push
Write-Host ""
Write-Host "Pushing to Hugging Face Spaces..." -ForegroundColor Yellow
Write-Host "This may take a few moments..." -ForegroundColor Cyan

git push $remoteName main --force

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "✅✅✅ DEPLOYMENT SUCCESSFUL! ✅✅✅" -ForegroundColor Green
    Write-Host ""
    Write-Host "Your Space is deploying at:" -ForegroundColor Cyan
    Write-Host "🌐 $spaceUrl" -ForegroundColor White
    Write-Host ""
    Write-Host "⏳ Building usually takes 3-5 minutes..." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "📋 Next steps:" -ForegroundColor Cyan
    Write-Host "1. Go to $spaceUrl/settings" -ForegroundColor White
    Write-Host "2. Add these environment variables:" -ForegroundColor White
    Write-Host "   - COPERNICUS_CLIENT_ID" -ForegroundColor Gray
    Write-Host "   - COPERNICUS_CLIENT_SECRET" -ForegroundColor Gray
    Write-Host "   - SECRET_KEY (generate a secure key)" -ForegroundColor Gray
    Write-Host "   - GEMINI_API_KEY (optional)" -ForegroundColor Gray
    Write-Host ""
    Write-Host "3. Wait for build to complete" -ForegroundColor White
    Write-Host "4. Test your Space!" -ForegroundColor White
    Write-Host ""
    Write-Host "📖 Full guide: See DEPLOYMENT.md" -ForegroundColor Cyan
    
    # Ask to open browser
    Write-Host ""
    $openBrowser = Read-Host "Open Space in browser? (y/n)"
    if ($openBrowser -eq "y") {
        Start-Process $spaceUrl
    }
} else {
    Write-Host ""
    Write-Host "❌ Deployment failed!" -ForegroundColor Red
    Write-Host "Please check the error messages above." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Common issues:" -ForegroundColor Cyan
    Write-Host "1. Space doesn't exist - create it first at https://huggingface.co/new-space" -ForegroundColor White
    Write-Host "2. Not logged in - run: huggingface-cli login" -ForegroundColor White
    Write-Host "3. No push access - check Space permissions" -ForegroundColor White
}

Write-Host ""
Write-Host "Press any key to exit..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

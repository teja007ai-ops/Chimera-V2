#!/bin/bash

# Configuration
PROJECT_DIR="/home/ubuntu/chimera-v2"
BACKEND_DIR="$PROJECT_DIR/backend"

echo "🚀 Starting Deployment for Chimera V2 Backend..."

cd "$PROJECT_DIR" || { echo "❌ Failed to enter project directory"; exit 1; }

# 1. Pull latest code
echo "📥 Pulling latest changes from git..."
git pull origin main

# ARM Chromium fix — Playwright default binaries are x86_64 only
echo "🔧 Setting up system Chromium for ARM..."
sudo apt-get update
sudo apt-get install -y chromium-browser

# Force Playwright to skip downloading incompatible binaries
export PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

# 2. Setup/Activate Virtual Environment
cd "$BACKEND_DIR" || exit
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

echo "🔌 Activating virtual environment..."
source venv/bin/activate

# 3. Update dependencies
echo "🛠️ Installing/Updating dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# 4. Database Migrations (Check for Alembic)
if [ -f "alembic.ini" ]; then
    echo "🗄️ Running database migrations..."
    alembic upgrade head
else
    echo "ℹ️ No alembic.ini found, skipping migrations."
fi

# 5. Restart Background Service
echo "🔄 Restarting systemd service..."
sudo systemctl restart chimera

# 6. Verify Status
echo "📊 Deployment Complete. Checking service status..."
sudo systemctl status chimera --no-pager

echo "✅ Success! Backend is now live."

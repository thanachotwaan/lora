#!/bin/bash
set -e

SERVICE_NAME=lora-backend

echo "📦 Updating code..."
git pull

echo "⚙️ Restarting service..."
sudo systemctl restart $SERVICE_NAME

echo "✅ Deploy complete"

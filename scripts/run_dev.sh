#!/bin/bash
set -e

# Activate venv
if [ -d ".venv" ]; then
  source .venv/bin/activate
else
  echo "❌ .venv not found, create with: python -m venv .venv"
  exit 1
fi

# Run
python lora_backend.py

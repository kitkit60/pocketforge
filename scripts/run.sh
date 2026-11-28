#!/usr/bin/env bash
# Start PocketForge on the local machine. No model is downloaded or loaded here.
set -euo pipefail
cd "$(dirname "$0")/.."
export POCKETFORGE_DATA_DIR="${POCKETFORGE_DATA_DIR:-$HOME/.pocketforge}"
exec python3 -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8765}"

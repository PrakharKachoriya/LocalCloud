#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/.venv"
BACKEND="$SCRIPT_DIR/backend"

# Ensure data dirs exist
mkdir -p "$SCRIPT_DIR/data/buckets"

echo ""
echo "  ██╗      ██████╗  ██████╗ █████╗ ██╗      ██████╗██╗      ██████╗ ██╗   ██╗██████╗ "
echo "  ██║     ██╔═══██╗██╔════╝██╔══██╗██║     ██╔════╝██║     ██╔═══██╗██║   ██║██╔══██╗"
echo "  ██║     ██║   ██║██║     ███████║██║     ██║     ██║     ██║   ██║██║   ██║██║  ██║"
echo "  ██║     ██║   ██║██║     ██╔══██║██║     ██║     ██║     ██║   ██║██║   ██║██║  ██║"
echo "  ███████╗╚██████╔╝╚██████╗██║  ██║███████╗╚██████╗███████╗╚██████╔╝╚██████╔╝██████╔╝"
echo "  ╚══════╝ ╚═════╝  ╚═════╝╚═╝  ╚═╝╚══════╝ ╚═════╝╚══════╝ ╚═════╝  ╚═════╝ ╚═════╝ "
echo ""
echo "  Your personal cloud provider, powered by Docker + FastAPI"
echo ""

# Check Docker
if ! docker info > /dev/null 2>&1; then
  echo "  ❌  Docker is not running. Please start Docker first."
  exit 1
fi
echo "  ✅  Docker is running"

# Check venv
if [ ! -f "$VENV/bin/python" ]; then
  echo "  ❌  Virtual environment not found at .venv/"
  echo "      Run: python3 -m virtualenv .venv && .venv/bin/pip install -r backend/requirements.txt"
  exit 1
fi

echo "  ✅  Virtual environment found"
echo "  🚀  Starting LocalCloud on http://localhost:8080"
echo ""
echo "  Services:"
echo "    • Dashboard  →  http://localhost:8080/"
echo "    • EC2        →  http://localhost:8080/compute"
echo "    • S3         →  http://localhost:8080/storage"
echo "    • VPC        →  http://localhost:8080/networking"
echo "    • Activity   →  http://localhost:8080/activity"
echo ""
echo "  Press Ctrl+C to stop"
echo ""

cd "$BACKEND"
exec "$VENV/bin/uvicorn" main:app --host 0.0.0.0 --port 8080 --reload --reload-dir "$BACKEND"

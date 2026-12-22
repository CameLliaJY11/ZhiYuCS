#!/usr/bin/env bash
# ZhiYu - local start for Linux/macOS (dependencies and frontend build required).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

if [[ ! -f "$ROOT/frontend/dist/index.html" ]]; then
  echo "Frontend build not found. Run: cd frontend && npm install && npm run build" >&2
  exit 1
fi

mkdir -p "$ROOT/data"
cd "$ROOT/backend"

echo "ZhiYu is starting at http://${HOST}:${PORT}"
exec "$PYTHON" -m uvicorn app.main:app --host "$HOST" --port "$PORT"

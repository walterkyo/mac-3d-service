#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

PORT="${PORT:-8765}"
HOST="${HOST:-127.0.0.1}"

if [[ -z "${MAC_3D_API_KEY:-}" || "${MAC_3D_API_KEY}" == "change-me-to-a-long-random-secret" ]]; then
  echo "WARNING: MAC_3D_API_KEY is not set or still default in .env."
  echo "Generate a strong key with: openssl rand -hex 24"
fi

if [[ -d .venv ]]; then
  source .venv/bin/activate
fi

echo "Starting Mac 3D Gateway on http://${HOST}:${PORT} ..."
uvicorn app.server:app --host "$HOST" --port "$PORT" &
SERVER_PID=$!

cleanup() {
  echo "Stopping Mac 3D Gateway (PID $SERVER_PID)..."
  kill "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 2

if command -v cloudflared >/dev/null 2>&1; then
  echo ""
  echo "================================================================="
  echo "Starting Cloudflare Tunnel to http://${HOST}:${PORT} ..."
  echo "Copy the https://*.trycloudflare.com URL printed below into"
  echo "Google Antigravity as MAC_3D_SERVICE_URL!"
  echo "================================================================="
  echo ""
  cloudflared tunnel --url "http://${HOST}:${PORT}"
else
  echo ""
  echo "cloudflared not found. Install it with: brew install cloudflared"
  echo "Running locally only at http://${HOST}:${PORT}"
  wait "$SERVER_PID"
fi

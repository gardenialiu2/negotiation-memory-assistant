#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if ! command -v cloudflared >/dev/null 2>&1; then
  echo 'Install cloudflared in Terminal first: brew install cloudflared'
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
# Use a dedicated port and data directory; never publish existing local sessions.
tunnel_log=$(mktemp /tmp/negotiation-tunnel.XXXXXX)
tunnel_pid=''
cleanup() {
  if [ -n "$tunnel_pid" ]; then kill "$tunnel_pid" 2>/dev/null || true; fi
  rm -f "$tunnel_log"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if ! .venv/bin/python -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",8001)); s.close()'; then
  echo 'Port 8001 is already in use. Stop the previous tunnel app first.'
  exit 1
fi
cloudflared tunnel --url http://127.0.0.1:8001 >"$tunnel_log" 2>&1 &
tunnel_pid=$!
attempt=0
tunnel_url=''
while [ "$attempt" -lt 30 ]; do
  if ! kill -0 "$tunnel_pid" 2>/dev/null; then break; fi
  tunnel_url=$(sed -nE 's/.*(https:\/\/[a-z0-9-]+\.trycloudflare\.com).*/\1/p' "$tunnel_log" | awk '$0 != "https://api.trycloudflare.com" { print; exit }')
  [ -z "$tunnel_url" ] || break
  attempt=$((attempt + 1))
  sleep 1
done
if [ -z "$tunnel_url" ]; then
  cat "$tunnel_log"
  echo 'No public URL received. Check your internet connection and retry.'
  exit 1
fi
echo "Share after the server starts: $tunnel_url"
echo 'Keep this Terminal and Mac awake. Control-C stops the server and tunnel.'
echo 'Anyone with the link can access ALL sessions in sessions/tunnel-pilot and use your configured HUIT quota.'
echo 'After stopping recording, wait for uploads, then download the recording and ZIP export.'
ALLOWED_HOSTS="${tunnel_url#https://}" DATA_DIR=sessions/tunnel-pilot \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001

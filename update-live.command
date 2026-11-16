#!/bin/sh
# Run from inside the existing repository on the computer hosting the tunnel.
set -eu
cd "$(dirname "$0")"
branch='feat/automatic-speakers-transcript-import'
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo 'Put this updater inside your existing negotiation-memory-assistant folder, then run it again.'
  exit 1
fi
if [ -n "$(git status --porcelain)" ]; then
  echo 'There are local changes. Save or commit them before updating; this updater will not overwrite them.'
  exit 1
fi
# Updating static files under an old running backend would mix incompatible versions.
if ! python3 - <<'PY'
import socket
try:
    with socket.socket() as s: s.bind(('127.0.0.1',8001))
except OSError:
    raise SystemExit('Port 8001 is in use. Finish active sessions and save exports, then press Control-C in the old tunnel Terminal before rerunning this updater.')
PY
then exit 1; fi
if ! command -v cloudflared >/dev/null 2>&1; then
  echo 'Install Cloudflare first in Terminal: brew install cloudflared'
  exit 1
fi
if ! command -v node >/dev/null 2>&1; then
  echo 'Node.js is required for the existing frontend checks. Install Node.js before rerunning this updater.'
  exit 1
fi
git fetch origin
if git show-ref --verify --quiet "refs/heads/$branch"; then
  git switch "$branch"
else
  git switch --track -c "$branch" "origin/$branch"
fi
git merge --ff-only "origin/$branch"
./setup-speakers.command
# This produces a NEW temporary URL. Keep this Terminal open while people use it.
exec ./launch-tunnel.command

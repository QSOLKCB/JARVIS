#!/usr/bin/env bash
set -euo pipefail
# Renderer-only test: no claim of inference. Serve the production handler with
# no model initialization; the dashboard's read-only telemetry still works.
python3 -c 'from jarvis.server import Handler, HOST, PORT; from http.server import HTTPServer; HTTPServer((HOST, PORT), Handler).serve_forever()' &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8765/ >/dev/null; then break; fi
  sleep 1
done
chrome=$(command -v google-chrome || command -v chromium)
tmp=$(mktemp -d)
trap 'kill "$pid" 2>/dev/null || true; rm -rf "$tmp"' EXIT
"$chrome" --headless --no-sandbox --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --user-data-dir="$tmp/profile" --virtual-time-budget=5000 --dump-dom http://127.0.0.1:8765/ > "$tmp/dom.html"
grep -F 'WebGL2 // 14,000 particles' "$tmp/dom.html"

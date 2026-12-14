#!/usr/bin/env bash
set -euo pipefail
# Test-only routes and a fresh, atomic browser completion channel.
tmp=$(mktemp -d)
pid=
browser_pid=
cleanup(){
  if [ -n "$browser_pid" ]; then kill "$browser_pid" 2>/dev/null || true; wait "$browser_pid" 2>/dev/null || true; fi
  if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
out=evidence/jarvis-003
mkdir -p "$out"
rm -f "$out"/{dashboard.html,graphics.html,graphics.json,dashboard.png,SHA256SUMS,graphics-chrome.log}
python3 -m scripts.graphics_smoke_server "$tmp/receipt.json" &
pid=$!
for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8765/ >/dev/null; then break; fi
  sleep 1
done
curl -fsS http://127.0.0.1:8765/ >/dev/null
chrome=$(command -v google-chrome || command -v chromium)
args=(--headless --no-sandbox --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --window-size=1440,1000)
timeout 90s "$chrome" "${args[@]}" --user-data-dir="$tmp/dashboard" --virtual-time-budget=5000 --dump-dom http://127.0.0.1:8765/ > "$out/dashboard.html"
grep -F 'WebGL2 // 36,000 particles // STANDARD // bloom + trails' "$out/dashboard.html"

# Real wall-clock browser lifetime, including asynchronous context recovery.
# Do not use --dump-dom or virtual time for the multi-stage graphics fixture.
timeout 120s "$chrome" "${args[@]}" --user-data-dir="$tmp/graphics" \
  --remote-debugging-port=0 --disable-background-timer-throttling \
  --disable-renderer-backgrounding --disable-backgrounding-occluded-windows \
  http://127.0.0.1:8765/graphics-smoke > "$out/graphics-chrome.log" 2>&1 &
browser_pid=$!
deadline=$((SECONDS+120))
while [ ! -f "$tmp/receipt.json" ]; do
  if ! kill -0 "$browser_pid" 2>/dev/null; then
    cat "$out/graphics-chrome.log" >&2
    echo "Graphics browser exited before publishing a terminal receipt" >&2
    exit 1
  fi
  if [ "$SECONDS" -ge "$deadline" ]; then
    cat "$out/graphics-chrome.log" >&2
    echo "Graphics fixture timed out without a terminal receipt" >&2
    exit 1
  fi
  sleep 0.2
done
kill "$browser_pid" 2>/dev/null || true
wait "$browser_pid" 2>/dev/null || true
browser_pid=
python3 - "$tmp/receipt.json" "$out" <<'PY'
import json
from pathlib import Path
import sys
from scripts.graphics_smoke_server import extract

payload=extract(Path(sys.argv[1]).read_bytes())
p=Path(sys.argv[2])
receipt=payload["receipt"]
(p/"graphics.html").write_text(payload["html"])
(p/"graphics.json").write_text(json.dumps(receipt,indent=2)+"\n")
print(json.dumps(receipt,indent=2))
if receipt.get("status")!="PASS":
    raise SystemExit("Graphics verification failed")
expected=["quality","quality","quality","audio_reactive_draw","context_lost","context_restored","disposed"]
observations=receipt["observations"]
if [o.get("case") for o in observations]!=expected:
    raise SystemExit("Graphics receipt missing required observations")
if [o.get("quality") for o in observations[:3]]!=["standard","economy","ultra"]:
    raise SystemExit("Graphics receipt missing required quality profiles")
PY
timeout 90s "$chrome" "${args[@]}" --user-data-dir="$tmp/capture" --virtual-time-budget=5000 --screenshot="$PWD/$out/dashboard.png" http://127.0.0.1:8765/
python3 - "$out/dashboard.png" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
assert p.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n", "Invalid screenshot"
PY
(cd "$out" && sha256sum dashboard.html graphics.html graphics.json dashboard.png graphics-chrome.log > SHA256SUMS && sha256sum -c SHA256SUMS)

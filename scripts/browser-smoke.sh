#!/usr/bin/env bash
set -euo pipefail
# Test-only routes in this process; production server does not expose fixtures.
python3 -c 'from jarvis.server import Handler, HOST, PORT, STATIC; from http.server import ThreadingHTTPServer; STATIC.update({"/graphics-smoke":("../tests/fixtures/graphics.html","text/html; charset=utf-8"),"/graphics-smoke.js":("../tests/fixtures/graphics.js","text/javascript; charset=utf-8")}); ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()' &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8765/ >/dev/null; then break; fi
  sleep 1
done
curl -fsS http://127.0.0.1:8765/ >/dev/null
chrome=$(command -v google-chrome || command -v chromium)
tmp=$(mktemp -d)
trap 'kill "$pid" 2>/dev/null || true; rm -rf "$tmp"' EXIT
out=evidence/jarvis-003
mkdir -p "$out"
args=(--headless --no-sandbox --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --window-size=1440,1000)
timeout 90s "$chrome" "${args[@]}" --user-data-dir="$tmp/dashboard" --virtual-time-budget=5000 --dump-dom http://127.0.0.1:8765/ > "$out/dashboard.html"
grep -F 'WebGL2 // 36,000 particles // STANDARD // bloom + trails' "$out/dashboard.html"
timeout 120s "$chrome" "${args[@]}" --user-data-dir="$tmp/graphics" --virtual-time-budget=15000 --dump-dom http://127.0.0.1:8765/graphics-smoke > "$out/graphics.html"
python3 - "$out" <<'PY'
import json
from html.parser import HTMLParser
from pathlib import Path
import sys

class Result(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="pre" and dict(attrs).get("id")=="result":
            self.active=True
    def handle_endtag(self,tag):
        if tag=="pre":
            self.active=False
    def handle_data(self,data):
        if self.active:
            self.parts.append(data)

p=Path(sys.argv[1])
parser=Result()
parser.feed((p/"graphics.html").read_text())
receipt=json.loads("".join(parser.parts))
(p/"graphics.json").write_text(json.dumps(receipt,indent=2)+"\n")
print(json.dumps(receipt,indent=2))
if receipt.get("status")!="PASS":
    raise SystemExit("Graphics verification failed")
PY
timeout 90s "$chrome" "${args[@]}" --user-data-dir="$tmp/capture" --virtual-time-budget=5000 --screenshot="$PWD/$out/dashboard.png" http://127.0.0.1:8765/
python3 - "$out/dashboard.png" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
assert p.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n", "Invalid screenshot"
PY
(cd "$out" && sha256sum dashboard.html graphics.html graphics.json dashboard.png > SHA256SUMS && sha256sum -c SHA256SUMS)

"""Test-only browser completion channel. Never installed on the production handler."""
import json
from pathlib import Path
import sys
import threading
from http.server import ThreadingHTTPServer

from jarvis.server import Handler, HOST, PORT, ORIGIN

MAX_RECEIPT = 128 * 1024

def extract(body):
    obj = json.loads(body)
    if not isinstance(obj, dict) or set(obj) != {"receipt", "html"}:
        raise ValueError("Invalid graphics completion envelope")
    receipt, html = obj["receipt"], obj["html"]
    if (not isinstance(receipt, dict) or receipt.get("status") not in ("PASS", "FAIL")
            or not isinstance(receipt.get("observations"), list)
            or not isinstance(html, str) or not html.strip()):
        raise ValueError("Invalid graphics completion receipt")
    return obj

def publish(path, body):
    """Publish only a complete terminal envelope, atomically."""
    extract(body)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(body)
    temp.replace(path)

class SmokeHandler(Handler):
    completion_lock = threading.Lock()

    def do_GET(self):
        fixtures = {
            "/graphics-smoke": ("graphics.html", "text/html; charset=utf-8"),
            "/graphics-smoke.js": ("graphics.js", "text/javascript; charset=utf-8"),
        }
        if self.path in fixtures:
            if not self.allowed():
                return self.js(403, {"error": "Invalid host"})
            name, mime = fixtures[self.path]
            path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / name
            return self.send(200, path.read_bytes(), mime)
        return super().do_GET()

    def do_POST(self):
        if self.path != "/graphics-complete":
            return self.js(404, {"error": "Graphics test server: unknown POST route"})
        if (not self.allowed() or self.headers.get("Origin") != ORIGIN
                or self.headers.get("X-Jarvis") != "1"):
            return self.js(403, {"error": "Same-origin request required"})
        try:
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError("Invalid framing")
            size = int(self.headers["Content-Length"])
            if not 1 <= size <= MAX_RECEIPT:
                return self.js(413, {"error": "Invalid receipt size"})
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("Incomplete body")
            with self.completion_lock:
                if self.server.receipt_path.exists():
                    return self.js(409, {"error": "Receipt already published"})
                publish(self.server.receipt_path, body)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return self.js(400, {"error": "Invalid terminal receipt"})
        return self.js(200, {"received": True})

def main():
    path = Path(sys.argv[1])
    if path.exists():
        raise SystemExit("Refusing stale graphics receipt")
    with ThreadingHTTPServer((HOST, PORT), SmokeHandler) as server:
        server.receipt_path = path
        server.serve_forever()

if __name__ == "__main__":
    main()

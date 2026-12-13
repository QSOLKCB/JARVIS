"""Loopback-only HTTP interface; explicit routes, no arbitrary file access."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from . import runtime as rt

HOST, PORT = "127.0.0.1", 8765
ORIGIN = f"http://{HOST}:{PORT}"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/core.js": ("core.js", "text/javascript; charset=utf-8")}
voice = rt.Voice()

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, status, data, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def js(self, status, obj):
        self.send(status, json.dumps(obj).encode())

    def allowed(self):
        return self.headers.get("Host") == f"{HOST}:{PORT}"

    def do_GET(self):
        if not self.allowed():
            return self.js(403, {"error": "Invalid host"})
        if self.path in STATIC:
            path, mime = STATIC[self.path]
            return self.send(200, (rt.ROOT / "web" / path).read_bytes(), mime)
        if self.path == "/api/telemetry":
            return self.js(200, rt.telemetry())
        return self.js(404, {"error": "Unknown route"})

    def do_POST(self):
        if (not self.allowed() or self.headers.get("Origin") != ORIGIN
                or self.headers.get("X-Jarvis") != "1"):
            return self.js(403, {"error": "Same-origin request required"})
        if self.path not in ("/api/transcribe", "/api/chat", "/api/voice"):
            return self.js(404, {"error": "Unknown route"})
        try:
            limit = rt.MAX_AUDIO if self.path == "/api/transcribe" else 8192
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError("Invalid request framing")
            size = int(self.headers["Content-Length"])
            if not 1 <= size <= limit:
                return self.js(413, {"error": "Request too large or empty"})
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("Incomplete request")
            if self.path == "/api/transcribe":
                return self.js(200, {"text": rt.transcribe(data)})
            obj = json.loads(data)
            if not isinstance(obj, dict):
                raise ValueError("Expected object")
            if self.path == "/api/chat":
                result = rt.chat(obj.get("text"), obj.get("profanity", 3), obj.get("think", False))
                result.pop("prompt")
                return self.js(200, result)
            return self.send(200, voice.synthesize(obj.get("text")), "audio/wav")
        except (ValueError, TypeError, KeyError):
            return self.js(400, {"error": "Invalid input"})
        except Exception as exc:
            self.log_error("Inference error: %s", type(exc).__name__)
            return self.js(503, {"error": "Local inference failed; inspect terminal and run doctor"})

def serve():
    rt.check_assets()
    rt.model_identity()
    with HTTPServer((HOST, PORT), Handler) as server:
        print(f"JARVIS: {ORIGIN}", flush=True)
        server.serve_forever()

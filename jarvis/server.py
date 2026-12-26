"""Loopback-only HTTP interface; explicit routes, no arbitrary file access."""
import json
import threading
from . import ghost, gpu, broker, intent, studio, live_studio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import runtime as rt

HOST, PORT = "127.0.0.1", 8765
ORIGIN = f"http://{HOST}:{PORT}"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/core.js": ("core.js", "text/javascript; charset=utf-8"),
          "/speech.js": ("speech.js", "text/javascript; charset=utf-8"),
          "/operations.js": ("operations.js", "text/javascript; charset=utf-8")}
voice = rt.Voice()
voice_lock = threading.Lock()
transcribe_lock = threading.Lock()
operations = broker.Broker(broker.Audit(rt.ASSETS / "operations.jsonl"))
OP_ROUTES = ("/api/operations/status", "/api/operations/policy", "/api/operations/propose",
             "/api/operations/interpret", "/api/operations/decide", "/api/operations/ledger")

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
        if self.path == "/api/profiles":
            return self.js(200, {**rt.profiles(), "opt_in_required": not rt.ALLOW_UNHINGED})
        if self.path == "/api/telemetry":
            return self.js(200, {**rt.telemetry(), "gpu":gpu.telemetry()})
        return self.js(404, {"error": "Unknown route"})

    def do_POST(self):
        if (not self.allowed() or self.headers.get("Origin") != ORIGIN
                or self.headers.get("X-Jarvis") != "1"):
            return self.js(403, {"error": "Same-origin request required"})
        if self.path not in ("/api/transcribe", "/api/chat", "/api/compare", "/api/voice", "/api/stream", "/api/studio", "/api/cancel", "/api/memory/clear") + OP_ROUTES:
            return self.js(404, {"error": "Unknown route"})
        try:
            limit = rt.MAX_AUDIO if self.path == "/api/transcribe" else 8192
            if self.path == "/api/stream":
                # Current prompt plus three bounded pairs, including JSON escaping.
                limit = 24 * 1024
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError("Invalid request framing")
            size = int(self.headers["Content-Length"])
            if not 1 <= size <= limit:
                return self.js(413, {"error": "Request too large or empty"})
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("Incomplete request")
            if self.path == "/api/transcribe":
                if not transcribe_lock.acquire(blocking=False):
                    return self.js(409, {"error":"Transcription busy"})
                try:
                    return self.js(200, {"text": rt.transcribe(data)})
                finally:
                    transcribe_lock.release()
            obj = json.loads(data)
            if not isinstance(obj, dict):
                raise ValueError("Expected object")
            if self.path in OP_ROUTES:
                return self.operation_reply(obj)
            if self.path == "/api/cancel":
                return self.js(200, {"requested":ghost.cancel(obj.get("id"))})
            if self.path == "/api/memory/clear":
                ghost.clear()
                return self.js(200, {"cleared":True})
            if self.path == "/api/studio":
                return self.stream_reply(live_studio.config(obj), stage=True)
            if self.path == "/api/stream":
                return self.stream_reply(live_studio.chat_config(obj))
            if self.path in ("/api/chat", "/api/compare"):
                import uuid
                compare = self.path == "/api/compare"
                config = ghost.config(obj) if compare else None
                key = config["id"] if compare else str(uuid.uuid4())
                event = ghost.acquire(key)
                if event is None:
                    return self.js(409, {"error":"Inference busy"})
                try:
                    if compare:
                        result = ghost.compare(config, event)
                    else:
                        result = rt.chat(obj.get("text"), obj.get("profanity", 3), obj.get("think", False),
                                         profile=obj.get("profile","stock"), persona=obj.get("persona","british"),
                                         sarcasm=obj.get("sarcasm",3))
                        result.pop("prompt")
                        if studio.blocked(result["persona"], result["route"], obj["text"], result["answer"]):
                            message = ("Response withheld. In an emergency contact local emergency services now."
                                       if result["route"] == "urgent" else "Studio reply withheld.")
                            return self.js(422, {"error": message})
                finally:
                    ghost.release(key)
                # A client may immediately submit the next turn after receiving the body.
                return self.js(200, result)
            if not voice_lock.acquire(blocking=False):
                return self.js(409, {"error":"Voice busy; retry after current sentence"})
            try:
                return self.send(200, voice.synthesize(obj.get("text"), obj.get("speed",1.0)), "audio/wav")
            finally:
                voice_lock.release()
        except rt.ProfileUnavailable as exc:
            return self.js(503, {"error": str(exc)})
        except ghost.Cancelled:
            return self.js(409, {"error": "Comparison cancelled"})
        except (ValueError, TypeError, KeyError):
            return self.js(400, {"error": "Invalid input"})
        except Exception as exc:
            self.log_error("Inference error: %s", type(exc).__name__)
            return self.js(503, {"error": "Local inference failed; inspect terminal and run doctor"})

    def operation_reply(self, obj):
        route=self.path
        required={
            "/api/operations/status":set(),
            "/api/operations/ledger":set(),
            "/api/operations/policy":{"enabled","allowed","revision"},
            "/api/operations/propose":{"capability","revision"},
            "/api/operations/interpret":{"text","revision"},
            "/api/operations/decide":{"token","approve"},
        }
        if set(obj)!=required[route]:
            raise ValueError("Invalid operation request fields")
        if route.endswith("/status"):
            result=operations.status()
        elif route.endswith("/ledger"):
            result={"receipts":operations.ledger()}
        elif route.endswith("/policy"):
            result=operations.configure(obj["enabled"],obj["allowed"],obj["revision"])
        elif route.endswith("/propose"):
            result=operations.propose(obj["capability"],obj["revision"])
        elif route.endswith("/decide"):
            result={"receipt":operations.decide(obj["token"],obj["approve"])}
        else:
            state=operations.status()
            if type(obj["revision"]) is not int or obj["revision"]!=state["revision"] or not state["enabled"]:
                raise ValueError("Operation policy not enabled or stale")
            import uuid
            key=str(uuid.uuid4())
            if ghost.acquire(key) is None:
                return self.js(409,{"error":"Inference busy"})
            try:
                selected=intent.propose(obj["text"],state["allowed"])
            finally:
                ghost.release(key)
            result=operations.propose(selected,state["revision"]) if selected else {"no_proposal":True}
        return self.js(200,result)

    def stream_reply(self, c, *, stage=False):
        event=ghost.acquire(c["id"])
        if event is None:
            return self.js(409, {"error":"Inference busy; previous request may still be stopping"})
        def emit(frame):
            self.wfile.write(json.dumps(frame,ensure_ascii=False).encode()+b"\n")
            self.wfile.flush()
        try:
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cross-Origin-Resource-Policy","same-origin")
            self.send_header("Connection","close")
            self.end_headers()
            self.close_connection=True
            from contextlib import closing
            if ghost.turn_kind(c) == "urgent":
                emit({"type":"urgent"})
            respond = live_studio.perform if stage else live_studio.chat
            with closing(respond(c,event)) as frames:
                for frame in frames:
                    emit(frame)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            event.set()
        except ghost.Cancelled:
            try:
                emit({"type":"cancelled"})
            except OSError:
                pass
        except Exception as exc:
            self.log_error("Stream failed: %s",type(exc).__name__)
            try:
                message = str(exc) if isinstance(exc,rt.ProfileUnavailable) else "Local inference failed; inspect terminal"
                emit({"type":"error","error":message})
            except OSError:
                pass
        finally:
            ghost.release(c["id"])

def serve():
    rt.check_assets()
    rt.model_identity()
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        print(f"JARVIS: {ORIGIN}", flush=True)
        if rt.ALLOW_UNHINGED:
            print("Unhinged opted in. Select a model or Studio cast after local verification.", flush=True)
        else:
            print("Stock only. To enable Unhinged in Conversation and Studio, restart with serve --unhinged.", flush=True)
        server.serve_forever()

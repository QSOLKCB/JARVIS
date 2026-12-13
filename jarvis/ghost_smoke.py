"""Real streamed HTTP inference with opt-in memory and actual sentence speech."""
import json
from pathlib import Path
import tempfile
import threading
import urllib.request
import uuid
import wave
from http.server import ThreadingHTTPServer
from . import ghost, runtime as rt, server

def smoke():
    out=Path("evidence/jarvis-002")
    out.mkdir(parents=True,exist_ok=False)
    original=ghost.HISTORY
    with tempfile.TemporaryDirectory() as tmp:
        ghost.HISTORY=Path(tmp)/"memory.sqlite"
        http=ThreadingHTTPServer((server.HOST,server.PORT),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        def post(route,payload):
            req=urllib.request.Request(server.ORIGIN+route,data=json.dumps(payload).encode(),
                headers={"Content-Type":"application/json","X-Jarvis":"1","Origin":server.ORIGIN})
            return rt.OPENER.open(req,timeout=240)
        def ask(text,memory):
            with post("/api/stream",{"id":str(uuid.uuid4()),"text":text,"memory":memory,"profanity":0,"sarcasm":0}) as response:
                frames=[json.loads(raw) for raw in response]
            if not frames or frames[-1]["type"]!="done" or any(f["type"]!="delta" for f in frames[:-1]):
                raise RuntimeError("Invalid real stream")
            answer="".join(f["text"] for f in frames[:-1])
            rt.validate_text(answer)
            return frames,answer
        try:
            frames,answer=ask("Reply with one short sentence containing the word country.",True)
            (out/"stream.json").write_text(json.dumps(frames,indent=2))
            if "country" not in answer.lower():
                raise RuntimeError("Missing required response word")
            if ghost.history()[-1]["content"]!=answer.strip():
                raise RuntimeError("Completed stream not saved")
            with post("/api/voice",{"text":answer,"speed":1.0}) as response:
                audio=response.read()
            (out/"response.wav").write_bytes(audio)
            with wave.open(str(out/"response.wav"),"rb") as w:
                if w.getframerate()!=24000 or w.getnframes()<2400:
                    raise RuntimeError("Invalid stream audio")
            back=rt.transcribe(audio)
            (out/"response-transcription.txt").write_text(back)
            if "country" not in back.lower():
                raise RuntimeError("Roundtrip missing required word")
            with post("/api/memory/clear",{}) as response:
                if not json.load(response)["cleared"]:
                    raise RuntimeError("Memory clear failed")
            if ghost.history():
                raise RuntimeError("History not empty")
            (out/"receipt.json").write_text(json.dumps({"status":"PASS","scope":"real streamed HTTP inference, speech and memory","model_digest":frames[-1]["model_digest"]},indent=2))
            print("REAL_STREAM_PIPELINE_PASS")
        except Exception as exc:
            (out/"receipt.json").write_text(json.dumps({"status":"FAIL","error":str(exc)}))
            raise
        finally:
            http.shutdown()
            http.server_close()
            thread.join()
            ghost.HISTORY=original
            (out/"SHA256SUMS").write_text("".join(f"{rt.digest(p)}  {p.name}\n" for p in sorted(out.iterdir()) if p.name!="SHA256SUMS"))

if __name__=="__main__":
    smoke()

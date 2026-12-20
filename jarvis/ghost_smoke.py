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
from .smoke import fixture_bytes, require_country, speech_task

def controlled_stream(post, task, out):
    """Match the non-streaming CPU check without exposing sampling knobs over HTTP."""
    request = dict(id=str(uuid.uuid4()), text=task, memory=True, profanity=0, sarcasm=0)
    decoding = dict(temperature=0.0, seed=42)
    (out/"request.json").write_text(json.dumps(dict(request=request, decoding=decoding), indent=2))

    # Only this standalone smoke process hosts the temporary HTTP server.
    # Keep the normal context and token limits, and restore sampling on failure.
    original = rt.sampling_options
    def greedy(*args, **kwargs):
        return {**original(*args, **kwargs), **decoding}

    rt.sampling_options = greedy
    try:
        with post("/api/stream", request) as response:
            frames = [json.loads(raw) for raw in response]
    finally:
        rt.sampling_options = original
    (out/"stream.json").write_text(json.dumps(frames, indent=2))
    if (not frames or frames[-1].get("type") != "done"
            or any(f.get("type") != "delta" for f in frames[:-1])):
        raise RuntimeError("Invalid real stream")
    answer = rt.validate_text("".join(f["text"] for f in frames[:-1]))
    require_country(answer, "Streamed model response")
    if frames[-1].get("memory_saved") is not True or ghost.history() != [
            {"role": "user", "content": task}, {"role": "assistant", "content": answer}]:
        raise RuntimeError("Completed stream not saved")
    return frames[-1], answer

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
        try:
            transcript = rt.transcribe(fixture_bytes())
            (out/"transcription.txt").write_text(transcript+"\n")
            terminal, answer = controlled_stream(post, speech_task(transcript), out)
            with post("/api/voice",{"text":answer,"speed":1.0}) as response:
                audio=response.read()
            (out/"response.wav").write_bytes(audio)
            with wave.open(str(out/"response.wav"),"rb") as w:
                if w.getframerate()!=24000 or w.getnframes()<2400:
                    raise RuntimeError("Invalid stream audio")
            back=rt.transcribe(audio)
            (out/"response-transcription.txt").write_text(back)
            require_country(back, "Streamed roundtrip speech")
            with post("/api/memory/clear",{}) as response:
                if not json.load(response)["cleared"]:
                    raise RuntimeError("Memory clear failed")
            if ghost.history():
                raise RuntimeError("History not empty")
            (out/"receipt.json").write_text(json.dumps({"status":"PASS","scope":"real streamed HTTP inference, speech and memory","model_digest":terminal["model_digest"]},indent=2))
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

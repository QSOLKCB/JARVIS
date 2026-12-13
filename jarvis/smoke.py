"""Real CPU pipeline qualification, synthetic independent eSpeak input."""
import json
from pathlib import Path
import re
import subprocess
import time
import wave
from . import runtime as rt

def smoke():
    out = Path("evidence/jarvis-001")
    out.mkdir(parents=True, exist_ok=False)
    def write(name, data):
        (out / name).write_text(json.dumps(data, indent=2) + "\n")
    write("environment.json", rt.doctor())
    subprocess.run(["espeak-ng", "-v", "en-us", "-s", "140", "-w",
                    str(out / "input.wav"), "Please say the word hello."], check=True, timeout=30)
    times = {}
    start = time.monotonic()
    text = rt.transcribe((out / "input.wav").read_bytes())
    times["transcribe_seconds"] = time.monotonic() - start
    (out / "transcription.txt").write_text(text + "\n")
    if not re.search(r"\bhello\b", text, re.I):
        raise RuntimeError("Fixture transcription missing expected word")
    start = time.monotonic()
    answer = rt.chat(text, profanity=0)
    times["chat_seconds"] = time.monotonic() - start
    write("response.json", answer)
    if not re.search(r"\bhello\b", answer["answer"], re.I):
        raise RuntimeError("Model response missing expected word")
    start = time.monotonic()
    audio = rt.Voice().synthesize(answer["answer"])
    times["tts_seconds"] = time.monotonic() - start
    (out / "response.wav").write_bytes(audio)
    with wave.open(str(out / "response.wav"), "rb") as w:
        if w.getframerate() != 24000 or w.getnframes() < 2400:
            raise RuntimeError("Invalid synthesized WAV")
        times["audio_seconds"] = w.getnframes() / w.getframerate()
    back = rt.transcribe(audio)
    (out / "response-transcription.txt").write_text(back + "\n")
    if not re.search(r"\bhello\b", back, re.I):
        raise RuntimeError("Roundtrip speech missing expected word")
    write("receipt.json", {"status": "PASS", "scope": "synthetic single-turn CPU speech-to-speech",
                           "timings": times, "model_digest": answer["model_digest"]})
    (out / "SHA256SUMS").write_text("".join(f"{rt.digest(p)}  {p.name}\n"
                                             for p in sorted(out.iterdir())))
    print("REAL_PIPELINE_PASS")

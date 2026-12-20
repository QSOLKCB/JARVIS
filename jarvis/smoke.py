"""Real CPU pipeline qualification using pinned upstream human speech."""
import hashlib
import json
from pathlib import Path
import re
import time
import wave
from . import runtime as rt

FIXTURE = rt.ASSETS / "whisper.cpp/samples/jfk.wav"
FIXTURE_BLOB = "3184d372cd2f8b804d3a540c70ec50d927b335d2"
FIXTURE_COMMIT = "a8d002cfd879315632a579e73f0148d06959de36"

def words(text):
    return " ".join(re.findall(r"[a-z]+", text.lower()))

def require_fixture_transcript(text):
    normalized = words(text)
    for phrase in ("ask not what your country can do for you",
                   "ask what you can do for your country"):
        if phrase not in normalized:
            raise RuntimeError(f"Fixture transcription missing clause: {phrase}")

def require_country(text, stage):
    if "country" not in words(text).split():
        raise RuntimeError(f"{stage} missing required word: country")

def speech_task(text):
    # Both CPU checks need the same audible word, even if a small model would
    # otherwise paraphrase "country" as "nation". Leave the summary to the model.
    require_fixture_transcript(text)
    return (f"Speech: {text}\n\n"
            "Summarise the message of this speech in one short sentence. "
            'Begin your sentence with the exact words "Your country".')

def fixture_bytes():
    data = FIXTURE.read_bytes()
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if blob != FIXTURE_BLOB:
        raise RuntimeError("Upstream human-speech fixture identity mismatch")
    return data

def smoke():
    out = Path("evidence/jarvis-001")
    out.mkdir(parents=True, exist_ok=False)
    def write(name, data):
        (out / name).write_text(json.dumps(data, indent=2) + "\n")
    times = {}
    stage = "environment"
    try:
        write("environment.json", rt.doctor())
        stage = "fixture"
        (out / "input.wav").write_bytes(fixture_bytes())
        write("fixture.json", {"source": "ggml-org/whisper.cpp:samples/jfk.wav",
                               "commit": FIXTURE_COMMIT, "git_blob": FIXTURE_BLOB,
                               "sha256": rt.digest(out / "input.wav")})
        stage = "transcription"
        start = time.monotonic()
        text = rt.transcribe((out / "input.wav").read_bytes())
        times["transcribe_seconds"] = time.monotonic() - start
        (out / "transcription.txt").write_text(text + "\n")
        task = speech_task(text)
        stage = "chat"
        start = time.monotonic()
        answer = rt.chat(task, profanity=0, greedy=True)
        times["chat_seconds"] = time.monotonic() - start
        write("response.json", answer)
        require_country(answer["answer"], "Model response")
        stage = "synthesis"
        start = time.monotonic()
        audio = rt.Voice().synthesize(answer["answer"])
        times["tts_seconds"] = time.monotonic() - start
        (out / "response.wav").write_bytes(audio)
        with wave.open(str(out / "response.wav"), "rb") as w:
            if w.getframerate() != 24000 or w.getnframes() < 2400:
                raise RuntimeError("Invalid synthesized WAV")
            times["audio_seconds"] = w.getnframes() / w.getframerate()
        stage = "roundtrip"
        back = rt.transcribe(audio)
        (out / "response-transcription.txt").write_text(back + "\n")
        require_country(back, "Roundtrip speech")
        write("receipt.json", {"status": "PASS",
                               "scope": "controlled human-speech CPU pipeline",
                               "timings": times, "model_digest": answer["model_digest"]})
        print("REAL_PIPELINE_PASS")
    except Exception as exc:
        write("receipt.json", {"status": "FAIL", "stage": stage,
                               "error": str(exc), "timings": times})
        raise
    finally:
        (out / "SHA256SUMS").write_text("".join(f"{rt.digest(p)}  {p.name}\n"
                                                 for p in sorted(out.iterdir())
                                                 if p.name != "SHA256SUMS"))

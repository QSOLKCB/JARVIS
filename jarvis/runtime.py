"""Bounded local inference adapters. No model-selected tools."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request
import wave

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / ".runtime"
MANIFEST = ROOT / "models/manifest.json"
MAX_AUDIO = 8 * 1024 * 1024
MAX_TEXT = 1600
MAX_ANSWER = 3200
MAX_RAW_ANSWER = 6400
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:8b")
UNHINGED = "hf.co/getoptiplexed/unhinged-jarvis:Q4_K_M"
UNHINGED_SHA256 = "0fab210e33d434c3e6bc77818d512bc1c533d7975c0564583c0f4e7b0e4452ce"
ALLOW_UNHINGED = os.environ.get("JARVIS_UNHINGED") == "1"
PERSONAS = {
    "subagent": "You are The Disgruntled Subagent. Speak in concise, conversational studio language. "
                "Be precise on real work. Save the theatrics for banter.",
    "prompter": "You are The Generational Prompter. Speak in short, conversational game studio language. "
                "Be precise on real work. Save the theatrics for banter.",
    "british": "You are a competent British butler with impeccable manners and a taste for understatement.",
    "scottish": "You are a Scottish butler with a Glaswegian sense of humour. Speak natural conversational Scottish English. "
                "Prefer a dry observation to exaggerated phonetic spellings or stock Scottish phrases.",
    "australian": "You are a senior systems engineer from Adelaide. Speak contemporary Australian English. "
                  "Let dry timing and understatement carry the accent. Ordinary words are fine. "
                  "Skip stock greetings, tourist slang and phonetic spellings.",
}
OLLAMA = "http://127.0.0.1:11434"
PERSONALITY = (ROOT / "personalities/butler.txt").read_text()
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Local Ollama redirect refused")

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def check_assets():
    m = json.loads(MANIFEST.read_text())
    expected = {ASSETS / m["whisper"]["file"]: m["whisper"]["sha256"]}
    expected.update({ASSETS / "kokoro" / p: h for p, h in m["kokoro"]["files"].items()})
    result = {}
    for p, expected_hash in expected.items():
        actual = digest(p)
        if actual != expected_hash:
            raise RuntimeError(f"Asset digest mismatch: {p.name}")
        result[str(p.relative_to(ROOT))] = actual
    return result

def api(path, payload=None):
    req = urllib.request.Request(OLLAMA + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with OPENER.open(req, timeout=180) as r:
        raw = r.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise RuntimeError("Ollama response too large")
    return json.loads(raw)

class ProfileUnavailable(RuntimeError):
    pass

def model_name(profile="stock"):
    if profile == "stock" and MODEL in ("qwen3:8b", "qwen3:0.6b"):
        return MODEL
    if profile == "unhinged":
        if not ALLOW_UNHINGED:
            raise ProfileUnavailable("Start JARVIS with JARVIS_UNHINGED=1 to enable the optional local model.")
        return UNHINGED
    raise ValueError("Unsupported local model profile")

def model_identity(profile="stock"):
    name = model_name(profile)
    for model in api("/api/tags").get("models", []):
        if model.get("name") != name or not model.get("digest"):
            continue
        if profile == "unhinged":
            # /api/tags identifies the manifest. Check the actual FROM layer separately.
            info = api("/api/show", {"model": name})
            template = info.get("template") or ""
            source = info.get("modelfile") or ""
            if (info.get("remote_host") or info.get("remote_model") or
                    not re.search(r"(?m)^FROM [^\n]*sha256[-:]" + UNHINGED_SHA256 + r"[ \t]*$", source)):
                raise ProfileUnavailable("Unexpected Unhinged model layer. Check the local Q4_K_M installation.")
            if not all(token in template for token in ("/no_think", "$.IsThinkSet", "not $.Think", "</think>")):
                raise ProfileUnavailable("Missing thinking toggle. Refresh with ollama pull " + name)
        return model["digest"]
    raise ProfileUnavailable("Local model missing. Run ollama pull " + name)

def profiles():
    result = {"stock": model_name(), "unhinged": False}
    try:
        model_identity("unhinged")
    except ProfileUnavailable as exc:
        result["reason"] = str(exc)
    except (OSError, RuntimeError, ValueError, AttributeError, TypeError):
        result["reason"] = "Cannot inspect local Ollama. Check the service and reload."
    else:
        result.update(unhinged=True, optional_model=UNHINGED)
    return result

def validate_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise ValueError("Expected 1–1600 characters of text")
    return value.strip()

PROFANITY = (
    "Use plain language with no profanity.",
    "Only very mild exclamations.",
    "Occasional mild swearing.",
    "Natural pub-style swearing when it improves the joke.",
    "Swear naturally when it sharpens a punchline. No quota.",
    "Maximum profanity: strong swearing is welcome in banter. Never pad a line with abuse. "
    "Keep serious guidance respectful.",
)

def prompt_for(profanity, persona="british", *, serious=False, banter=True):
    if not isinstance(persona, str) or persona not in PERSONAS:
        raise ValueError("Unsupported personality")
    if type(profanity) is not int or not 0 <= profanity <= 5:
        raise ValueError("Profanity level must be 0–5")
    if serious:
        return PERSONALITY.format(persona="Give clear, practical guidance without roleplay.")
    tone = PROFANITY[profanity]
    if not banter and profanity >= 3:
        tone = ("Maximum profanity allowed. " if profanity == 5 else "") + "Keep the focus on the question."
    return PERSONALITY.format(persona=PERSONAS[persona]) + f"\nProfanity: {profanity}/5. " + tone

def sampling_options(profanity, think, num_predict):
    # Keep the professional CI profile conservative. Restore the owner's
    # successful sampling settings at maximum comedy intensity.
    return {"num_ctx": 4096, "num_predict": num_predict,
            "temperature": 0.8 if profanity >= 4 and not think else 0.4,
            "top_p": 0.9,
            "repeat_penalty": 1.12 if profanity >= 4 and not think else 1.1,
            "repeat_last_n": 128 if profanity >= 4 and not think else 64}


def validate_answer(value):
    if not isinstance(value,str) or not value.strip() or len(value)>MAX_ANSWER:
        raise ValueError("Invalid or oversized answer")
    return value.strip()

def chat(text, profanity=3, think=False, *, profile="stock", persona="british", sarcasm=3,
         greedy=False):
    text = validate_text(text)
    if type(think) is not bool:
        raise ValueError("Invalid thinking setting")
    from . import dialogue, plain, brevity
    if type(sarcasm) is not int or not 0 <= sarcasm <= 5:
        raise ValueError("Invalid sarcasm")
    identity = model_identity(profile)
    kind = dialogue.route(text, sarcasm=sarcasm, persona=persona)
    system, _ = dialogue.system(text,kind,persona=persona,profanity=profanity,
                                sarcasm=sarcasm,verbosity=1)
    payload = {"model": model_name(profile), "stream": False, "think": think,
               "messages": [{"role": "system", "content": system},
                            dialogue.user_message(text,kind,persona)],
               "options": sampling_options(0 if kind=='urgent' else profanity, think, brevity.budget(1,think))}
    if greedy:
        payload["options"].update(temperature=0.0, seed=42)
    r = api("/api/chat", payload)
    if r.get("done_reason") == "length":
        raise RuntimeError("Model exhausted token budget; incomplete response")
    answer = validate_answer(plain.normalize(r["message"]["content"],banter=kind=="banter"))
    if model_identity(profile) != identity:
        raise RuntimeError("Model identity changed during inference")
    return {"answer": answer, "route": kind, "model": payload["model"], "persona": persona, "model_digest": identity,
            "prompt": payload, "eval_count": r.get("eval_count"),
            "eval_duration_ns": r.get("eval_duration")}

def audio_format(data):
    # Admit only browser recording containers and ordinary WAV; no playlists.
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == bytes.fromhex("1a45dfa3"):
        return "matroska"
    if data[:4] == b"OggS":
        return "ogg"
    if data[4:8] == b"ftyp":
        return "mov"
    raise ValueError("Unsupported audio container")

def transcribe(data):
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_AUDIO:
        raise ValueError("Invalid audio size")
    fmt = audio_format(data)
    cli = ASSETS / "whisper.cpp/build/bin/whisper-cli"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        source, wav, output = folder / "input", folder / "input.wav", folder / "out"
        source.write_bytes(data)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist",
                        "file,pipe", "-f", fmt, "-i", str(source), "-t", "30", "-ar", "16000",
                        "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                       check=True, timeout=30, capture_output=True)
        subprocess.run([str(cli), "-m", str(ASSETS / "ggml-tiny.en.bin"),
                        "-f", str(wav), "-l", "en", "-nt", "-otxt", "-of", str(output),
                        "-t", "4", "-ng"], check=True, timeout=120, capture_output=True)
        return validate_text(output.with_suffix(".txt").read_text().strip())

# Strip only recognised marked theatrical cues, never arbitrary emphasis.
STAGE_CUE = re.compile(r"\*{1,2}(?:ahem|sighs?|snaps fingers|clears throat|chuckles|laughs|rolls eyes)\s*[.!…]?\*{1,2}", re.I)

def spoken_text(text):
    text = validate_text(text)
    text = STAGE_CUE.sub("", text)
    return validate_text(re.sub(r"[*#_]+", "", text))


class Voice:
    def __init__(self):
        self.pipeline = None

    def synthesize(self, text, speed=1.0):
        if type(speed) not in (int, float) or not 0.75 <= speed <= 1.5:
            raise ValueError("Invalid speech speed")
        text = spoken_text(text)
        import numpy as np
        import torch
        import spacy
        from kokoro import KModel, KPipeline
        if self.pipeline is None:
            check_assets()
            if not spacy.util.is_package("en_core_web_sm"):
                raise RuntimeError("Provision en_core_web_sm before offline inference")
            torch.set_num_threads(min(4, os.cpu_count() or 1))
            p = ASSETS / "kokoro"
            model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(p / "config.json"),
                           model=str(p / "kokoro-v1_0.pth")).to("cpu").eval()
            self.pipeline = KPipeline(lang_code="b", repo_id="hexgrad/Kokoro-82M",
                                      model=model, device="cpu")
        voice = str(ASSETS / "kokoro/voices/bm_george.pt")
        chunks = []
        for _, _, audio in self.pipeline(text, voice=voice, speed=speed):
            if audio is not None:
                samples = audio.detach().cpu().numpy()
                if not np.isfinite(samples).all():
                    raise RuntimeError("Non-finite speech output")
                chunks.append(samples)
        if not chunks:
            raise RuntimeError("No synthesized audio")
        samples = np.concatenate(chunks)
        if not 0 < len(samples) <= 24000 * 120 or np.max(np.abs(samples)) < 0.001:
            raise RuntimeError("Invalid or silent speech output")
        output = io.BytesIO()
        with wave.open(output, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
        return output.getvalue()

def telemetry():
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, val = line.partition(":")
        if key in ("MemTotal", "MemAvailable"):
            mem[key] = int(val.split()[0]) * 1024
    return {"ram_total_bytes": mem["MemTotal"], "ram_available_bytes": mem["MemAvailable"],
            "load_1m": os.getloadavg()[0], "logical_cpus": os.cpu_count(),
            "time_unix": time.time()}

def doctor():
    import platform
    import importlib.metadata
    return {"assets": check_assets(), "model": MODEL, "model_digest": model_identity(),
            "ollama": api("/api/version"), "profiles": profiles(),
            "personality_sha256": digest(ROOT / "personalities/butler.txt"),
            "platform": platform.platform(), "python": platform.python_version(),
            "packages": {name: importlib.metadata.version(name)
                         for name in ("kokoro", "misaki", "torch", "spacy", "transformers")},
            "telemetry": telemetry()}

"""Small live smoke test against an already running local JARVIS dashboard."""
import argparse
import http.client
import io
import itertools
import json
from pathlib import Path
import uuid
import wave

from . import live_studio, runtime as rt
from .server import HOST, PORT, ORIGIN


def post(route, data):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=600)
    try:
        conn.request("POST", "/api/"+route, json.dumps(data).encode(),
                     {"Origin": ORIGIN, "X-Jarvis": "1", "Content-Type": "application/json"})
        reply = conn.getresponse()
        body = reply.read(8 * 1024 * 1024)
        if reply.status != 200:
            raise RuntimeError(f"{route} HTTP {reply.status}: {body[:300]!r}")
        return body
    finally:
        conn.close()


def check(data, frames, identities):
    if not frames or frames[-1].get("type") != "done":
        return False
    end = frames[-1]
    actors = ["director", "employee"]
    held_attempts = 0
    if "held_cover" in end:
        director = data["director"]
        held_attempts = 2
        expected = dict(reason="studio_held", speaker="director", profile=director,
                        model=rt.model_name(director), model_digest=identities[director],
                        attempts=held_attempts)
        if not data["cover"] or end["held_cover"] != expected:
            return False
    elif data["cover"]:
        actors.append("director")
    if (len(frames) != len(actors)+1 or end.get("route") != "studio" or end.get("memory_saved") is not False
            or end.get("lines") != len(actors)):
        return False
    for role, frame in zip(actors, frames):
        profile = data[role]
        if (frame.get("type") != "scene" or frame.get("speaker") != role
                or frame.get("profile") != profile or frame.get("model") != rt.model_name(profile)
                or frame.get("model_digest") != identities[profile] or not frame.get("text","").strip()
                or frame.get("attempts") not in (1, 2) or not 1 <= frame.get("take", 0) <= frame["attempts"]):
            return False
    return end.get("draws") == held_attempts + sum(f["attempts"] for f in frames[:-1])


def voice_sample(path, text):
    audio = post("voice", dict(text=text, speed=1))
    with wave.open(io.BytesIO(audio)) as wav:
        if ((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000)
                or not wav.getnframes() or len(wav.readframes(wav.getnframes())) != 2*wav.getnframes()):
            raise RuntimeError("Invalid voice sample")
    path.write_bytes(audio)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="explicitly include the opt-in Unhinged model")
    parser.add_argument("--style", choices=live_studio.STYLES, default="disgruntled")
    parser.add_argument("--cover", action="store_true", help="try an optional third line from the director")
    parser.add_argument("--voice", action="store_true", help="preserve one employee WAV per completed cast")
    parser.add_argument("--output", required=True, type=Path, help="new local directory")
    args = parser.parse_args()
    profiles = ("stock", "unhinged") if args.all else ("stock",)
    identities = {p:rt.model_identity(p) for p in profiles}
    out = args.output
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out/"models.json").write_text(json.dumps(identities, indent=2)+"\n")
    failures = 0
    spoken = held = 0
    for director, employee in itertools.product(profiles, repeat=2):
        cast = director+"-"+employee
        print("\n"+cast, flush=True)
        data = dict(id=str(uuid.uuid4()), text="Management allocated $400,000 to a single checkbox.",
                    director=director, employee=employee, style=args.style, cover=args.cover,
                    sarcasm=5, profanity=4)
        try:
            frames = [json.loads(row) for row in post("studio", data).splitlines()]
            (out/(cast+".json")).write_text(json.dumps(dict(request=data, frames=frames), indent=2)+"\n")
            if not check(data, frames, identities):
                print("Incomplete or unexpected scene", frames[-1:] or "empty stream")
                failures += 1
                continue
            for frame in frames[:-1]:
                print(f"  {frame['speaker']:9} {frame['text']}")
            if "held_cover" in frames[-1]:
                held += 1
                print("  Executive Cover-Up withheld after two takes")
            elif args.cover:
                spoken += 1
            print(f"  {frames[-1]['draws']} requests, {frames[-1]['elapsed_ms']/1000:.1f} s")
            if args.voice:
                voice_sample(out/(cast+".wav"), frames[1]["text"])
        except (OSError, RuntimeError, ValueError, http.client.HTTPException, wave.Error, EOFError) as exc:
            failures += 1
            print("Check failed", exc)
    manifest = "".join(f"{rt.digest(p)}  {p.name}\n" for p in sorted(out.iterdir()))
    (out/"SHA256SUMS").write_text(manifest)
    print(f"\n{len(profiles)**2-failures}/{len(profiles)**2} complete · {out}")
    if args.cover:
        print(f"Executive Cover-Up · {spoken} spoken · {held} withheld")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

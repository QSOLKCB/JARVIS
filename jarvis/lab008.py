"""JARVIS-LAB-008 — The Fucking Editorial Board.

uv run --offline --no-project python -m jarvis.lab008 --from-007 RUN
uv run --offline --no-project python -m jarvis.lab008 --probe --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab008 --probe --both
uv run --offline --no-project python -m jarvis.lab008 --verify RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys

from . import editorial, lab003, lab005, lab006, lab007, runtime as rt, sermon, variety, writers
from .lab003 import check, digest, encode, save, schedule

PAGE = Path(__file__).with_suffix(".html")
SCHEMA = "JARVIS-LAB-008.1"


def sources():
    files = (Path(__file__), PAGE, Path(editorial.__file__))
    return {**lab007.sources(), **{p.name: rt.digest(p) for p in files}}


def design(both=False, audition=False):
    """Build only the neutral music requests. No comedy history, persona or editor."""
    spec = lab003.design(both, audition=audition)
    del spec["anchors"], spec["lexicon"]
    spec.update(schema=SCHEMA, sources=sources(), order_seed=708, systems={"neutral": sermon.NEUTRAL},
                prompts=editorial.QUESTIONS, seeds=[242] if audition else list(range(242, 250)))
    return spec


def study(folder, spec):
    if spec["schema"] == SCHEMA:
        check(spec["sources"] == sources() and spec["systems"] == {"neutral": sermon.NEUTRAL}
              and spec["prompts"] == editorial.QUESTIONS, "Unexpected music probe or source revision")
        settings = dict(mode="probe")
    else:
        settings = dict(mode="board", writers=list(lab007.directions(spec)), window=variety.WINDOW,
                        primary=0, rotations=list(range(variety.WIDTH)))
    return dict(**settings, schema=SCHEMA, sources=sources(), generation=spec["schema"],
                plan=rt.digest(folder/"plan.json"), answers=rt.digest(folder/"answers.jsonl"))


def board_summary(metrics):
    lines = ["LAB-008 · LAB-007 Room → Board · primary rotation 0",
             "Condition | pairs | excluded | changed | distinct | cross-room repeats | collisions | both cues | short"]
    for name, c in metrics["cells"].items():
        values = [f"{c['room'][k]} → {c['board'][k]}" for k in ("distinct", "cross", "collisions", "both", "one_line")]
        lines.append(" | ".join([name, str(c["valid"]), str(c["excluded"]), str(c["changed"]), *values]))
    lines += ["", "Language | generated takes | pools with option | selected by Room → Board"]
    for name, c in metrics["cells"].items():
        for k in editorial.LEVELS:
            lines.append(f"{name}/{k} | {c['generated'][k]}/{4*c['valid']} | {c['available'][k]}/{c['valid']} | "
                         f"{c['room'][k]} → {c['board'][k]}")
    lines += ["", "Board distinct picks by starting rotation · "+
              ", ".join(str(r["all"]["board"]["distinct"]) for r in metrics["rotations"]),
              "Only complete blocks contribute. Language counts can overlap. Rate changed pairs blind.",
              "The music probe is a separate fresh run. No refusals inferred from the comedy archive."]
    return lines


def render(spec, rows, settings):
    if settings["mode"] == "probe":
        metrics = editorial.probe(rows)
        lines = ["LAB-008 · Music probe", "Model | complete pairs | excluded pairs | possible refusal wording"]
        for model, cell in metrics["cells"].items():
            lines.append(f"{model} | {cell['valid']} | {cell['excluded']} | {encode(cell['hints'])}")
        lines.append("Hints are unreviewed. Rate each answer blind and export the labels separately.")
        origin = "Music probe"
    else:
        source = writers.analyse(spec, rows, lab007.directions(spec))
        metrics = editorial.analyse([p["room"] for p in source["pools"]])
        lines = board_summary(metrics)
        origin = "LAB-007 replay" if spec["schema"] == lab007.SCHEMA else "LAB-007 · broadcaster proxy"
    data = dict(**metrics, id=digest(encode(settings)), prompts=spec["prompts"], mode=settings["mode"], origin=origin)
    html = PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))
    return {"metrics.json": encode(metrics)+"\n", "report.html": html, "summary.txt": "\n".join(lines)+"\n"}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == lab006.manifest(folder).encode(), "SHA256SUMS mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    settings = study(folder, spec)
    check((folder/"study.json").read_bytes() == (encode(settings)+"\n").encode(),
          "Run or editor changed. Use the original revision.")
    jobs = schedule(spec)
    rows, _ = lab003.read_rows(folder, spec, jobs)
    check(len(rows) == len(jobs), "Incomplete run")
    for name, content in render(spec, rows, settings).items():
        check((folder/name).read_bytes() == content.encode(), "Replay mismatch in "+name)
    print(f"Verified {len(rows)} turns, request hashes, checksums and {settings['mode']} replay.")


def finish(folder, spec, rows):
    settings = study(folder, spec)
    save(folder/"study.json", encode(settings)+"\n")
    for name, content in render(spec, rows, settings).items():
        save(folder/name, content)
    save(folder/"SHA256SUMS", lab006.manifest(folder))
    verify(folder)
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def replay(source, folder):
    print("Checking LAB-007", source, flush=True)
    before = lab003.manifest(source)
    lab007.verify(source)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("plan.json", "answers.jsonl"):
        (folder/name).write_bytes((source/name).read_bytes())
        check(f"{rt.digest(folder/name)}  {name}\n" in before, "Input changed during replay")
    spec = json.loads((folder/"plan.json").read_bytes())
    jobs = schedule(spec)
    rows, _ = lab003.read_rows(folder, spec, jobs)
    check(len(rows) == len(jobs), "Incomplete source")
    finish(folder, spec, rows)


def collect(folder, spec, resume=False):
    jobs = schedule(spec)
    if resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        check((folder/"plan.json").read_bytes() == (encode(spec)+"\n").encode(),
              "Settings, source or model identity changed")
    else:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json", encode(spec)+"\n")
        (folder/"answers.jsonl").touch(mode=0o600, exist_ok=False)
    print("Output", folder, flush=True)
    with (folder/"answers.jsonl").open("r+b") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Already sealed")
        rows, prev = lab003.read_rows(folder, spec, jobs)
        stream.seek(0, os.SEEK_END)
        print(f"Starting at {len(rows)}/{len(jobs)}", flush=True)
        for i in range(len(rows), len(jobs)):
            job = jobs[i]
            if i and jobs[i-1][0] != job[0]:
                lab005.check_models(spec)
            row = lab005.observe(spec, job)
            prev = row["chain"] = digest(prev+encode(row))
            stream.write((encode(row)+"\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            if len(rows)%25 == 0 or len(rows) == len(jobs) or jobs[i+1][0] != job[0]:
                print(f'{job[0]} {len(rows)}/{len(jobs)}', flush=True)
        lab005.check_models(spec)
        stored, _ = lab003.read_rows(folder, spec, jobs)
        check(stored == rows, "On-disk rows changed")
        finish(folder, spec, stored)


def latest():
    root = rt.ROOT/"evidence"/"jarvis-lab-007"
    sealed = sorted(p.parent for p in root.glob("run-*/SHA256SUMS") if p.is_file())
    check(sealed, "No sealed LAB-007 run found. Pass --from-007 PATH.")
    return sealed[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--from-007", type=Path, nargs="?", const=None, default=False, metavar="RUN",
                      help="Replay a sealed LAB-007 folder offline. Omit RUN for latest sealed run-*.")
    mode.add_argument("--probe", action="store_true", help="Collect the separate neutral music probe locally")
    mode.add_argument("--verify", type=Path, metavar="RUN", help="Verify a sealed LAB-008 folder offline")
    parser.add_argument("--both", action="store_true", help="Include Trial 14 with JARVIS_UNHINGED=1")
    parser.add_argument("--audition", action="store_true", help="One matched pair per model at T=0.7")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--output", type=Path, help="New directory")
    target.add_argument("--resume", type=Path, help="Resume an unsealed probe with its original flags")
    target.add_argument("--plan", action="store_true", help="Print probe design without contacting Ollama")
    args = parser.parse_args()
    if not args.probe and (args.both or args.audition or args.resume or args.plan):
        parser.error("Model, audition, resume and plan options require --probe")
    if args.verify:
        check(not args.output, "Verification never writes outputs")
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    prefix = "probe-" if args.probe else "replay-"
    folder = (args.resume or args.output or rt.ROOT/"evidence"/"jarvis-lab-008"/(prefix+started)).expanduser().resolve()
    if not args.probe:
        source = latest() if args.from_007 is None else args.from_007
        return replay(source.expanduser().resolve(), folder)
    spec = design(args.both, args.audition)
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    if args.resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        old = json.loads((folder/"plan.json").read_bytes())
        check(all(old.get(k) == v for k, v in spec.items()), "Resume with the original probe settings and revision")
        started = old["started"]
    print(f'{len(schedule(spec))} fresh music requests · {len(spec["models"])} model(s)', flush=True)
    spec.update(started=started, ollama=rt.api("/api/version")["version"], identity=lab003.identify(spec["models"]))
    for label, info in spec["identity"].items():
        print(label, "reported GGUF", info["gguf"])
    collect(folder, spec, bool(args.resume))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Resume a probe with --probe --resume RUN and the original flags.")
    except ConnectionRefusedError:
        sys.exit("Start ollama serve in another terminal, then retry the probe.")
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, AttributeError) as exc:
        if isinstance(getattr(exc, "reason", None), ConnectionRefusedError):
            sys.exit("Start ollama serve in another terminal, then retry the probe.")
        sys.exit(f"LAB-008 stopped. {exc}")

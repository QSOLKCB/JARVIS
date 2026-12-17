"""JARVIS-LAB-006 — The Department of Fucking Variety.

uv run --offline --no-project python -m jarvis.lab006 --from-005 OLD_RUN
uv run --offline --no-project python -m jarvis.lab006 --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab006 --both
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab006 --both --resume RUN
uv run --offline --no-project python -m jarvis.lab006 --verify RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys

from . import lab003, lab005, runtime as rt, variety
from .lab003 import check, digest, encode, save, schedule

PAGE = Path(__file__).with_suffix(".html")
SCHEMA = "JARVIS-LAB-006.1"


def sources():
    files = (Path(__file__), PAGE, Path(variety.__file__), Path(lab005.__file__))
    return {**lab005.sources(), **{p.name: rt.digest(p) for p in files}}


def design(both=False, seeds=8, audition=False):
    spec = lab005.design(both, seeds, audition)
    if audition:
        spec["seeds"] = [42, 43, 44, 45]
    spec.update(schema=SCHEMA, sources=sources(), order_seed=706)
    list(variety.order(spec))  # Check the pool design before contacting Ollama.
    return spec


def study(folder, spec):
    return dict(schema=SCHEMA, sources=sources(), width=variety.WIDTH, window=variety.WINDOW,
                origin=spec["schema"], plan=rt.digest(folder/"plan.json"),
                answers=rt.digest(folder/"answers.jsonl"))


def render(spec, rows, settings):
    metrics = variety.analyse(spec, rows)
    fields = ("distinct", "repeats", "familiar", "mate", "you", "both", "restates",
              "one_line", "median_words", "explains", "canned", "mild", "strong")
    lines = ["LAB-006 · "+("LAB-005 replay" if spec["schema"] == lab005.SCHEMA else
                           "audition" if spec["audition"] else "fresh run"),
             "Condition | valid | excluded | changed | uniform | tied | first → editor for "+" | ".join(fields)]
    for name, cell in {"all": metrics["all"], **metrics["cells"]}.items():
        def value(key, k):
            v = cell[key][k]
            return str(v) if v is not None else "—"
        counts = [str(cell[k]) for k in ("valid", "excluded", "changed", "uniform", "tied")]
        lines.append(" | ".join([name, *counts, *(value("first", k)+" → "+value("editor", k) for k in fields)]))
    lines += ["", "Counts use complete quartets only. Repeats and familiar openings use each stream’s own",
              "previous eight replies in the same model and system. Read the blind votes for preference."]
    data = dict(**metrics, id=digest(encode(settings)), prompts=spec["prompts"],
                systems=spec["systems"], origin=spec["schema"], audition=spec["audition"])
    html = PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))
    return {"metrics.json": encode(metrics)+"\n", "report.html": html, "summary.txt": "\n".join(lines)+"\n"}


def manifest(folder):
    return lab003.manifest(folder)+rt.digest(folder/"study.json")+"  study.json\n"


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == manifest(folder).encode(), "SHA256SUMS mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    check(spec["schema"] in (lab005.SCHEMA, SCHEMA), "Unexpected generation plan")
    expected = lab005.sources() if spec["schema"] == lab005.SCHEMA else sources()
    settings = study(folder, spec)
    check(spec["sources"] == expected and (folder/"study.json").read_bytes() == (encode(settings)+"\n").encode(),
          "Run or editor changed. Use the original revision.")
    jobs = schedule(spec)
    rows, _ = lab003.read_rows(folder, spec, jobs)
    check(len(rows) == len(jobs), "Incomplete run")
    for name, content in render(spec, rows, settings).items():
        check((folder/name).read_bytes() == content.encode(), "Replay mismatch in "+name)
    print(f"Verified {len(rows)} turns, {len(rows)//variety.WIDTH} pools, request hashes and editor replay.")


def finish(folder, spec, rows):
    settings = study(folder, spec)
    save(folder/"study.json", encode(settings)+"\n")
    for name, content in render(spec, rows, settings).items():
        save(folder/name, content)
    save(folder/"SHA256SUMS", manifest(folder))
    verify(folder)
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def replay(source, folder):
    """Keep the complete original generation plan and chain, including their byte hashes."""
    before = lab003.manifest(source)
    lab005.verify(source)
    spec = json.loads((source/"plan.json").read_bytes())
    list(variety.order(spec))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--both", action="store_true", help="Include local Trial 14. Requires JARVIS_UNHINGED=1.")
    parser.add_argument("--seeds", type=int, help="Multiple of four from 4 to 32, default 8")
    parser.add_argument("--audition", action="store_true", help="Three held-out setups, four seeds, T=0.7")
    parser.add_argument("--output", type=Path, help="New output directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", type=Path, help="Continue a fresh unsealed run")
    mode.add_argument("--verify", type=Path, help="Offline checksums and analysis replay")
    mode.add_argument("--from-005", type=Path, help="Reanalyse a sealed LAB-005 run offline")
    mode.add_argument("--plan", action="store_true", help="Print generation plan without contacting Ollama")
    args = parser.parse_args()
    check(not args.output or not (args.resume or args.verify or args.plan), "Use --output only for new runs")
    if args.verify or args.from_005:
        check(not args.both and not args.audition and args.seeds is None, "Offline mode uses the stored plan")
    if args.verify:
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    prefix = "replay-" if args.from_005 else "audition-" if args.audition else "run-"
    folder = (args.resume or args.output or rt.ROOT/"evidence"/"jarvis-lab-006"/(prefix+started)).expanduser().resolve()
    if args.from_005:
        return replay(args.from_005.expanduser().resolve(), folder)
    if args.resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        old = json.loads((folder/"plan.json").read_bytes())
        check(old["schema"] == SCHEMA, "Expected a fresh LAB-006 run")
        started = old["started"]
        if args.seeds is None and not old["audition"]:
            args.seeds = len(old["seeds"])
        check(("trial14" in old["models"]) == args.both and args.audition == old["audition"],
              "Resume with the original --both and --audition settings")
    check(not args.audition or args.seeds is None, "Audition uses four fixed seeds")
    spec = design(args.both, 8 if args.seeds is None else args.seeds, args.audition)
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    n = len(schedule(spec))
    print(f'{n} turns · {n//variety.WIDTH} pools · {len(spec["models"])} model(s) · 8 directions')
    spec.update(started=started, ollama=rt.api("/api/version")["version"], identity=lab003.identify(spec["models"]))
    for label, info in spec["identity"].items():
        print(label, "reported GGUF", info["gguf"])
    collect(folder, spec, bool(args.resume))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Resume fresh collection with --resume RUN and the same model and audition flags.")
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, AttributeError) as exc:
        sys.exit(f"LAB-006 stopped. {exc}")

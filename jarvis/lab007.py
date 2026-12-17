"""JARVIS-LAB-007 — The Writers' Room.

uv run --offline --no-project python -m jarvis.lab007 --from-006 OLD_RUN
uv run --offline --no-project python -m jarvis.lab007 --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab007 --both
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab007 --both --resume RUN
uv run --offline --no-project python -m jarvis.lab007 --verify RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys

from . import lab003, lab005, lab006, originality, runtime as rt, variety, writers
from .lab003 import check, digest, encode, save, schedule

PAGE = Path(__file__).with_suffix(".html")
SCHEMA = "JARVIS-LAB-007.1"


def sources():
    files = (Path(__file__), PAGE, Path(writers.__file__))
    return {**lab006.sources(), **{p.name: rt.digest(p) for p in files}}


def design(both=False, seeds=8, audition=False):
    spec = lab006.design(both, seeds, audition)
    spec.update(schema=SCHEMA, sources=sources(), order_seed=707, systems=writers.SYSTEMS,
                seeds=list(range(142, 142+len(spec["seeds"]))))
    return spec


def directions(spec):
    if spec["schema"] == SCHEMA:
        check(spec["systems"] == writers.SYSTEMS and spec["sources"] == sources(), "Unexpected LAB-007 plan")
        return writers.SYSTEMS
    for module in (lab005, lab006):
        if spec["schema"] == module.SCHEMA:
            check(spec["sources"] == module.sources() and spec["systems"] == originality.SYSTEMS,
                  "Use the original recording revision and directions")
            return writers.ARCHIVE
    raise ValueError("Unexpected generation plan")


def study(folder, spec):
    return dict(schema=SCHEMA, sources=sources(), width=variety.WIDTH, window=variety.WINDOW,
                generation=spec["schema"], writers=list(directions(spec)),
                plan=rt.digest(folder/"plan.json"), answers=rt.digest(folder/"answers.jsonl"))


def render(spec, rows, settings):
    systems = directions(spec)
    metrics = writers.analyse(spec, rows, systems)
    origin = ("Archive · broadcaster proxy" if spec["schema"] != SCHEMA else
              "Audition" if spec["audition"] else "Fresh run")
    fields = ("shared", "four_starts", "uniform", "distinct", "repeats", "both", "one_line", "mild", "strong")
    lines = ["LAB-007 · "+origin, f"{len(rows)} recorded turns · {len(metrics['pools'])*4} assigned takes",
             "Solo → room · compare both editor picks in each pair",
             "Condition | valid | excluded | changed | "+" | ".join(fields)]
    for name, cell in {"all": metrics["all"], **metrics["cells"]}.items():
        counts = [str(cell[k]) for k in ("valid", "excluded", "changed")]
        comparisons = [f"{cell['solo'][k]} → {cell['room'][k]}" for k in fields]
        lines.append(" | ".join([name, *counts, *comparisons]))
    lines += ["", "Shared counts groups where all four candidates have a three-word phrase in common.",
              "Four starts counts groups with four distinct openings. Distinct counts selected lines.",
              "Check convergence across the four independent editors within each complete block."]
    for side in writers.SIDES:
        stats = metrics["all"][side]
        lines.append(f"{side} · {stats['collisions']}/{stats['blocks']} blocks with duplicate picks")
        lines.append(f"{side} · picks by writer · "+encode(stats["writers"]))
        lines.append(f"{side} · phrase counts · "+encode(stats["phrases"]))
    lines.append("Use blind review for human preferences. Pairs from a block share candidates.")
    data = dict(**metrics, id=digest(encode(settings)), prompts=spec["prompts"], systems=systems, origin=origin)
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
    pairs = len(list(variety.order(spec)))*len(spec["models"])*variety.WIDTH
    print(f"Verified {len(rows)} turns, {pairs} paired pools, request hashes and both editor streams.")


def finish(folder, spec, rows):
    settings = study(folder, spec)
    save(folder/"study.json", encode(settings)+"\n")
    for name, content in render(spec, rows, settings).items():
        save(folder/name, content)
    save(folder/"SHA256SUMS", lab006.manifest(folder))
    verify(folder)
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def replay(source, folder, module):
    """Only sealed recordings qualify. Preserve the original plan and answer chain."""
    before = lab003.manifest(source)
    module.verify(source)
    spec = json.loads((source/"plan.json").read_bytes())
    directions(spec)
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
    mode.add_argument("--from-006", type=Path, help="Reanalyse a sealed LAB-006 run offline")
    mode.add_argument("--plan", action="store_true", help="Print generation plan without contacting Ollama")
    args = parser.parse_args()
    archive = args.from_006 or args.from_005
    check(not args.output or not (args.resume or args.verify or args.plan), "Use --output only for new runs")
    if args.verify or archive:
        check(not args.both and not args.audition and args.seeds is None, "Offline mode uses the stored plan")
    if args.verify:
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    prefix = "replay-" if archive else "audition-" if args.audition else "run-"
    folder = (args.resume or args.output or rt.ROOT/"evidence"/"jarvis-lab-007"/(prefix+started)).expanduser().resolve()
    if archive:
        return replay(archive.expanduser().resolve(), folder, lab006 if args.from_006 else lab005)
    if args.resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        old = json.loads((folder/"plan.json").read_bytes())
        check(old["schema"] == SCHEMA, "Expected a fresh LAB-007 run")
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
    print(f'{n} turns · {n//variety.WIDTH} paired pools · {len(spec["models"])} model(s) · 4 writers')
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
        sys.exit(f"LAB-007 stopped. {exc}")

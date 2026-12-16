"""JARVIS-LAB-004 — The Department of Redundancy Department.

uv run --offline --no-project python -m jarvis.lab004 --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab004 --both
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab004 --both --resume RUN
uv run --offline --no-project python -m jarvis.lab004 --verify RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import random
import sys

from . import lab003, redundancy, runtime as rt, sermon
from .lab003 import check, digest, encode, save

PAGE = Path(__file__).with_suffix(".html")
SCHEMA = "JARVIS-LAB-004.1"


def sources():
    files = (Path(__file__), Path(redundancy.__file__), PAGE, Path(lab003.__file__), Path(sermon.__file__))
    return {p.name: rt.digest(p) for p in files}


def design(both=False, seeds=8, audition=False, system="examples"):
    check(system in sermon.ARMS, "Unknown system prompt")
    # Use the original isolated generation settings, never the live dashboard or memory.
    baseline = lab003.design(both, seeds)
    setups = sermon.AUDITION if audition else sermon.CASES
    return dict(schema=SCHEMA, sources=sources(), python=baseline["python"],
                models=baseline["models"], system_name=system, system=baseline["systems"][system],
                options=baseline["options"], audition=audition, think=False, stream=False,
                setups={k: v[0] for k, v in setups.items()}, instructions=redundancy.INSTRUCTIONS,
                anchors=setups, lexicon=sermon.LEXICON, you_words=redundancy.YOU,
                seeds=[42] if audition else baseline["seeds"], order_seed=704,
                temperatures=[0.7] if audition else baseline["temperatures"])


def schedule(spec):
    order = [(p, seed, t, arm) for p in sorted(spec["setups"]) for seed in spec["seeds"]
             for t in spec["temperatures"] for arm in redundancy.INSTRUCTIONS]
    random.Random(spec["order_seed"]).shuffle(order)
    return [(m, *job) for m in sorted(spec["models"]) for job in order]


def turn(spec, job):
    """One-job view for LAB-003's existing request and response adapter."""
    _, case, _, _, arm = job
    return dict(models=spec["models"], options=spec["options"],
                systems={arm: spec["system"]},
                prompts={case: redundancy.prompt(spec["setups"][case], arm)})


def render(spec, rows):
    enriched, metrics = redundancy.analyse(spec, rows)
    data = dict(rows=enriched, metrics=metrics, order=list(redundancy.INSTRUCTIONS),
                id=digest(encode([spec, rows])), system=spec["system"], system_name=spec["system_name"],
                setups=spec["setups"], instructions=spec["instructions"], temps=spec["temperatures"],
                seeds=spec["seeds"], audition=spec["audition"])
    html = PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))
    fields = ("valid", "excluded", "you", "your", "restates", "both", "one_line", "distinct",
              "mild", "strong", "bloody", "sermon", "example_overlap")
    lines = ["LAB-004 · " + ("audition" if spec["audition"] else "experiment") +
             " · fixed system " + spec["system_name"], "Condition | " + " | ".join(fields)]
    total = metrics["all"]
    for name, cell in total["cells"].items():
        lines.append(name+" | "+" | ".join(str(cell[f]) for f in fields))
    lines += ["", "Roast → no instruction · You openings · matched, excluded, lost, gained, change in percentage points"]
    for model in sorted(spec["models"]):
        c = total["contrasts"][f"{model}/roast → {model}/none"]
        x = c["you"]
        change = "n/a" if x["delta_pp"] is None else f'{x["delta_pp"]:+.2f}'
        lines.append(f'{model} | {c["matched"]} | {c["excluded"]} | {x["left_only"]} | {x["right_only"]} | {change}')
    lines += ["", "You includes contractions. Your is separate. Restates means a four-word setup overlap.",
              "Use blind review for joke target, relevance and humour. Export ratings before closing."]
    return {"metrics.json": encode(metrics)+"\n", "report.html": html, "summary.txt": "\n".join(lines)+"\n"}


def read_rows(folder, spec, jobs):
    prev = rt.digest(folder/"plan.json")
    rows = []
    with (folder/"answers.jsonl").open("rb") as stream:
        for i, line in enumerate(stream):
            check(i < len(jobs) and line.endswith(b"\n"), f"Extra or partial record at line {i+1}")
            job = jobs[i]
            row = json.loads(line)
            chain = row.pop("chain")
            request = lab003.request(turn(spec, job), job)
            check(chain == digest(prev+encode(row)) and tuple(row[k] for k in lab003.FIELDS) == job
                  and row["issue"] == lab003.issue(row) and row["request_sha256"] == digest(encode(request)),
                  f"Evidence mismatch on line {i+1}")
            prev = chain
            rows.append(dict(row, chain=chain))
    return rows, prev


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == lab003.manifest(folder).encode(), "SHA256SUMS mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    check(spec["schema"] == SCHEMA and spec["sources"] == sources(), "Use the original LAB-004 revision")
    check(spec["instructions"] == redundancy.INSTRUCTIONS, "Instruction set changed")
    jobs = schedule(spec)
    rows, _ = read_rows(folder, spec, jobs)
    check(len(jobs) == len(rows), "Run incomplete")
    for name, text in render(spec, rows).items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    print(f"Verified {len(rows)} turns, request hashes, checksums and analysis replay.")


def collect(folder, spec, resume=False):
    jobs = schedule(spec)
    if resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        check((folder/"plan.json").read_bytes() == (encode(spec)+"\n").encode(),
              "Run settings, source, system prompt or model identity changed")
    else:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json", encode(spec)+"\n")
        (folder/"answers.jsonl").touch(mode=0o600, exist_ok=False)
    print("Output", folder, flush=True)
    with (folder/"answers.jsonl").open("ab") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Already sealed")
        rows, prev = read_rows(folder, spec, jobs)
        excluded = sum(bool(r["issue"]) for r in rows)
        print(f"Starting at {len(rows)}/{len(jobs)}", flush=True)
        for i in range(len(rows), len(jobs)):
            job = jobs[i]
            if i and jobs[i-1][0] != job[0]:
                check(lab003.identify(spec["models"]) == spec["identity"], "Model identity changed")
            row = lab003.observe(turn(spec, job), job)
            prev = row["chain"] = digest(prev+encode(row))
            stream.write((encode(row)+"\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            excluded += bool(row["issue"])
            if len(rows)%25 == 0 or len(rows) == len(jobs) or jobs[i+1][0] != job[0]:
                print(f'{job[0]} {len(rows)}/{len(jobs)} · excluded {excluded}', flush=True)
        check(lab003.identify(spec["models"]) == spec["identity"], "Model identity changed")
        stored, _ = read_rows(folder, spec, jobs)
        check(stored == rows, "On-disk rows changed")
        for name, content in render(spec, stored).items():
            save(folder/name, content)
        save(folder/"SHA256SUMS", lab003.manifest(folder))
        verify(folder)
    if spec["audition"]:
        for model in sorted(spec["models"]):
            for case, setup in spec["setups"].items():
                print(f"\n{model} · {setup}")
                answers = {r["arm"]: r for r in rows if r["model"] == model and r["case"] == case}
                for arm in redundancy.INSTRUCTIONS:
                    r = answers[arm]
                    print(f'{arm:10}', r["issue"] or json.dumps(r["answer"], ensure_ascii=False))
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--both", action="store_true", help="Include local Trial 14. Requires JARVIS_UNHINGED=1.")
    parser.add_argument("--system", choices=sermon.ARMS, help="Hold one LAB-003 system fixed (default examples)")
    parser.add_argument("--seeds", type=int, help="Consecutive seeds from 42, default 8, range 2 to 32")
    parser.add_argument("--audition", action="store_true", help="Compare all five instructions on three held-out setups")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="New output directory")
    mode.add_argument("--resume", type=Path, help="Continue an unsealed run")
    mode.add_argument("--verify", type=Path, help="Offline checksums and analysis replay")
    mode.add_argument("--plan", action="store_true", help="Print JSON without contacting Ollama")
    args = parser.parse_args()
    if args.verify:
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    if args.resume:
        folder = args.resume.expanduser().resolve()
        old = json.loads((folder/"plan.json").read_bytes())
        check(old["schema"] == SCHEMA, "Expected a LAB-004 run")
        started = old["started"]
        if args.seeds is None and not old["audition"]:
            args.seeds = len(old["seeds"])
        args.system = args.system or old["system_name"]
        check(("trial14" in old["models"]) == args.both and args.audition == old["audition"],
              "Resume with the original --both and --audition settings")
    else:
        prefix = "audition-" if args.audition else "run-"
        folder = (args.output or rt.ROOT/"evidence"/"jarvis-lab-004"/(prefix+started)).expanduser().resolve()
    check(not args.audition or args.seeds is None, "Audition uses a single fixed seed")
    spec = design(args.both, 8 if args.seeds is None else args.seeds, args.audition, args.system or "examples")
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    print(f'{len(schedule(spec))} turns · {len(spec["models"])} model(s) · {spec["system_name"]} fixed · '
          f'5 instructions · {len(spec["setups"])} setups · {len(spec["seeds"])} seeds · {len(spec["temperatures"])} temperatures')
    spec.update(started=started, ollama=rt.api("/api/version")["version"], identity=lab003.identify(spec["models"]))
    for label, info in spec["identity"].items():
        print(label, "reported GGUF", info["gguf"])
    collect(folder, spec, bool(args.resume))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Use --resume RUN with the same model and audition flags.")
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, AttributeError) as exc:
        sys.exit(f"LAB-004 stopped. {exc}")

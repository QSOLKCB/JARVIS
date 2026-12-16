"""JARVIS-LAB-005 — The Ministry of Originality.

uv run --offline --no-project python -m jarvis.lab005 --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab005 --both
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab005 --both --resume RUN
uv run --offline --no-project python -m jarvis.lab005 --verify RUN
uv run --offline --no-project python -m jarvis.lab005 --audit-004 OLD_RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError

from . import lab003, lab004, originality as study, redundancy, runtime as rt, sermon
from .lab003 import check, digest, encode, save, schedule

PAGE = Path(__file__).with_suffix(".html")
SCHEMA = "JARVIS-LAB-005.1"


def sources():
    files = [Path(__file__), PAGE, *(Path(m.__file__) for m in (lab003, sermon, redundancy, study))]
    return {p.name: rt.digest(p) for p in files}


def design(both=False, seeds=8, audition=False):
    spec = lab003.design(both, seeds, audition)
    # Reuse the fixed Ollama request contract. All eight systems receive the bare setup.
    spec.update(schema=SCHEMA, sources=sources(), systems=study.SYSTEMS, order_seed=705,
                prompts={k: v[0] for k, v in spec["anchors"].items()})
    return spec


def audit004(folder):
    """Read a sealed LAB-004 folder without touching its reports or model settings."""
    lab004.verify(folder)
    spec = json.loads((folder/"plan.json").read_bytes())
    rows = [study.enrich(r, spec["setups"][r["case"]])
            for r in map(json.loads, (folder/"answers.jsonl").read_bytes().splitlines())]
    print("LAB-004 reanalysis · valid | any label | leading label | raw You | corrected You | demo start")
    for model in sorted(spec["models"]):
        cells = {}
        for arm in redundancy.INSTRUCTIONS:
            group = cells[arm] = [r for r in rows if r["model"] == model and r["arm"] == arm]
            valid = [r for r in group if not r["issue"]]
            print(model+"/"+arm, len(valid), *(sum(r["flags"][k] for r in valid)
                  for k in ("label", "leading", "raw_you", "you", "demo_start")), sep=" | ")
        for group in cells.values():
            study.mark_reuse(group)
        pair = study.compare(cells["roast"], cells["none"])
        print(model, "roast → none · matched", pair["matched"], "· corrected You", pair["you"])


def render(spec, rows):
    enriched, metrics = study.analyse(spec, rows)
    fields = ("valid", "excluded", "label", "leading", "raw_you", "you", "demo_start", "example_overlap",
              "cross_text", "cross_end", "cross_frame", "both", "one_line", "median_words", "distinct",
              "hd_d", "mild", "strong")
    summary = ["LAB-005 · "+("audition" if spec["audition"] else "experiment"),
               "Condition | "+" | ".join(fields)]
    for name, cell in metrics["all"]["cells"].items():
        summary.append(name+" | "+" | ".join(str(cell[k]) if cell[k] is not None else "—" for k in fields))
    summary += ["", "You counts corrected openings. Cross counts refer to reuse across setups within a condition.",
                "Use blind review for meaning, originality and humour. Export ratings before closing."]
    # Omit internal model timings and duplicate token strings from the embedded browser data.
    keys = ("arm", "case", "model", "seed", "temp", "key", "answer", "clean", "issue", "flags",
            "length", "anchors", "opening", "shape", "ending", "normal", "retries")
    data = dict(rows=[{k: r[k] for k in keys if k in r} for r in enriched], metrics=metrics,
                order=list(study.SYSTEMS), id=digest(encode([spec, rows])), systems=spec["systems"],
                setups=spec["prompts"], temps=spec["temperatures"], seeds=spec["seeds"], audition=spec["audition"])
    html = PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))
    return {"metrics.json": encode(metrics)+"\n", "report.html": html, "summary.txt": "\n".join(summary)+"\n"}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == lab003.manifest(folder).encode(), "SHA256SUMS mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    check(spec["schema"] == SCHEMA and spec["sources"] == sources(), "Use the original LAB-005 revision")
    setups = sermon.AUDITION if spec["audition"] else sermon.CASES
    check(spec["systems"] == study.SYSTEMS and spec["prompts"] == {k: v[0] for k, v in setups.items()},
          "Unexpected writing directions or setups")
    jobs = schedule(spec)
    rows, _ = lab003.read_rows(folder, spec, jobs)
    check(len(rows) == len(jobs), "Run incomplete")
    for name, content in render(spec, rows).items():
        check((folder/name).read_bytes() == content.encode(), "Replay mismatch in "+name)
    print(f"Verified {len(rows)} turns, request hashes, checksums and analysis replay.")


def check_models(spec):
    check(lab003.identify(spec["models"]) == spec["identity"], "Model identity changed")


def observe(spec, job):
    retries = []
    while True:
        try:
            return dict(lab003.observe(spec, job), retries=retries)
        except HTTPError as exc:
            if exc.code not in (500, 502, 503, 504) or len(retries) >= 2:
                raise
            exc.close()
            retries.append(exc.code)
            delay = 2 ** len(retries)
            print(f"HTTP {exc.code} · retry {len(retries)}/2 in {delay}s on the same turn", flush=True)
            time.sleep(delay)
            check_models(spec)


def collect(folder, spec, resume=False):
    jobs = schedule(spec)
    if resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        check((folder/"plan.json").read_bytes() == (encode(spec)+"\n").encode(),
              "Settings, source or model identity changed")
        check((folder/"answers.jsonl").is_file(), "Missing answer log")
    else:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json", encode(spec)+"\n")
        (folder/"answers.jsonl").touch(mode=0o600, exist_ok=False)
    print("Output", folder, flush=True)
    with (folder/"answers.jsonl").open("ab") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Already sealed")
        rows, prev = lab003.read_rows(folder, spec, jobs)
        excluded = sum(bool(study.issue(r)) for r in rows)
        print(f"Starting at {len(rows)}/{len(jobs)}", flush=True)
        for i in range(len(rows), len(jobs)):
            job = jobs[i]
            if i and jobs[i-1][0] != job[0]:
                check_models(spec)
            row = observe(spec, job)
            prev = row["chain"] = digest(prev+encode(row))
            stream.write((encode(row)+"\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            excluded += bool(study.issue(row))
            if len(rows)%25 == 0 or len(rows) == len(jobs) or jobs[i+1][0] != job[0]:
                print(f'{job[0]} {len(rows)}/{len(jobs)} · excluded {excluded}', flush=True)
        check_models(spec)
        stored, _ = lab003.read_rows(folder, spec, jobs)
        check(stored == rows, "On-disk rows changed")
        for name, content in render(spec, stored).items():
            save(folder/name, content)
        save(folder/"SHA256SUMS", lab003.manifest(folder))
        verify(folder)
    if spec["audition"]:
        answers = {(r["model"], r["case"], r["arm"]): r for r in rows}
        for model in sorted(spec["models"]):
            for case, setup in spec["prompts"].items():
                print(f"\n{model} · {setup}")
                for arm in study.SYSTEMS:
                    r = answers[model, case, arm]
                    print(f'{arm:12}', study.issue(r) or json.dumps(r["answer"], ensure_ascii=False))
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--both", action="store_true", help="Include local Trial 14. Requires JARVIS_UNHINGED=1.")
    parser.add_argument("--seeds", type=int, help="Consecutive seeds from 42, default 8, range 2 to 32")
    parser.add_argument("--audition", action="store_true", help="Preview all eight systems on three held-out setups")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="New output directory")
    mode.add_argument("--resume", type=Path, help="Continue an unsealed run")
    mode.add_argument("--verify", type=Path, help="Offline checksums and analysis replay")
    mode.add_argument("--audit-004", type=Path, help="Verify and recount an existing LAB-004 run offline")
    mode.add_argument("--plan", action="store_true", help="Print JSON without contacting Ollama")
    args = parser.parse_args()
    if args.audit_004:
        return audit004(args.audit_004.expanduser().resolve())
    if args.verify:
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    if args.resume:
        folder = args.resume.expanduser().resolve()
        old = json.loads((folder/"plan.json").read_bytes())
        check(old["schema"] == SCHEMA, "Expected a LAB-005 run")
        started = old["started"]
        if args.seeds is None and not old["audition"]:
            args.seeds = len(old["seeds"])
        check(("trial14" in old["models"]) == args.both and args.audition == old["audition"],
              "Resume with the original --both and --audition settings")
    else:
        prefix = "audition-" if args.audition else "run-"
        folder = (args.output or rt.ROOT/"evidence"/"jarvis-lab-005"/(prefix+started)).expanduser().resolve()
    check(not args.audition or args.seeds is None, "Audition uses a single fixed seed")
    spec = design(args.both, 8 if args.seeds is None else args.seeds, args.audition)
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    print(f'{len(schedule(spec))} turns · {len(spec["models"])} model(s) · 8 systems · '
          f'{len(spec["prompts"])} setups · {len(spec["seeds"])} seeds · {len(spec["temperatures"])} temperatures')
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
        sys.exit(f"LAB-005 stopped. {exc}")

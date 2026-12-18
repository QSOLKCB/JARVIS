"""JARVIS-LAB-013 — The Department of Actually Getting the Fucking Joke."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gc
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from . import charm, charm_train as trainer, joke, lab009 as old, lab010, lab011, lab012, naturalisation as au
from . import runtime as rt
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-013"
ARMS = ("stock", "fresh", "continued", "sft", "dpo")
PARENT = {"sft": ("continued", "lessons"), "dpo": ("sft", "pairs")}
FILES = {"prepare": ("lessons.jsonl", "pairs.jsonl"),
         "exam": ("records.jsonl", "metrics.json", "report.html"),
         **{name: (*old.ADAPTER, "training.json") for name in PARENT}}


def sources():
    files = [Path(__file__), Path(joke.__file__), Path(lab012.__file__), joke.PAGE, joke.BOOK, joke.SUPPORT, joke.TEST]
    return {**lab012.sources(), **{str(f.relative_to(rt.ROOT)): rt.digest(f) for f in files}}


def adapter(root, name):
    check(name in ARMS, "Unknown model")
    if name in PARENT:
        return root/name, verify(root, name)
    return lab012.adapter(lab012.ROOT, name)


def plan_for(root, stage, options):
    plan = dict(schema="LAB-013.1", stage=stage, sources=sources(), system=charm.SYSTEM,
                stock=old.load_json(trainer.PIN)["revision"])
    if stage == "prepare":
        return plan
    if stage == "exam":
        arms, seeds = options["arms"], options["seeds"]
        check(arms and arms == [a for a in ARMS if a in arms] and type(seeds) is int
              and 1 <= seeds <= 5, "Invalid evaluation")
        return dict(plan, arms=arms, seeds=seeds, sampling=trainer.SAMPLING,
                    parents={a: adapter(root, a)[1] for a in arms})
    parent, dataset = PARENT[stage]
    return dict(plan, parent=parent, parent_hash=adapter(root, parent)[1], settings=trainer.SETTINGS,
                dataset=dataset, materials=verify(root, "prepare"))


def materials():
    return {name+".jsonl": old.lines(rows) for name, rows in joke.curriculum().items()}


def results(plan, rows):
    data = joke.analyse(plan, rows)
    return {"records.jsonl": old.lines(rows), "metrics.json": encode(data)+"\n",
            "report.html": au.render(joke.PAGE, data)}


def manifest(folder, stage):
    names = ("plan.json", *FILES[stage])
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in names), "Missing or linked evidence")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in names)


def verify(root, stage, folder=None):
    check(stage in FILES, "Unknown stage")
    folder = folder or root/stage
    sums = manifest(folder, stage)
    check((folder/"SHA256SUMS").read_bytes() == sums.encode(), "Checksum mismatch in "+stage)
    plan = old.load_json(folder/"plan.json")
    expected = plan_for(root, stage, plan)
    if stage != "prepare":
        expected.update(started=plan["started"], environment=plan["environment"])
    check(encode(expected) == encode(plan), "Source, settings or parent changed for "+stage)
    if stage == "prepare":
        files = materials()
    elif stage == "exam":
        files = results(plan, lab010.read_rows(folder/"records.jsonl"))
    else:
        log = old.load_json(folder/"training.json")
        n = len(lab012.training_rows(root, plan))
        check(len(log["losses"]) == math.ceil(n/trainer.SETTINGS["accumulation"])
              and len(log["reference_margins"]) == (n if stage == "dpo" else 0)
              and all(map(math.isfinite, log["losses"]+log["reference_margins"]))
              and log["parameters"] > 0 and 0 < log["max_update"] < math.inf, "Invalid training log")
        files = {}
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    return digest(sums)


def train(root, plan, folder, path):
    parent, identity = adapter(root, plan["parent"])
    check(identity == plan["parent_hash"], "Parent changed")
    tok, base = trainer.load(path)
    dpo = plan["stage"] == "dpo"
    examples = []
    for row in lab012.training_rows(root, plan):
        messages = charm.messages(row["turns"])
        if dpo:
            good, bad = (trainer.example(tok, messages, row[k]) for k in ("chosen", "rejected"))
            check(good != bad, "Identical tokenised completions")
            examples.append((good, bad))
        else:
            examples.append(trainer.example(tok, messages, row["answer"]))
    model = trainer.attach(base, parent)
    log = trainer.fit(model, examples, dpo, 1, folder)
    (folder/"README.md").unlink(missing_ok=True)
    return {"training.json": encode(log)+"\n"}


def probe(tok, model, scene):
    import torch
    with torch.inference_mode():
        return [float(trainer.logp(model, trainer.example(tok, charm.messages(turns), line)))
                for turns in scene["contexts"] for line in scene["lines"]]


def evaluate(root, plan, path, resume):
    pending = root/"exam.partial.json"
    jobs, rows = list(joke.jobs(plan)), []
    if resume:
        partial = old.load_json(pending)
        plan["started"] = partial["plan"]["started"]
        check(encode(plan) == encode(partial["plan"]), "Resume requires the same settings and parents")
        rows = partial["rows"]
        check(partial["checksum"] == digest(encode([plan, rows])) and len(rows) <= len(jobs), "Bad partial run")
        for job, row in zip(jobs, rows):
            joke.valid(job, row)
    else:
        check(not pending.exists(), "Partial run exists. Repeat with --resume or change --root.")
    print(f"Starting at {len(rows)}/{len(jobs)} including probes", flush=True)
    remaining = jobs[len(rows):]
    if not remaining:
        return results(plan, rows)
    scenes = {g["id"]: g for g in joke.scenes(joke.TEST, False)}
    tok, model = trainer.load(path)
    model.eval()
    attached = False
    for arm in plan["arms"]:
        batch = [job for job in remaining if job["arm"] == arm]
        if not batch:
            continue
        folder, identity = adapter(root, arm)
        check(identity == plan["parents"][arm], "Model changed")
        if folder is not None:
            if attached:
                model.load_adapter(str(folder), adapter_name=arm, is_trainable=False, local_files_only=True)
                model.set_adapter(arm)
                model.eval()
            else:
                model = trainer.attach(model, folder, train=False)
                attached = True
        for job in batch:
            if "probe" in job:
                reply = dict(logp=probe(tok, model, scenes[job["probe"]]))
            else:
                reply = trainer.generate(tok, model, charm.messages(job["turns"]), job["seed"], job["limit"])
            row = dict(job=job, **reply)
            joke.valid(job, row)
            rows.append(row)
            if len(rows) % 10 == 0 or len(rows) == len(jobs):
                save(pending, encode(dict(plan=plan, rows=rows, checksum=digest(encode([plan, rows])))))
                print(arm, len(rows), "/", len(jobs), flush=True)
    return results(plan, rows)


def build(root, stage, args):
    out = root/stage
    check(not out.exists(), f"Already exists. Use verify {stage} or a different --root.")
    plan = plan_for(root, stage, vars(args))
    print("Building", out, flush=True)
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        if stage == "prepare":
            files = materials()
        else:
            gc.collect()
            plan.update(environment=trainer.environment(), started=datetime.now(timezone.utc).isoformat())
            path = trainer.checkpoint(args.base)
            if stage == "exam":
                files = evaluate(root, plan, path, args.resume)
            else:
                files = train(root, plan, folder, path)
        for name, text in files.items():
            save(folder/name, text)
        save(folder/"plan.json", encode(plan)+"\n")
        save(folder/"SHA256SUMS", manifest(folder, stage))
        receipt = verify(root, stage, folder)
        folder.rename(out)
    print("Verified", out, receipt)
    if stage == "exam":
        (root/"exam.partial.json").unlink(missing_ok=True)
        print("Blind review", (out/"report.html").as_uri())


def pack(root):
    receipt = verify(root, "exam")
    name = root/("JARVIS-LAB-013-"+receipt[:12]+".zip")
    files = ("plan.json", *FILES["exam"], "SHA256SUMS")
    with TemporaryDirectory(dir=root) as tmp:
        archive = Path(tmp)/name.name
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
            for f in files:
                z.write(root/"exam"/f, f)
        with ZipFile(archive) as z:
            check(all(z.read(f) == (root/"exam"/f).read_bytes() for f in files), "Bad export")
        if name.exists():
            check(rt.digest(name) == rt.digest(archive), "Different export exists")
        else:
            archive.rename(name)
    print(name, rt.digest(name))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    for cmd in ("prepare", "train", "sft", "dpo", "ask", "exam", "verify", "pack"):
        p = sub.add_parser(cmd)
        p.add_argument("--root", type=Path, default=ROOT)
        if cmd in ("train", "sft", "dpo", "ask", "exam"):
            p.add_argument("--base", type=Path)
        if cmd == "exam":
            p.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS[1:]))
            p.add_argument("--resume", action="store_true")
            p.add_argument("--seeds", type=int, choices=range(1, 6), default=1)
        elif cmd == "verify":
            p.add_argument("stage", choices=FILES)
            p.add_argument("--ratings", type=Path)
        elif cmd == "ask":
            p.add_argument("--arm", choices=ARMS, default="dpo")
            p.add_argument("prompt")
    args = parser.parse_args(argv)
    cmd = args.command
    if cmd == "plan":
        for name, rows in joke.curriculum().items():
            print(name, len(rows), dict(Counter(r["kind"] for r in rows)))
        print(len(joke.cases()), "generations per arm per seed + 25 probes per arm")
        print("Lessons SHA256", rt.digest(joke.BOOK))
        return
    root = args.root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    if cmd == "verify":
        print("Verified", args.stage, verify(root, args.stage))
        if args.ratings:
            check(args.stage == "exam", "Ratings require an exam")
            data = old.load_json(root/"exam/metrics.json")
            print(json.dumps(joke.ratings(data, lab011.read(args.ratings)), indent=2, sort_keys=True))
    elif cmd == "pack":
        pack(root)
    elif cmd == "ask":
        check(au.plain(args.prompt), "Enter a plain prompt up to 700 characters")
        folder, _ = adapter(root, args.arm)
        trainer.environment()
        tok, model = trainer.load(trainer.checkpoint(args.base))
        model = trainer.attach(model, folder, train=False) if folder else model.eval()
        reply = trainer.generate(tok, model, charm.messages([args.prompt]), 42, 256)
        check(reply["reason"] == "stop" and charm.valid_text(reply["answer"]), "Incomplete answer")
        print(reply["answer"])
    elif cmd in ("train", "sft", "dpo"):
        for stage in (PARENT if cmd == "train" else [cmd]):
            if (root/stage).exists():
                print("Reusing", stage, verify(root, stage))
            else:
                build(root, stage, args)
    else:
        if cmd == "exam":
            args.arms.sort(key=ARMS.index)
        build(root, cmd, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"LAB-013 stopped. {e}")

"""JARVIS-LAB-012 — The Department of Comedic Timing. See docs/LAB-012.md."""
import argparse
import gc
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import charm, charm_train as trainer, lab009 as old, lab010, lab011, naturalisation as au
from . import runtime as rt, timing
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-012"
BASES = ("stock", "epoch1", "epoch2")
SFT = ("fresh", "continued", "fresh-q", "continued-q")
DPO = ("fresh-dpo", "continued-dpo")
ARMS = BASES+SFT+DPO
STAGES = ("prepare", *SFT, *DPO, "exam")
DATASETS = ("direct", "control", "pairs")


def sources():
    files = (Path(__file__), Path(lab011.__file__), Path(timing.__file__), timing.PAGE,
             timing.BOOK, timing.TEST, timing.SUPPORT)
    return {**lab011.sources(), **{str(f.relative_to(rt.ROOT)): rt.digest(f) for f in files}}


def adapter(root, arm):
    check(arm in ARMS, "Unknown model")
    if arm in BASES:
        return lab011.adapter(lab011.ROOT, arm)
    return root/arm, verify(root, arm)


def plan_for(root, stage, options):
    check(stage in STAGES, "Unknown stage")
    plan = dict(schema="LAB-012.1", sources=sources(), system=charm.SYSTEM, stage=stage,
                stock=old.load_json(trainer.PIN)["revision"])
    if stage == "prepare":
        return plan
    if stage == "exam":
        arms, suites, seeds = (options[k] for k in ("arms", "suites", "seeds"))
        check(arms and arms == [a for a in ARMS if a in arms] and suites
              and suites == [s for s in timing.SUITES if s in suites] and type(seeds) is int
              and 1 <= seeds <= 5, "Invalid evaluation")
        return dict(plan, arms=arms, suites=suites, seeds=seeds, sampling=trainer.SAMPLING,
                    parents={a: adapter(root, a)[1] for a in arms})
    if stage in DPO:
        parent, dataset = stage.removesuffix("-dpo"), "pairs"
    else:
        parent = "epoch1" if stage.startswith("continued") else "stock"
        dataset = "control" if stage.endswith("-q") else "direct"
    return dict(plan, dataset=dataset, materials=verify(root, "prepare"), settings=trainer.SETTINGS,
                parent=parent, parent_hash=adapter(root, parent)[1])


def materials():
    return {name+".jsonl": old.lines(rows) for name, rows in timing.curriculum().items()}


def results(plan, rows):
    data = timing.analyse(plan, rows)
    return {"records.jsonl": old.lines(rows), "metrics.json": encode(data)+"\n",
            "report.html": au.render(timing.PAGE, data)}


def training_rows(root, plan):
    return lab010.read_rows(root/"prepare"/(plan["dataset"]+".jsonl"))


def manifest(folder, stage):
    names = ["plan.json"]
    if stage == "exam":
        names.extend(("records.jsonl", "metrics.json", "report.html"))
    elif stage == "prepare":
        names.extend(k+".jsonl" for k in DATASETS)
    else:
        names.extend((*old.ADAPTER, "training.json"))
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in names), "Missing or linked file")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in names)


def verify(root, stage, folder=None):
    check(stage in STAGES, "Unknown stage")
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
        n = len(training_rows(root, plan))
        check(len(log["losses"]) == math.ceil(n/trainer.SETTINGS["accumulation"])
              and len(log["reference_margins"]) == (n if stage in DPO else 0)
              and all(map(math.isfinite, log["losses"]+log["reference_margins"]))
              and log["parameters"] > 0 and 0 < log["max_update"] < math.inf, "Invalid training log")
        files = {}
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    return digest(sums)


def train(root, plan, folder, path):
    stage = plan["stage"]
    rows = training_rows(root, plan)
    tok, base = trainer.load(path)
    examples = []
    for row in rows:
        messages = charm.messages(row["turns"])
        if stage in DPO:
            good, bad = (trainer.example(tok, messages, row[k]) for k in ("chosen", "rejected"))
            check(good != bad, "Identical tokenised completions")
            examples.append((good, bad))
        else:
            examples.append(trainer.example(tok, messages, row["answer"]))
    parent, identity = adapter(root, plan["parent"])
    check(identity == plan["parent_hash"], "Parent changed")
    model = trainer.attach(base, parent)
    log = trainer.fit(model, examples, stage in DPO, 1, folder)
    (folder/"README.md").unlink(missing_ok=True)
    return {"training.json": encode(log)+"\n"}


def evaluate(root, plan, path, resume=False):
    pending = root/(plan["stage"]+".partial.json")
    rows = []
    jobs = list(timing.jobs(plan))
    if resume:
        partial = old.load_json(pending)
        plan["started"] = partial["plan"]["started"]
        check(encode(plan) == encode(partial["plan"]), "Resume requires the same settings and parents")
        rows = partial["rows"]
        check(partial["checksum"] == digest(encode([plan, rows])) and len(rows) <= len(jobs), "Invalid partial evaluation")
        for job, row in zip(jobs, rows):
            timing.valid(job, row)
    else:
        check(not pending.exists(), "Partial run exists. Repeat with --resume or change --root.")
    print(f"Starting at {len(rows)}/{len(jobs)}", flush=True)
    remaining = jobs[len(rows):]
    if not remaining:
        return results(plan, rows)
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
            reply = trainer.generate(tok, model, charm.messages(job["turns"]), job["seed"], job["limit"])
            rows.append(dict(job=job, **reply))
            if len(rows) % 10 == 0 or len(rows) == len(jobs):
                save(pending, encode(dict(plan=plan, rows=rows, checksum=digest(encode([plan, rows])))))
                print(arm, len(rows), "completed so far", flush=True)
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
            for name, text in files.items():
                print(name, len(text.splitlines()))
        else:
            gc.collect()  # Release cyclic model references between consecutive training arms.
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
        (root/(stage+".partial.json")).unlink(missing_ok=True)
        print("Blind review", (out/"report.html").as_uri())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    for cmd in ("prepare", "train", "dpo", "ask", "exam", "verify"):
        p = sub.add_parser(cmd)
        p.add_argument("--root", type=Path, default=ROOT)
        if cmd in ("train", "dpo", "ask", "exam"):
            p.add_argument("--base", type=Path)
        if cmd in ("train", "dpo", "exam"):
            choices = {"train": SFT, "dpo": DPO, "exam": ARMS}[cmd]
            p.add_argument("--arms", nargs="+", choices=choices, default=list(
                BASES+SFT if cmd == "exam" else choices))
        if cmd == "exam":
            p.add_argument("--resume", action="store_true")
            p.add_argument("--seeds", type=int, choices=range(1, 6), default=1)
            p.add_argument("--suites", nargs="+", choices=timing.SUITES, default=list(timing.SUITES[:-1]))
        elif cmd == "verify":
            p.add_argument("stage", choices=STAGES)
            p.add_argument("--ratings", type=Path)
        elif cmd == "ask":
            p.add_argument("--arm", choices=ARMS, default="continued")
            p.add_argument("prompt")
    args = parser.parse_args(argv)
    cmd = args.command
    if cmd == "plan":
        for name, rows in timing.curriculum().items():
            comedy = [r for r in rows if r.get("kind") in timing.COMEDY]
            print(name, len(rows), "examples", end="")
            if comedy:
                n = sum(bool(timing.QUESTION.search(r["answer"])) for r in comedy)
                print(f" · {n}/{len(comedy)} comedy replies end in a question", end="")
            print()
        print("Exam", {s: sum(c["suite"] == s for c in timing.cases()) for s in timing.SUITES})
        print("Scenes SHA256", rt.digest(timing.BOOK))
        return
    root = args.root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    if cmd == "verify":
        print("Verified", args.stage, verify(root, args.stage))
        if args.ratings:
            check(args.stage == "exam", "Ratings require an exam")
            data = old.load_json(root/"exam/metrics.json")
            print(json.dumps(timing.ratings(data, lab011.read(args.ratings)), indent=2, sort_keys=True))
    elif cmd == "ask":
        check(au.plain(args.prompt), "Enter a plain prompt up to 700 characters")
        folder, _ = adapter(root, args.arm)
        trainer.environment()
        tok, model = trainer.load(trainer.checkpoint(args.base))
        model = trainer.attach(model, folder, train=False) if folder else model.eval()
        reply = trainer.generate(tok, model, charm.messages([args.prompt]), 42, 256)
        check(reply["reason"] == "stop" and charm.valid_text(reply["answer"]), "Incomplete answer")
        print(reply["answer"])
    elif cmd == "prepare":
        build(root, cmd, args)
    else:
        check(len(set(args.arms)) == len(args.arms), "Repeated arm")
        if cmd == "exam":
            check(len(set(args.suites)) == len(args.suites), "Repeated suite")
            args.arms.sort(key=ARMS.index)
            args.suites.sort(key=timing.SUITES.index)
            build(root, cmd, args)
        else:
            for stage in args.arms:
                if (root/stage).exists():
                    print("Reusing", stage, verify(root, stage))
                else:
                    build(root, stage, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"LAB-012 stopped. {e}")

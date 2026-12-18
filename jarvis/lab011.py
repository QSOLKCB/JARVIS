"""JARVIS-LAB-011 — The Naturalisation Ceremony. Local only. See docs/LAB-011.md."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

from . import charm, charm_train as trainer, lab009 as old, lab010, naturalisation as au, runtime as rt
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-011"
EPOCHS = ("epoch1", "epoch2", "epoch3")
ARMS = ("stock", "sft", "rewrite", "dpo10", *EPOCHS, "dpo")
EXAMS = ("citizenship", "exam")
STAGES = ("prepare", *EPOCHS, "dpo", *EXAMS)


def read(path):
    check(path.stat().st_size <= 2_000_000, "Export too large")
    return old.load_json(path)


def sources():
    rewrite = lab010.rewrite
    files = (Path(__file__), Path(au.__file__), au.PAGE, au.EDITOR, au.BOOK, au.PILOT, au.TEST,
             Path(lab010.__file__), Path(rewrite.__file__), rewrite.PAGE)
    return {**old.sources(), **{f.name: rt.digest(f) for f in files}}


def adapter(root, arm):
    check(arm in ARMS, "Unknown model")
    if arm == "stock":
        return None, rt.digest(trainer.PIN)
    if arm == "sft":
        path = old.ROOT/"sft"
        return path, old.adapter_id(path, "sft")
    if arm in ("rewrite", "dpo10"):
        name = "sft" if arm == "rewrite" else "dpo"
        return lab010.ROOT/name, lab010.verify(old.ROOT, lab010.ROOT, name)
    return root/arm, verify(root, arm)


def plan_for(root, stage, options):
    check(stage in STAGES, "Unknown stage")
    plan = dict(schema="LAB-011.1", sources=sources(), pilot=au.UPSTREAM, system=charm.SYSTEM,
                stock=old.load_json(trainer.PIN)["revision"], stage=stage)
    if stage == "prepare":
        check(options["corpus"] in au.CORPORA, "Unknown lesson selection")
        return dict(plan, corpus=options["corpus"])
    if stage in EXAMS:
        arms, suites, seeds = (options[k] for k in ("arms", "suites", "seeds"))
        check(arms and arms == [a for a in ARMS if a in arms] and suites
              and suites == [s for s in au.SUITES if s in suites] and type(seeds) is int
              and 1 <= seeds <= 5 and (stage == "exam" or suites == ["pilot"]), "Invalid evaluation")
        return dict(plan, arms=arms, suites=suites, seeds=seeds, sampling=trainer.SAMPLING,
                    parents={a: adapter(root, a)[1] for a in arms})
    parent = options["parent"] if stage == "dpo" else ("stock", *EPOCHS)[EPOCHS.index(stage)]
    check(stage != "dpo" or parent in EPOCHS, "Expected LAB-011 checkpoint")
    return dict(plan, dataset=verify(root, "prepare"), settings=trainer.SETTINGS,
                parent=parent, parent_hash=adapter(root, parent)[1])


def materials(corpus, custom):
    lessons, pairs = au.curriculum(custom, corpus)
    return {"custom.json": encode(custom)+"\n", "lessons.jsonl": old.lines(lessons),
            "pairs.jsonl": old.lines(pairs)}


def results(plan, rows):
    data = au.analyse(plan, rows)
    return {"records.jsonl": old.lines(rows), "metrics.json": encode(data)+"\n",
            "report.html": au.render(au.PAGE, data)}


def training_rows(root, stage):
    rows = lab010.read_rows(root/"prepare"/("pairs.jsonl" if stage == "dpo" else "lessons.jsonl"))
    check(rows, "DPO needs custom rejected replies. You can run exam without DPO.")
    return rows


def manifest(folder, stage):
    names = ["plan.json"]
    if stage in EXAMS:
        names.extend(("records.jsonl", "metrics.json", "report.html"))
    elif stage == "prepare":
        names.extend(("custom.json", "lessons.jsonl", "pairs.jsonl"))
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
        files = materials(plan["corpus"], read(folder/"custom.json"))
    elif stage in EXAMS:
        files = results(plan, lab010.read_rows(folder/"records.jsonl"))
    else:
        log = old.load_json(folder/"training.json")
        n = len(training_rows(root, stage))
        check(len(log["losses"]) == math.ceil(n/trainer.SETTINGS["accumulation"])
              and len(log["reference_margins"]) == (n if stage == "dpo" else 0)
              and all(map(math.isfinite, log["losses"]+log["reference_margins"]))
              and log["parameters"] > 0 and 0 < log["max_update"] < math.inf, "Invalid training log")
        files = {}
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    return digest(sums)


def train(root, plan, folder, path):
    stage = plan["stage"]
    rows = training_rows(root, stage)
    tok, base = trainer.load(path)
    examples = []
    for row in rows:
        messages = charm.messages(row["turns"])
        if stage == "dpo":
            good, bad = (trainer.example(tok, messages, row[k]) for k in ("chosen", "rejected"))
            check(good != bad, "Identical tokenised completions")
            examples.append((good, bad))
        else:
            examples.append(trainer.example(tok, messages, row["answer"]))
    if stage in EPOCHS:
        random.Random(EPOCHS.index(stage)).shuffle(examples)
    model = trainer.attach(base, adapter(root, plan["parent"])[0])
    log = trainer.fit(model, examples, stage == "dpo", 1, folder)
    (folder/"README.md").unlink(missing_ok=True)
    return {"training.json": encode(log)+"\n"}


def evaluate(root, plan, path, resume=False):
    pending = root/(plan["stage"]+".partial.json")
    rows = []
    jobs = list(au.jobs(plan["arms"], plan["suites"], plan["seeds"]))
    if resume:
        partial = old.load_json(pending)
        plan["started"] = partial["plan"]["started"]
        check(encode(plan) == encode(partial["plan"]), "Resume requires the same settings and parents")
        rows = partial["rows"]
        check(partial["checksum"] == digest(encode([plan, rows])) and len(rows) <= len(jobs)
              and all(j == r["job"] for j, r in zip(jobs, rows)), "Invalid partial evaluation")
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
            custom = read(args.lessons) if args.lessons else None
            check(not args.lessons or custom is not None, "Empty export")
            files = materials(plan["corpus"], custom)
            print(len(files["lessons.jsonl"].splitlines()), "lessons ·",
                  len(files["pairs.jsonl"].splitlines()), "preference pairs")
        else:
            plan.update(environment=trainer.environment(), started=datetime.now(timezone.utc).isoformat())
            path = trainer.checkpoint(args.base)
            if stage in EXAMS:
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
    if stage in EXAMS:
        (root/(stage+".partial.json")).unlink(missing_ok=True)
        print("Blind review", (out/"report.html").as_uri())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    for cmd in ("editor", "prepare", "train", "dpo", "ask", *EXAMS, "verify"):
        p = sub.add_parser(cmd)
        p.add_argument("--root", type=Path, default=ROOT)
        if cmd in ("train", "dpo", "ask", *EXAMS):
            p.add_argument("--base", type=Path)
        if cmd == "prepare":
            p.add_argument("--lessons", type=Path)
            p.add_argument("--corpus", choices=au.CORPORA, default="balanced")
        elif cmd == "train":
            p.add_argument("--epochs", type=int, choices=(1, 2, 3), default=2)
        elif cmd == "dpo":
            p.add_argument("--parent", choices=EPOCHS, default="epoch2")
        elif cmd in EXAMS:
            p.add_argument("--resume", action="store_true")
            p.add_argument("--arms", nargs="+", choices=ARMS,
                           default=["stock"] if cmd == "citizenship" else ["stock", "epoch1", "epoch2"])
            p.add_argument("--seeds", type=int, choices=range(1, 6), default=1)
            if cmd == "exam":
                p.add_argument("--suites", nargs="+", choices=au.SUITES, default=list(au.SUITES))
        elif cmd == "verify":
            p.add_argument("stage", choices=STAGES)
            p.add_argument("--ratings", type=Path)
        elif cmd == "ask":
            p.add_argument("--arm", choices=ARMS, default="epoch2")
            p.add_argument("prompt")
    args = parser.parse_args(argv)
    cmd = args.command
    if cmd == "plan":
        for name in au.CORPORA:
            rows, _ = au.curriculum(corpus=name)
            print(name, len(rows), dict(Counter(r["kind"] for r in rows)))
        print("Evaluation", dict(Counter(c["suite"] for c in au.cases())))
        print("Corpus SHA256", rt.digest(au.BOOK), "\nPilot SHA256", au.PIN)
        return
    root = args.root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    if cmd == "editor":
        target = root/"lessons.html"
        au.curriculum()
        save(target, au.render(au.EDITOR, dict(kinds=list(au.KINDS)[:-1], book=lab010.read_rows(au.BOOK))))
        print(target.as_uri())
    elif cmd == "verify":
        print("Verified", args.stage, verify(root, args.stage))
        if args.ratings:
            check(args.stage in EXAMS, "Ratings require an evaluation")
            data = old.load_json(root/args.stage/"metrics.json")
            print(json.dumps(au.ratings(data, read(args.ratings)), indent=2, sort_keys=True))
    elif cmd == "ask":
        check(au.plain(args.prompt), "Enter a plain prompt up to 700 characters")
        folder, _ = adapter(root, args.arm)
        trainer.environment()
        tok, model = trainer.load(trainer.checkpoint(args.base))
        model = trainer.attach(model, folder, train=False) if folder else model.eval()
        reply = trainer.generate(tok, model, charm.messages([args.prompt]), 42, 256)
        check(reply["reason"] == "stop" and charm.valid_text(reply["answer"]), "Incomplete answer")
        print(reply["answer"])
    elif cmd == "train":
        for stage in EPOCHS[:args.epochs]:
            if (root/stage).exists():
                print("Reusing", stage, verify(root, stage))
            else:
                build(root, stage, args)
    else:
        if cmd in EXAMS:
            args.suites = getattr(args, "suites", ["pilot"])
            check(len(set(args.arms)) == len(args.arms) and len(set(args.suites)) == len(args.suites),
                  "Repeated arm or suite")
            args.arms.sort(key=ARMS.index)
            args.suites.sort(key=au.SUITES.index)
        build(root, cmd, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"LAB-011 stopped. {e}")

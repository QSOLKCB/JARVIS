"""JARVIS-LAB-015 — The Department of Questionable Taste."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from . import charm, charm_train as trainer, encore, lab009 as old, lab010, lab013, lab014
from . import naturalisation as au, runtime as rt, taste
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-015"
FILES = {"train": ("votes.json", "training.json", *old.ADAPTER),
         "pools": ("pools.jsonl",),
         "exam": ("pools.jsonl", "scores.jsonl", "metrics.json", "report.html")}


def sources():
    files = [Path(__file__), Path(taste.__file__), taste.PAGE, taste.TEST]
    return {**lab014.sources(), **{str(f.relative_to(rt.ROOT)): rt.digest(f) for f in files}}


def training_ballot(writer=None):
    # Replay the portable exam without loading any LAB-014 model or ratings file.
    folder = lab014.ROOT/"exam"
    sums = lab014.manifest(folder, "exam")
    check((folder/"SHA256SUMS").read_bytes() == sums.encode(), "Bad LAB-014 checksums")
    plan = old.load_json(folder/"plan.json")
    check(plan["stage"] == "exam" and plan["schema"] == "LAB-014.1" and plan["sources"] == lab014.sources()
          and plan["sampling"] == trainer.SAMPLING and plan["system"] == charm.SYSTEM
          and plan["stock"] == old.load_json(trainer.PIN)["revision"]
          and type(plan["seeds"]) is int and 1 <= plan["seeds"] <= 5, "Wrong LAB-014 source")
    if writer is not None:
        check(plan["parents"]["control"] == writer, "Different LAB-013 writer")
    files = lab014.results(plan, lab010.read_rows(folder/"records.jsonl"))
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "LAB-014 replay mismatch in "+name)
    return taste.ballot(json.loads(files["metrics.json"]))


def read_votes(path):
    def unique(pairs):
        check(len(dict(pairs)) == len(pairs), "Duplicate vote key")
        return dict(pairs)
    check(path.stat().st_size <= 2_000_000, "Export too large")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def manifest(folder, stage):
    names = ("plan.json", *FILES[stage])
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in names), "Missing or linked evidence")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in names)


def prepare(root, stage, votes=None):
    writer, identity = lab013.adapter(lab013.ROOT, "sft")
    plan = dict(schema="LAB-015.1", stage=stage, sources=sources(), writer=identity,
                stock=old.load_json(trainer.PIN)["revision"], system=charm.SYSTEM,
                judge=encore.JUDGE, sampling=trainer.SAMPLING)
    if stage == "train":
        examples = taste.lessons(training_ballot(identity), votes)
        plan.update(settings=trainer.SETTINGS, epochs=1, ballot=votes["run"], votes=digest(encode(votes)),
                    lessons=digest(encode(examples)), cards=len({e["card"] for e in examples}))
        return plan, writer, examples
    if stage == "pools":
        return plan, writer, taste.jobs()
    plan.update(critic=verify(root, "train"), pools=verify(root, "pools"))
    pools = lab010.read_rows(root/"pools/pools.jsonl")
    return plan, writer, pools


def results(pools, scores, plan):
    data = taste.analyse(plan, pools, scores)
    return {"pools.jsonl": old.lines(pools), "scores.jsonl": old.lines(scores),
            "metrics.json": encode(data)+"\n", "report.html": au.render(taste.PAGE, data)}


def verify(root, stage, folder=None):
    folder = folder or root/stage
    sums = manifest(folder, stage)
    check((folder/"SHA256SUMS").read_bytes() == sums.encode(), "Checksum mismatch in "+stage)
    plan = old.load_json(folder/"plan.json")
    votes = read_votes(folder/"votes.json") if stage == "train" else None
    expected, _, inputs = prepare(root, stage, votes)
    expected.update(started=plan["started"], environment=plan["environment"])
    check(encode(plan) == encode(expected), "Source, parent or settings changed in "+stage)
    if stage == "train":
        log = old.load_json(folder/"training.json")
        check(len(log["losses"]) == math.ceil(len(inputs)/trainer.SETTINGS["accumulation"])
              and all(map(math.isfinite, log["losses"])) and log["reference_margins"] == []
              and log["parameters"] > 0 and 0 < log["max_update"] < math.inf, "Invalid critic training log")
        files = {"votes.json": encode(votes)+"\n"}
    elif stage == "pools":
        rows = lab010.read_rows(folder/"pools.jsonl")
        for job, row in zip(inputs, rows, strict=True):
            taste.validate_pool(job, row)
        files = {"pools.jsonl": old.lines(rows)}
    else:
        files = results(inputs, lab010.read_rows(folder/"scores.jsonl"), plan)
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    return digest(sums)


def train(path, writer, examples, folder, votes):
    print(len({e["card"] for e in examples}), "preferences ·", len(examples), "rotated lessons", flush=True)
    tok, base = trainer.load(path)
    items = [trainer.example(tok, e["messages"], e["answer"]) for e in examples]
    model = trainer.attach(base, writer)
    log = trainer.fit(model, items, False, 1, folder)
    (folder/"README.md").unlink(missing_ok=True)
    return {"votes.json": encode(votes)+"\n", "training.json": encode(log)+"\n"}


def generate(tok, model, job):
    messages = charm.messages(job["turns"])
    return dict(job=job, replies=[trainer.generate(tok, model, messages, seed, job["limit"])
                                  for seed in job["seeds"]])


def judge_pool(tok, model, row, judge):
    model.set_adapter("default" if judge == "frozen" else "critic")
    model.eval()
    record = dict(pool=digest(encode(row)), judge=judge)
    for mode in taste.MODES:
        record[mode] = [lab014.vote(tok, model, encore.ballot(row["job"], row["replies"], order), len(order))
                        for order in taste.orders(row, mode)]
    return record


def evaluate(root, plan, writer, inputs, path, resume):
    stage = plan["stage"]
    pending = root/(stage+".partial.json")
    writing = stage == "pools"
    tasks = [(j,) for j in inputs] if writing else [
        (row, judge) for row in inputs if taste.usable(row) for judge in taste.JUDGES]
    validate = taste.validate_pool if writing else taste.validate_scores
    rows = []
    if resume:
        partial = old.load_json(pending)
        plan["started"] = partial["plan"]["started"]
        rows = partial["rows"]
        check(encode(plan) == encode(partial["plan"]) and len(rows) <= len(tasks)
              and partial["checksum"] == digest(encode([plan, rows])), "Incompatible or corrupt partial run")
        for task, row in zip(tasks, rows):
            validate(*task, row)
    else:
        check(not pending.exists(), "Partial run exists. Repeat with --resume or change --root.")
    print(stage, "starting at", len(rows), "/", len(tasks), flush=True)
    if len(rows) < len(tasks):
        tok, base = trainer.load(path)
        model = trainer.attach(base, writer, train=False)
        if not writing:
            model.load_adapter(str(root/"train"), adapter_name="critic", is_trainable=False, local_files_only=True)
        run = generate if writing else judge_pool
        for task in tasks[len(rows):]:
            row = run(tok, model, *task)
            validate(*task, row)
            rows.append(row)
            save(pending, encode(dict(plan=plan, rows=rows, checksum=digest(encode([plan, rows])))))
            print(stage, len(rows), "/", len(tasks), flush=True)
    return {"pools.jsonl": old.lines(rows)} if writing else results(inputs, rows, plan)


def build(root, args):
    stage = args.command
    out = root/stage
    check(not out.exists(), f"Already exists. Use verify {stage} or change --root.")
    votes = read_votes(args.votes) if stage == "train" else None
    plan, writer, inputs = prepare(root, stage, votes)
    plan.update(environment=trainer.environment(), started=datetime.now(timezone.utc).isoformat())
    path = trainer.checkpoint(args.base)
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        if stage == "train":
            files = train(path, writer, inputs, folder, votes)
        else:
            files = evaluate(root, plan, writer, inputs, path, args.resume)
        for name, text in files.items():
            save(folder/name, text)
        save(folder/"plan.json", encode(plan)+"\n")
        save(folder/"SHA256SUMS", manifest(folder, stage))
        receipt = verify(root, stage, folder)
        folder.rename(out)
    print("Verified", out, receipt)
    if stage != "train":
        (root/(stage+".partial.json")).unlink(missing_ok=True)
    if stage == "exam":
        data = old.load_json(out/"metrics.json")
        print(len(data["deck"]), "eligible ·", len(data["excluded"]), "excluded")
        print("Blind review", (out/"report.html").as_uri())


def pack(root):
    receipt = verify(root, "exam")
    name = root/("JARVIS-LAB-015-"+receipt[:12]+".zip")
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
    for cmd in ("ballot", *FILES, "verify", "pack"):
        p = sub.add_parser(cmd)
        p.add_argument("--root", type=Path, default=ROOT)
        if cmd in FILES:
            p.add_argument("--base", type=Path)
        if cmd == "train":
            p.add_argument("--votes", type=Path, required=True)
        if cmd in ("pools", "exam"):
            p.add_argument("--resume", action="store_true")
        if cmd == "verify":
            p.add_argument("stage", choices=FILES)
            p.add_argument("--votes", type=Path)
    args = parser.parse_args(argv)
    cmd = args.command
    if cmd == "plan":
        print(len(taste.jobs()), "held-out conversations × 8 frozen draws · 2 judges × 2 formats")
        print("Exam SHA256", rt.digest(taste.TEST))
        return
    root = args.root.expanduser().resolve()
    check(all(not root.is_relative_to(r.resolve()) for r in (lab013.ROOT, lab014.ROOT)), "Keep prior labs separate")
    root.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    if cmd == "ballot":
        data = training_ballot()
        page = root/("training-"+data["run"][:12]+".html")
        save(page, au.render(taste.PAGE, data))
        print(len(data["deck"]), "training cards", page.as_uri())
        print("Export LAB-015-training-"+data["run"][:12]+".json")
    elif cmd == "verify":
        print("Verified", args.stage, verify(root, args.stage))
        if args.votes:
            check(args.stage == "exam", "Use exam choices with verify exam")
            data = old.load_json(root/"exam/metrics.json")
            print(json.dumps(taste.results(data, read_votes(args.votes)), indent=2, sort_keys=True))
    elif cmd == "pack":
        pack(root)
    else:
        build(root, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"LAB-015 stopped. {e}")

"""JARVIS-LAB-010 — The Rewrite Department. Local, opt-in. See docs/LAB-010.md."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import charm, charm_train as trainer, lab009 as old, rewrite, runtime as rt
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-010"
FILES = {
    "prepare": ("votes.json", "lessons.jsonl", "pairs.jsonl"),
    "sft": (*old.ADAPTER, "training.json"),
    "dpo": (*old.ADAPTER, "training.json"),
    "exam": ("records.jsonl", "metrics.json", "report.html"),
}


def workshop(source):
    data = old.verify(source/"workshop", "workshop")
    plan = old.load_json(source/"workshop/plan.json")
    check(plan["stock"] == old.load_json(trainer.PIN)["revision"] and plan["system"] == charm.SYSTEM,
          "Unexpected workshop base or system")
    return data, dict(schema="JARVIS-LAB-010.1", run=data["run"], parent=plan["parent"],
                      stock=plan["stock"], system=plan["system"],
                      sources={**old.sources(), **{f.name: rt.digest(f) for f in
                               (Path(__file__), Path(rewrite.__file__), rewrite.PAGE)}})


def manifest(folder, stage):
    files = [folder/name for name in ("plan.json", *FILES[stage])]
    check(all(f.is_file() and not f.is_symlink() for f in files), "Missing or linked evidence")
    return "".join(f"{rt.digest(f)}  {f.name}\n" for f in files)


def materials(data, saved):
    ballot = rewrite.validate(data, saved)
    lessons, pairs = rewrite.examples(data, ballot)
    check(lessons, "Save at least one original rewrite and export again. A/B alone can use LAB-009.")
    return {"votes.json": encode(ballot)+"\n", "lessons.jsonl": old.lines(lessons),
            "pairs.jsonl": old.lines(pairs)}


def exam_files(plan, rows):
    data = charm.ballot(plan, rows)
    page = charm.report(data).replace("JARVIS / LAB 009", "JARVIS / LAB 010", 1).replace(
        "The School of <em>Fucking Charm</em>", "The <em>Rewrite</em> Department", 1).replace(
        "School of Fucking Charm", "Rewrite Department", 1).replace(
        '"LAB-009-"+data.stage', '"LAB-010-"+data.stage', 1)
    return {"records.jsonl": old.lines(rows), "metrics.json": encode(data)+"\n", "report.html": page}


def read_rows(path):
    return [json.loads(s) for s in path.read_bytes().splitlines()]


def inputs(source, root, stage, dpo=False):
    data, plan = workshop(source)
    plan["stage"] = stage
    if stage == "prepare":
        return plan, data
    prepare = root/"prepare"
    plan["dataset"] = verify(source, root, "prepare")
    check(old.adapter_id(source/"sft", "sft") == plan["parent"], "Workshop SFT parent changed")
    if stage in ("dpo", "exam"):
        plan["rewrite"] = verify(source, root, "sft")
    if stage == "exam":
        if dpo:
            plan["dpo"] = verify(source, root, "dpo")
        plan.update(arms=["stock", "sft", "rewrite"]+(["dpo"] if dpo else []), sampling=trainer.SAMPLING)
        return plan, None
    plan["settings"] = trainer.SETTINGS
    return plan, read_rows(prepare/("lessons.jsonl" if stage == "sft" else "pairs.jsonl"))


def verify(source, root, stage, folder=None):
    folder = folder or root/stage
    sums = manifest(folder, stage)
    check((folder/"SHA256SUMS").read_bytes() == sums.encode(), "Checksum mismatch in "+stage)
    plan = old.load_json(folder/"plan.json")
    expected, data = inputs(source, root, stage, "dpo" in plan)
    if stage != "prepare":
        expected.update(started=plan["started"], environment=plan["environment"])
    if stage in old.TRAIN:
        epochs = plan["epochs"]
        check(type(epochs) is int and 1 <= epochs <= 5, "Unexpected epoch count")
        expected.update(epochs=epochs)
        log = old.load_json(folder/"training.json")
        size = trainer.SETTINGS["accumulation"]
        check(len(log["losses"]) == math.ceil(len(data)/size)*epochs
              and len(log["reference_margins"]) == (len(data) if stage == "dpo" else 0)
              and all(map(math.isfinite, log["reference_margins"]+log["losses"]))
              and log["parameters"] > 0 and 0 < log["max_update"] < math.inf, "Invalid training log")
    check(encode(plan) == encode(expected), "Source, parent or settings changed in "+stage)
    if stage == "prepare":
        files = materials(data, rewrite.read_votes(folder/"votes.json"))
    elif stage == "exam":
        files = exam_files(plan, read_rows(folder/"records.jsonl"))
    else:
        files = {}
    for name, text in files.items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    return digest(sums)


def train(source, root, path, plan, rows, folder):
    dpo = plan["stage"] == "dpo"
    tok, base = trainer.load(path)
    examples = []
    for row in rows:
        messages = charm.messages(row["turns"])
        if dpo:
            good, bad = (trainer.example(tok, messages, row[k]) for k in ("chosen", "rejected"))
            check(good != bad, "Identical tokenised completions")
            examples.append((good, bad))
        else:
            examples.append(trainer.example(tok, messages, row["answer"]))
    # Continue the existing adapter in memory. Save only into the new stage.
    model = trainer.attach(base, (root if dpo else source)/"sft")
    log = trainer.fit(model, examples, dpo, plan["epochs"], folder)
    (folder/"README.md").unlink(missing_ok=True)
    return {"training.json": encode(log)+"\n"}


def exam(source, root, path, plan):
    tok, model = trainer.load(path)
    model.eval()
    rows = []
    for arm in plan["arms"]:
        if arm == "sft":
            model = trainer.attach(model, source/"sft", train=False)
        elif arm in ("rewrite", "dpo"):
            adapter = root/("sft" if arm == "rewrite" else "dpo")
            model.load_adapter(str(adapter), adapter_name=arm, is_trainable=False, local_files_only=True)
            model.set_adapter(arm)
            model.eval()
        for job in charm.jobs("exam", [arm]):
            reply = trainer.generate(tok, model, charm.messages(job["turns"]), job["seed"], job["limit"])
            rows.append(dict(job=job, **reply))
        print(arm, len(rows), "completed so far", flush=True)
    return exam_files(plan, rows)


def build(args, folder):
    source, root, stage = args.source, args.root, args.stage
    plan, data = inputs(source, root, stage, getattr(args, "dpo", False))
    if stage == "prepare":
        files = materials(data, rewrite.read_votes(args.votes))
        print(len(files["lessons.jsonl"].splitlines()), "rewrites ·",
              len(files["pairs.jsonl"].splitlines()), "preferences")
    else:
        plan.update(started=datetime.now(timezone.utc).isoformat(), environment=trainer.environment())
        path = trainer.checkpoint(args.base)
        if stage == "exam":
            files = exam(source, root, path, plan)
        else:
            plan.update(epochs=args.epochs)
            files = train(source, root, path, plan, data, folder)
    for name, text in files.items():
        save(folder/name, text)
    save(folder/"plan.json", encode(plan)+"\n")
    save(folder/"SHA256SUMS", manifest(folder, stage))
    return verify(source, root, stage, folder)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="stage", required=True)
    for stage in ("review", *FILES, "ask", "verify"):
        cmd = subs.add_parser(stage)
        cmd.add_argument("--source", type=Path, default=old.ROOT, help="Existing LAB-009 experiment")
        cmd.add_argument("--root", type=Path, default=ROOT, help="Separate LAB-010 experiment")
        if stage in ("review", "prepare", "verify"):
            cmd.add_argument("--votes", type=Path, required=stage == "prepare")
        if stage == "verify":
            cmd.add_argument("target", choices=FILES)
        if stage in (*old.TRAIN, "exam", "ask"):
            cmd.add_argument("--base", type=Path)
        if stage in old.TRAIN:
            cmd.add_argument("--epochs", type=int, default=1, choices=range(1, 6))
        if stage in ("exam", "ask"):
            cmd.add_argument("--dpo", action="store_true")
        if stage == "ask":
            cmd.add_argument("prompt")
    args = parser.parse_args(argv)
    source = args.source = args.source.expanduser().resolve()
    root = args.root = args.root.expanduser().resolve()
    stage = args.stage
    check(not root.is_relative_to(source) and not source.is_relative_to(root), "Use separate experiment roots")
    if stage == "verify":
        print("Verified", args.target, verify(source, root, args.target))
        if args.votes:
            check(args.target == "exam", "Only the exam accepts ratings here")
            old.ratings(old.load_json(root/"exam/metrics.json"), rewrite.read_votes(args.votes))
        return
    if stage == "ask":
        check(charm.valid_text(args.prompt) and len(args.prompt) <= 1600, "Use a short plain prompt")
        name = "dpo" if args.dpo else "sft"
        verify(source, root, name)
        trainer.environment()
        tok, base = trainer.load(trainer.checkpoint(args.base))
        reply = trainer.generate(tok, trainer.attach(base, root/name, train=False),
                                 charm.messages([args.prompt]), 909, 512)
        check(reply["reason"] == "stop" and charm.valid_text(reply["answer"]), "Invalid or incomplete reply")
        print(reply["answer"])
        return
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    if stage == "review":
        data, _ = workshop(source)
        saved = rewrite.read_votes(args.votes) if args.votes else None
        page = rewrite.review(data, saved)
        name = "review-"+digest(page)[:12]+".html"
        out = root/name
        if not out.exists():
            with out.open("xb") as f:
                f.write(page.encode())
        check(not out.is_symlink() and out.read_bytes() == page.encode(), "Review file changed")
        print("Open", out.as_uri())
        return
    out = root/stage
    check(not out.exists() and not out.is_symlink(), f"{out} already exists. Use a fresh --root.")
    with TemporaryDirectory(dir=root, prefix="."+stage+"-") as tmp:
        folder = Path(tmp)
        receipt = build(args, folder)
        folder.rename(out)
    print("Verified", out, receipt)
    if stage == "exam":
        print("Blind review", (out/"report.html").as_uri())


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Restart the unfinished stage.")
    except PackageNotFoundError as exc:
        sys.exit(f"Missing {exc.name}. Use the environment in docs/LAB-009.md.")
    except (OSError, ValueError, RuntimeError, ImportError, KeyError, TypeError) as exc:
        sys.exit(f"LAB-010 stopped. {exc}")

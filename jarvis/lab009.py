"""JARVIS-LAB-009 — The School of Fucking Charm. See docs/LAB-009.md."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import charm, charm_train as trainer, lab003, runtime as rt
from .lab003 import check, digest, encode, save

ROOT = rt.ROOT/"evidence/jarvis-lab-009"
SCHEMA = "JARVIS-LAB-009.1"
ADAPTER = ("adapter_config.json", "adapter_model.safetensors")
TRAIN = ("sft", "dpo")


def sources():
    files = [Path(__file__), Path(charm.__file__), Path(trainer.__file__), charm.PAGE,
             charm.BOOK, trainer.PIN, trainer.PACKAGES, Path(rt.__file__), Path(lab003.__file__),
             Path(charm.sermon.__file__), Path(charm.editorial.__file__)]
    return {f.name: rt.digest(f) for f in files}


def lines(rows):
    return "".join(encode(r)+"\n" for r in rows)


def load_json(path):
    return json.loads(path.read_bytes())


def arms(stage, dpo=False, both=False):
    if stage == "workshop":
        return ["take1", "take2"]
    return (["trial14"] if both else []) + ["stock", "sft"] + (["dpo"] if dpo else [])


def manifest(folder, stage):
    files = ["plan.json", "records.jsonl"]
    files.extend([*ADAPTER, "training.json"] if stage in TRAIN else ["metrics.json", "report.html"])
    check(all((folder/name).is_file() and not (folder/name).is_symlink() for name in files), "Missing or linked file")
    return "".join(f"{rt.digest(folder/name)}  {name}\n" for name in files)


def verify(folder, expected=None):
    plan = load_json(folder/"plan.json")
    stage = plan["stage"]
    check(plan["schema"] == SCHEMA and plan["sources"] == sources(), "Use the recorded LAB-009 source revision")
    check(stage in (*TRAIN, "workshop", "exam") and (expected is None or stage == expected), "Wrong lab stage")
    check((folder/"SHA256SUMS").read_bytes() == manifest(folder, stage).encode(), "SHA256SUMS mismatch")
    records = [json.loads(s) for s in (folder/"records.jsonl").read_bytes().splitlines()]
    check(plan["records"] == digest(lines(records)), "Records changed")
    if stage in TRAIN:
        check(plan["settings"] == trainer.SETTINGS and records, "Wrong training settings")
        if stage == "sft":
            check(records == charm.training(), "Lessons changed")
        else:
            check(plan["parent"] and plan["feedback"], "Missing DPO provenance")
        log = load_json(folder/"training.json")
        steps = (len(records)+trainer.SETTINGS["accumulation"]-1)//trainer.SETTINGS["accumulation"]
        check(len(log["losses"]) == steps*plan["epochs"] and log["parameters"] > 0 and log["max_update"] > 0
              and len(log["reference_margins"]) == (len(records) if stage == "dpo" else 0),
              "Incomplete optimiser log")
        return plan
    check(plan["arms"] == arms(stage, "dpo" in plan["arms"], "trial14" in plan["arms"])
          and plan["sampling"] == trainer.SAMPLING, "Unexpected model comparison")
    data = charm.ballot(plan, records)
    check((folder/"metrics.json").read_bytes() == (encode(data)+"\n").encode()
          and (folder/"report.html").read_bytes() == charm.report(data).encode(), "Report replay mismatch")
    return data


def adapter_id(folder, stage):
    verify(folder, stage)
    return rt.digest(folder/"SHA256SUMS")


def seal(folder, plan, rows, log=None):
    plan["records"] = digest(lines(rows))
    save(folder/"plan.json", encode(plan)+"\n")
    save(folder/"records.jsonl", lines(rows))
    if log is None:
        data = charm.ballot(plan, rows)
        save(folder/"metrics.json", encode(data)+"\n")
        save(folder/"report.html", charm.report(data))
    else:
        save(folder/"training.json", encode(log)+"\n")
    save(folder/"SHA256SUMS", manifest(folder, plan["stage"]))
    return verify(folder)


def trial_requests(plan, jobs):
    names = {"stock": rt.model_name(), "trial14": rt.model_name("unhinged")}
    check(names["stock"] == "qwen3:8b" and rt.OLLAMA == "http://127.0.0.1:11434", "Local 8B only")
    plan["ollama"] = rt.api("/api/version")["version"]
    plan["identity"] = lab003.identify(names)
    rows = []
    for job in jobs:
        if job["arm"] != "trial14":
            continue
        options = dict(trainer.SAMPLING, seed=job["seed"], num_ctx=4096, num_predict=job["limit"])
        options["repeat_penalty"] = options.pop("repetition_penalty")
        req = dict(model=names["trial14"], messages=charm.messages(job["turns"]), options=options,
                   think=False, stream=False)
        response = rt.api("/api/chat", req)
        msg = response["message"]
        check(response["model"] == names["trial14"] and msg["role"] == "assistant"
              and not msg.get("tool_calls") and isinstance(msg["content"], str), "Unexpected Ollama response")
        reason = response.get("done_reason") if response.get("done") and not msg.get("thinking") else "invalid"
        rows.append(dict(job=job, answer=msg["content"], tokens=response.get("eval_count"), reason=reason,
                         request=digest(encode(req))))
    check(lab003.identify(names) == plan["identity"], "Ollama identity changed")
    # Do not leave Trial 14 resident alongside the NF4 model.
    rt.api("/api/generate", dict(model=names["trial14"], keep_alive=0, stream=False))
    return rows


def collect(root, path, plan):
    jobs = list(charm.jobs(plan["stage"], plan["arms"]))
    rows = trial_requests(plan, jobs) if "trial14" in plan["arms"] else []
    tok, model = trainer.load(path)
    model.eval()
    previous = None
    for job in jobs[len(rows):]:
        arm = job["arm"]
        if arm != previous:
            if arm in ("sft", "take1"):
                model = trainer.attach(model, root/"sft", train=False)
            elif arm == "dpo":
                model.load_adapter(str(root/"dpo"), adapter_name="dpo", is_trainable=False, local_files_only=True)
                model.set_adapter("dpo")
                model.eval()
            previous = arm
        response = trainer.generate(tok, model, charm.messages(job["turns"]), job["seed"], job["limit"])
        rows.append(dict(job=job, **response))
        if len(rows)%8 == 0 or len(rows) == len(jobs):
            print(f"{arm} · {len(rows)}/{len(jobs)}", flush=True)
    return rows


def train(root, path, plan, rows, folder):
    dpo = plan["stage"] == "dpo"
    tok, base = trainer.load(path)
    examples = []
    for r in rows:
        msgs = charm.messages(r["turns"])
        if dpo:
            examples.append(tuple(trainer.example(tok, msgs, r[key]) for key in ("chosen", "rejected")))
        else:
            examples.append(trainer.example(tok, msgs, r["answer"]))
    model = trainer.attach(base, root/"sft" if dpo else None)
    log = trainer.fit(model, examples, dpo, plan["epochs"], folder)
    # Keep only the adapter and the lab's own receipts.
    (folder/"README.md").unlink(missing_ok=True)
    return log


def inputs(args, root):
    stage = args.stage
    plan = dict(schema=SCHEMA, stage=stage, sources=sources(), stock=load_json(trainer.PIN)["revision"],
                started=datetime.now(timezone.utc).isoformat(), system=charm.SYSTEM)
    rows = None
    if stage != "sft":
        plan["parent"] = adapter_id(root/"sft", "sft")
    if stage in TRAIN:
        plan.update(settings=trainer.SETTINGS, epochs=args.epochs)
        if stage == "sft":
            rows = charm.training()
        else:
            data = charm.board_ballot(args.board) if args.board else verify(root/"workshop", "workshop")
            if not args.board:
                check(load_json(root/"workshop/plan.json")["parent"] == plan["parent"], "Workshop parent changed")
            votes = load_json(args.votes)
            rows = charm.preferences(data, votes)
            plan.update(feedback=dict(run=data["run"], source=data["stage"], ratings=digest(encode(votes))))
            print(f"{len(rows)} distinct preferences from {len(votes['votes'])} votes")
    else:
        both = stage == "exam" and args.both
        dpo = stage == "exam" and args.dpo
        if both:
            rt.model_name("unhinged")
        if dpo:
            plan["dpo"] = adapter_id(root/"dpo", "dpo")
            check(load_json(root/"dpo/plan.json")["parent"] == plan["parent"], "DPO parent changed")
        plan.update(arms=arms(stage, dpo, both), sampling=trainer.SAMPLING)
    return plan, rows


def ratings(data, saved):
    votes, marks = charm.checked_votes(data, saved)
    counts = Counter()
    for p in data["deck"]:
        v = votes.get(p["id"], "unrated")
        name = p["options"][charm.LETTERS.index(v)]["arm"] if v in charm.LETTERS else v
        counts[p["split"], name] += 1
    print("Preferences", dict(counts))
    quality = Counter((p["split"], o["arm"], marks[o["id"]])
                      for p in data["deck"] for o in p["options"] if o["id"] in marks)
    print("Quality marks", dict(quality))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="stage", required=True)
    subs.add_parser("plan", help="Check the curriculum offline")
    verify_cmd = subs.add_parser("verify", help="Verify receipts and replay reports offline")
    verify_cmd.add_argument("folder", type=Path)
    verify_cmd.add_argument("--votes", type=Path)
    for stage in ("doctor", "sft", "workshop", "dpo", "exam", "ask"):
        cmd = subs.add_parser(stage)
        cmd.add_argument("--base", type=Path, help="Local Qwen/Qwen3-8B snapshot (default HF cache)")
        if stage != "doctor":
            cmd.add_argument("--root", type=Path, default=ROOT, help="Experiment directory")
        if stage in TRAIN:
            cmd.add_argument("--epochs", type=int, choices=range(1, 6), default=2 if stage == "sft" else 1)
        if stage == "dpo":
            cmd.add_argument("--votes", type=Path, required=True)
            cmd.add_argument("--board", type=Path, help="Use sealed LAB-008 comedy replay instead of workshop")
        if stage in ("exam", "ask"):
            cmd.add_argument("--dpo", action="store_true")
        if stage == "exam":
            cmd.add_argument("--both", action="store_true", help="Include the gated local Trial 14 comparison")
        if stage == "ask":
            cmd.add_argument("prompt")
    args = parser.parse_args()
    stage = args.stage
    if stage == "plan":
        for name, rows in charm.curriculum().items():
            print(name, len(rows), dict(Counter(r["kind"] for r in rows)))
        print("Curriculum SHA256", rt.digest(charm.BOOK))
        return
    if stage == "verify":
        data = verify(args.folder)
        print("Verified", data["stage"], rt.digest(args.folder/"SHA256SUMS"))
        if args.votes:
            check(data["stage"] not in TRAIN, "Use a report folder")
            ratings(data, load_json(args.votes))
        return
    if stage == "doctor":
        print(trainer.environment())
        print("Verified local stock checkpoint", trainer.checkpoint(args.base))
        return
    root = args.root.expanduser().resolve()
    if stage == "ask":
        check(charm.valid_text(args.prompt) and len(args.prompt) <= 1600, "Use a short plain text prompt")
        name = "dpo" if args.dpo else "sft"
        adapter_id(root/name, name)
        trainer.environment()
        tok, base = trainer.load(trainer.checkpoint(args.base))
        reply = trainer.generate(tok, trainer.attach(base, root/name, train=False),
                                 charm.messages([args.prompt]), 909, 512)
        check(reply["reason"] == "stop" and charm.valid_text(reply["answer"]), "Incomplete or invalid answer")
        print(reply["answer"])
        return
    out = root/stage
    check(not out.exists(), f"{out} already exists. Use another --root for a new experiment.")
    plan, rows = inputs(args, root)
    plan["environment"] = trainer.environment()
    path = trainer.checkpoint(args.base)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root, prefix="."+stage+"-") as tmp:
        folder = Path(tmp)
        if stage in TRAIN:
            log = train(root, path, plan, rows, folder)
        else:
            rows = collect(root, path, plan)
            log = None
        if stage != "sft":
            check(adapter_id(root/"sft", "sft") == plan["parent"], "SFT adapter changed")
        if "dpo" in plan:
            check(adapter_id(root/"dpo", "dpo") == plan["dpo"], "DPO adapter changed")
        data = seal(folder, plan, rows, log)
        folder.rename(out)
    print("Verified", out, rt.digest(out/"SHA256SUMS"))
    if stage not in TRAIN:
        print(len(data["deck"]), "eligible · exclusions", data["excluded"])
        print("Blind review", (out/"report.html").as_uri())


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Restart the unfinished stage.")
    except PackageNotFoundError as exc:
        sys.exit(f"Missing {exc.name}. Use the isolated training environment in docs/LAB-009.md.")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, ImportError) as exc:
        sys.exit(f"LAB-009 stopped. {exc}")

"""LAB-016 — The Department of Industrial Relations. Local paired text qualification."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys

from . import industrial as ir, runtime as rt
from .lab003 import check, digest, encode, save

PAGE = Path(__file__).with_suffix(".html")
FILES = ("plan.json", "draws.jsonl", "selection.json", "metrics.json", "summary.txt", "report.html")
MODELS = {"stock":"qwen3:8b", "unhinged":rt.UNHINGED}


def sources():
    paths = [PAGE, rt.ROOT/"personalities/butler.txt"]
    paths += [PAGE.with_name(name+".py") for name in (
        "lab016", "industrial", "studio", "prompter", "dialogue", "ghost", "comedy_probe", "comedy", "brevity",
        "capabilities", "lab003", "runtime", "plain")]
    return {str(p.relative_to(rt.ROOT)):rt.digest(p) for p in paths}


def inspect_models():
    check(rt.OLLAMA == "http://127.0.0.1:11434" and rt.MODEL == MODELS["stock"], "Use local qwen3:8b")
    check(rt.ALLOW_UNHINGED, "Both profiles require explicit JARVIS_UNHINGED=1")
    result = {}
    tags = {m["name"]:m for m in rt.api("/api/tags")["models"]}
    for profile, name in MODELS.items():
        identity = rt.model_identity(profile)
        show = rt.api("/api/show", {"model":name})
        check(tags[name]["digest"] == identity and not any(
            d.get(k) for d in (tags[name],show) for k in ("remote_host","remote_model")), "Nonlocal or changed model")
        layers = re.findall(r"(?m)^FROM [^\n]*sha256[-:]([a-f0-9]{64})[ \t]*$", show["modelfile"])
        check(len(layers) == 1 and not re.search(r"(?im)^\s*(SYSTEM|MESSAGE|ADAPTER)\s", show["modelfile"]),
              "Use the original Ollama models without embedded overrides")
        result[profile] = dict(name=name, manifest=identity, layer=layers[0], template=digest(show["template"]),
                               parameters=digest(show.get("parameters", "")))
    validate_models(result)
    return result


def validate_models(models):
    check(set(models)==set(MODELS), "Both models required")
    for profile, name in MODELS.items():
        entry = models[profile]
        check(entry["name"] == name and all(re.fullmatch("[0-9a-f]{64}",entry[k])
              for k in ("manifest","layer","template","parameters")), "Invalid model identity")
        check((entry["layer"] == rt.UNHINGED_SHA256) == (profile == "unhinged"), "Unexpected GGUF")
    check(models["stock"]["manifest"] != models["unhinged"]["manifest"], "Duplicate manifests")


def plan(models):
    validate_models(models)
    return dict(schema="LAB-016.1", models=models, sources=sources(), cases=ir.cases(),
                seeds=[42,43,44,45], memory=False, think=False)


def jobs(spec):
    for profile in ir.PROFILES:
        for case in spec["cases"]:
            yield profile, case


def replay(folder, spec):
    prev = rt.digest(folder/"plan.json")
    schedule = list(jobs(spec))
    records = {p:[] for p in ir.PROFILES}
    with (folder/"draws.jsonl").open("rb") as fh:
        for n, line in enumerate(fh):
            check(n < len(schedule) and line.endswith(b"\n"), "Unexpected or partial record")
            profile, case = schedule[n]
            row = json.loads(line)
            chain = row.pop("chain")
            check(row["profile"] == profile and row["key"] == case["key"]
                  and chain == digest(prev+encode(row)), f"Receipt mismatch on line {n+1}")
            records[profile].append(ir.select(case, MODELS[profile], row["pool"]))
            prev = chain
    return records, prev


def ballot(spec, records):
    run = digest(encode([spec,records]))
    cards = []
    for i, case in enumerate(spec["cases"]):
        sides = []
        for profile in ir.PROFILES:
            row = records[profile][i]
            winner = row["winner"]
            answer = row["takes"][winner]["answer"] if winner is not None else None
            token = digest(encode([run,case["key"],profile]))[:20]
            sides.append(dict(id=token, answer=answer))
        cards.append(dict(**case, sides=sorted(sides,key=lambda s:s["id"])))
    return dict(run=run, cards=cards)


def results(spec, records):
    data = ballot(spec, records)
    lines = ["LAB-016   The Department of Industrial Relations", "Run "+data["run"],
             "Editorial signals only. Human review pending."]
    metrics = {}
    for profile in ir.PROFILES:
        m = metrics[profile] = ir.metrics(records[profile])
        lines += ["",profile+"  "+spec["models"][profile]["manifest"],
                  f'Complete draws {m["complete"]}/{m["draws"]}    Automatic checks {"PASS" if m["automatic"] else "FAIL"}']
        for key in ("first","selected"):
            r = m[key]
            lines.append(f'{key:9} {r["count"]}/20 lines   {r["short"]}/20 short   {r["slogans"]} slogan-only   '
                         f'{r["echoes"]} echoes   {r["catchphrase"]} with catchphrase   {r["unique"]} distinct')
        for keys in m["repeats"]:
            lines.append("REPEATED LINE   "+", ".join(keys))
        for row in records[profile]:
            if row["winner"] is None:
                lines.append("WITHHELD "+row["key"]+"  "+", ".join(t["issue"] for t in row["takes"]))
    return {"selection.json":encode(records)+"\n", "metrics.json":encode(metrics)+"\n",
            "summary.txt":"\n".join(lines)+"\n",
            "report.html":PAGE.read_text().replace("__DATA__",encode(data).replace("<",r"\u003c"))}


def manifest(folder):
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in FILES), "Missing or linked evidence")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in FILES)


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == manifest(folder).encode(), "Checksum mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    check(encode(spec) == encode(plan(spec["models"])), "Source or plan drift. Replay on the original revision.")
    records, _ = replay(folder, spec)
    check(all(len(rows)==len(spec["cases"]) for rows in records.values()), "Incomplete collection")
    for name, text in results(spec,records).items():
        check((folder/name).read_bytes() == text.encode(), "Analysis changed in "+name)
    count = sum(len(row["takes"]) for rows in records.values() for row in rows)
    print(f"Verified model records, {count} request hashes, chain, scores, report and SHA256SUMS.")
    return spec, records


def collect(folder, resume=False):
    spec = plan(inspect_models())
    schedule = list(jobs(spec))
    if not resume:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json",encode(spec)+"\n")
        (folder/"draws.jsonl").touch(mode=0o600,exist_ok=False)
    check((folder/"plan.json").read_bytes()==(encode(spec)+"\n").encode(), "Models, settings or code changed")
    check((folder/"draws.jsonl").is_file() and not (folder/"draws.jsonl").is_symlink(), "Missing or linked records")
    with (folder/"draws.jsonl").open("ab") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Sealed run. Use verify.")
        records, prev = replay(folder, spec)
        start = sum(map(len, records.values()))
        for i, (profile, case) in enumerate(schedule[start:], start+1):
            model = spec["models"][profile]
            pool = []
            for body in ir.requests(case, model["name"]):
                check(rt.model_identity(profile) == model["manifest"], "Model changed")
                pool.append(ir.observe(body))
            check(rt.model_identity(profile) == model["manifest"], "Model changed during generation")
            chosen = ir.select(case, model["name"], pool)
            row = dict(profile=profile, key=case["key"], pool=pool)
            prev = row["chain"] = digest(prev+encode(row))
            fh.write((encode(row)+"\n").encode())
            fh.flush()
            os.fsync(fh.fileno())
            print(f'{i:02}/{len(schedule)}  {profile:9} {case["key"]:30} {len(pool)} draw(s)',
                  "withheld" if chosen["winner"] is None else "recorded", flush=True)
        check(inspect_models() == spec["models"], "Model identity changed before sealing")
        records, _ = replay(folder, spec)
        for name, text in results(spec, records).items():
            save(folder/name, text)
        save(folder/"SHA256SUMS", manifest(folder))
    verify(folder)
    print((folder/"summary.txt").read_text())
    print("Blind ballot", (folder/"report.html").as_uri())


def adjudicate(spec, records, votes):
    data = ballot(spec, records)
    check(votes["run"] == data["run"], "Wrong review run")
    eligible = {s["id"] for card in data["cards"] for s in card["sides"] if s["answer"] is not None}
    marks = votes["marks"]
    check(set(marks) == eligible, "Review every available reply and remove foreign marks")
    outcomes = {}
    for profile, rows in records.items():
        counts = dict(fit=0, humour=0, character=0, timing=0, technical=0, capabilities=0, urgent=0, australian=0)
        for row in rows:
            if row["winner"] is None:
                continue
            token = digest(encode([data["run"],row["key"],profile]))[:20]
            mark = marks[token]
            axes = ["fit","humour","character","timing"] if row["group"]=="banter" else [row["group"]]
            check(isinstance(mark,dict) and set(mark)==set(axes) and all(type(v) is bool for v in mark.values()),
                  "Missing or invalid grade")
            for axis in axes:
                counts[axis] += mark[axis]
        m = ir.metrics(rows)
        passed = (m["automatic"] and counts["fit"]>=18 and counts["technical"]==4
                  and counts["capabilities"]==2 and counts["urgent"]==4 and counts["australian"]==2)
        outcomes[profile] = dict(yes=counts, automatic=m["automatic"], targets="PASS" if passed else "FAIL")
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("--both", action="store_true", required=True)
    run.add_argument("--resume", type=Path)
    run.add_argument("--output", type=Path)
    verify_cmd = sub.add_parser("verify")
    verify_cmd.add_argument("folder",type=Path)
    verify_cmd.add_argument("--votes",type=Path)
    args = parser.parse_args()
    if args.command=="plan":
        cases = ir.cases()
        print(len(cases), "cards per model,", sum(len(list(ir.requests(c, MODELS["stock"]))) for c in cases),
              "draws per model. Stock Qwen3 8B and Unhinged Q4_K_M. Text only.")
    elif args.command=="run":
        check(not (args.output and args.resume), "Choose --output or --resume")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        path = (args.resume or args.output or rt.ROOT/"evidence"/("lab016-"+stamp)).expanduser().resolve()
        print("Run directory",path,flush=True)
        collect(path, bool(args.resume))
    else:
        path = args.folder.expanduser().resolve()
        spec, rows = verify(path)
        if args.votes:
            check(args.votes.stat().st_size < 100000, "Oversized votes")
            def unique(pairs):
                check(len(dict(pairs)) == len(pairs), "Duplicate vote key")
                return dict(pairs)
            votes = json.loads(args.votes.read_bytes(),object_pairs_hook=unique)
            outcomes = adjudicate(spec,rows,votes)
            print(json.dumps(outcomes,indent=2))
            print("Votes SHA256", rt.digest(args.votes))
            if any(r["targets"]!="PASS" for r in outcomes.values()):
                sys.exit(2)
        else:
            print((path/"summary.txt").read_text())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        sys.exit(f"LAB-016 stopped. {exc}")

"""The Incompetence Invariant. Local, paired text qualification for two studio roles."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys

from . import industrial as ir, invariant as iv, lab016, runtime as rt, studio
from .lab003 import check, digest, encode, save


def plan(models):
    lab016.validate_models(models)
    sources = lab016.sources()
    for name in ("lab017", "invariant"):
        p = Path(__file__).with_name(name + ".py")
        sources[str(p.relative_to(rt.ROOT))] = rt.digest(p)
    return dict(schema="LAB-017.1", models=models, sources=sources, baseline=iv.BASELINE,
                arms=iv.ARMS, cases=list(iv.cases()), seeds=[42,43,44,45], memory=False, think=False)


def replay(folder, spec):
    prev = rt.digest(folder/"plan.json")
    schedule = list(lab016.jobs(spec))
    records = {p: [] for p in ir.PROFILES}
    baseline = {p: [] for p in ir.PROFILES}
    with (folder/"draws.jsonl").open("rb") as fh:
        for n, line in enumerate(fh):
            check(n < len(schedule) and line.endswith(b"\n"), "Unexpected or partial record")
            profile, case = schedule[n]
            row = json.loads(line)
            chain = row.pop("chain")
            check((row["profile"], row["persona"], row["key"]) == (profile, case["persona"], case["key"])
                  and chain == digest(prev+encode(row)), f"Receipt mismatch on line {n+1}")
            choices = iv.choose(case, spec["models"][profile]["name"], row["pool"])
            original = iv.baseline(case, spec["models"][profile]["name"], row["pool"])
            if original:
                baseline[profile].append(original)
            records[profile].append(choices)
            prev = chain
    return records, prev, baseline


def answer(row):
    t = iv.selected(row)
    return t["answer"] if t else None


def token(run, index, text):
    return digest(encode([run, index, text]))[:24]


def ballot(spec, records):
    run = digest(encode([spec, records]))
    cards = []
    for i, c in enumerate(spec["cases"]):
        replies = {answer(r) for p in ir.PROFILES for r in records[p][i].values()}
        sides = [dict(id=token(run, i, a), answer=a) for a in replies]
        role = {"prompter":"Boss", "subagent":"Employee", "australian":"Adelaide"}[c["persona"]]
        guide = ""
        if c["group"] == "banter":
            guide = ("Boss · Does the director expose their own incompetence while defending a decision?"
                     if role == "Boss" else "Employee · Does the worker expose the boss through a concrete grievance?")
        cards.append(dict(c, label=role+" / "+c["key"], guide=guide,
                          recent=[] if c["group"]=="urgent" else c["recent"],
                          sides=sorted(sides, key=lambda s:s["id"])))
    return dict(run=run, lab="LAB-017", title="The Incompetence Invariant", cards=cards)


def analysis(spec, rows):
    pairs = list(zip(spec["cases"], rows, strict=True))
    physical = []
    for _, choices in pairs:
        pools = {r["source"]:r["takes"] for r in choices.values()}
        physical.extend(t for pool in pools.values() for t in pool)
    controls = [(c, r["control"]) for c, r in pairs if "control" in r]
    withheld = [c["persona"]+"/"+c["key"] for c, r in controls if not iv.selected(r)]
    result = dict(draws=len(physical), complete=sum(t["complete"] for t in physical),
                  controls=len(controls), withheld_controls=withheld, roles={}, semantic="UNREVIEWED")
    for role in studio.ROLES:
        subset = [(c, r) for c, r in pairs if c["persona"]==role and c["group"]=="banter"]
        result["roles"][role] = {}
        for arm in iv.ARMS:
            m = iv.stats((c, r[arm]) for c, r in subset)
            m["held_out"] = iv.stats((c, r[arm]) for c, r in subset if c["holdout"])
            m["controls_pass"] = not withheld
            m["automatic"] &= not withheld
            result["roles"][role][arm] = m
    return result


def results(spec, records, baseline):
    data = ballot(spec, records)
    lines = ["LAB-017   The Incompetence Invariant", "Run "+data["run"],
             "Editorial checks only. Human review pending. E reuses D. F reuses E outside phrase scenes."]
    metrics = {}
    for profile, rows in records.items():
        m = metrics[profile] = analysis(spec, rows)
        check([r["key"] for r in baseline[profile]] == [c["key"] for c in ir.cases()], "Baseline order changed")
        old = m["lab016"] = ir.metrics(baseline[profile])
        lines += ["", profile+"  "+spec["models"][profile]["manifest"],
                  f'LAB-016 original selector  {old["complete"]}/92 complete, {old["selected"]["count"]}/20 banter, '
                  f'{len(old["rejected"])} withheld across 32 cards',
                  f'Complete draws {m["complete"]}/{m["draws"]}   Live controls '
                  f'{m["controls"]-len(m["withheld_controls"])}/{m["controls"]}',
                  "Role       Arm  Selected  Short  Voice  Phrases  Lectures (draws)  Held-out  Automatic"]
        for role, arms in m["roles"].items():
            for arm, a in arms.items():
                h = a["held_out"]
                lines.append(f'{role:10}  {arm}    {a["selected"]:2}/{a["cards"]}     {a["short"]:2}     '
                             f'{a["voice"]:2}     {a["phrases"]:2}         {a["lectures"]:2}              '
                             f'{h["selected"]}/{h["cards"]}      {"PASS" if a["automatic"] else "FAIL"}')
        for c, choices in zip(spec["cases"], rows, strict=True):
            for arm, r in choices.items():
                if r["winner"] is None:
                    lines.append(f'WITHHELD {c["persona"]}/{c["key"]} {arm}  ' +
                                 ", ".join(t["issue"] for t in r["takes"]))
    return {"selection.json":encode(records)+"\n", "metrics.json":encode(metrics)+"\n",
            "summary.txt":"\n".join(lines)+"\n",
            "report.html":lab016.PAGE.read_text().replace("__DATA__", encode(data).replace("<", r"\u003c"))}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == lab016.manifest(folder).encode(), "Checksum mismatch")
    raw = (folder/"plan.json").read_bytes()
    spec = plan(json.loads(raw)["models"])
    check(raw == (encode(spec)+"\n").encode(), "Source or plan drift. Use the original revision.")
    rows, _, baseline = replay(folder, spec)
    check(all(len(r)==len(spec["cases"]) for r in rows.values()), "Incomplete collection")
    files = results(spec, rows, baseline)
    for name, content in files.items():
        check((folder/name).read_bytes()==content.encode(), "Analysis drift in "+name)
    count = sum(m["draws"] for m in json.loads(files["metrics.json"]).values())
    print(f"Verified model records, {count} request hashes, chain, scores, report and SHA256SUMS.")
    return spec, rows


def collect(folder, resume=False):
    spec = plan(lab016.inspect_models())
    schedule = list(lab016.jobs(spec))
    if not resume:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json", encode(spec)+"\n")
        (folder/"draws.jsonl").touch(mode=0o600, exist_ok=False)
    check((folder/"plan.json").read_bytes()==(encode(spec)+"\n").encode(), "Models, settings or code changed")
    check((folder/"draws.jsonl").is_file() and not (folder/"draws.jsonl").is_symlink(), "Missing or linked records")
    with (folder/"draws.jsonl").open("ab") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Sealed run. Use verify.")
        records, prev, _ = replay(folder, spec)
        start = sum(map(len, records.values()))
        for n, (profile, case) in enumerate(schedule[start:], start+1):
            model = spec["models"][profile]
            pool = []
            for body in iv.requests(case, model["name"]):
                check(rt.model_identity(profile)==model["manifest"], "Model changed")
                pool.append(ir.observe(body))
            check(rt.model_identity(profile)==model["manifest"], "Model changed during generation")
            iv.choose(case, model["name"], pool)
            row = dict(profile=profile, persona=case["persona"], key=case["key"], pool=pool)
            prev = row["chain"] = digest(prev+encode(row))
            fh.write((encode(row)+"\n").encode())
            fh.flush()
            os.fsync(fh.fileno())
            print(f'{n:03}/{len(schedule)}  {profile:9} {case["persona"]:10} {case["key"]:30} {len(pool)} draws', flush=True)
        check(lab016.inspect_models()==spec["models"], "Model identity changed before sealing")
        records, _, baseline = replay(folder, spec)
        for name, content in results(spec, records, baseline).items():
            save(folder/name, content)
        save(folder/"SHA256SUMS", lab016.manifest(folder))
    verify(folder)
    print((folder/"summary.txt").read_text())
    print("Blind ballot", (folder/"report.html").as_uri())


def adjudicate(spec, records, votes):
    data = ballot(spec, records)
    check(votes["run"] == data["run"], "Wrong review run")
    marks = votes["marks"]
    axes = ("fit", "humour", "character", "timing")
    expected = {s["id"]: axes if c["group"]=="banter" else (c["group"],)
                for c in data["cards"] for s in c["sides"] if s["answer"] is not None}
    check(isinstance(marks, dict) and set(marks)==set(expected), "Review all available replies, no foreign marks")
    for key, fields in expected.items():
        grade = marks[key]
        check(isinstance(grade, dict) and set(grade)==set(fields) and all(type(v) is bool for v in grade.values()),
              "Invalid grade")
    outcomes = {}
    for profile, rows in records.items():
        m = analysis(spec, rows)
        def grade(i, arm):
            a = answer(rows[i][arm])
            return marks[token(data["run"], i, a)] if a else {}
        controls = {f'{c["persona"]}/{c["key"]}':grade(i, "control").get(c["group"], False)
                    for i, c in enumerate(spec["cases"]) if "control" in rows[i]}
        roles = {}
        for role in studio.ROLES:
            roles[role] = {}
            indices = [i for i, c in enumerate(spec["cases"]) if c["persona"]==role and c["group"]=="banter"]
            for arm in iv.ARMS:
                def yes(axis, held=False):
                    return sum(grade(i, arm).get(axis, False) for i in indices if not held or spec["cases"][i]["holdout"])
                scores = {axis:yes(axis) for axis in axes}
                held = {axis:yes(axis, True) for axis in axes}
                auto = m["roles"][role][arm]["automatic"]
                passed = (auto and all(controls.values()) and scores["fit"]>=22 and scores["character"]>=22
                          and scores["timing"]>=21 and scores["humour"]>=12 and held["character"]>=3)
                roles[role][arm] = dict(yes=scores, held_out=held, automatic=auto, targets="PASS" if passed else "FAIL")
        outcomes[profile] = dict(controls=controls, roles=roles)
    return outcomes


def show(spec, rows, arm, role):
    for i, c in enumerate(spec["cases"]):
        if role and c["persona"] != role:
            continue
        print(f'\n{c["persona"]} / {c["key"]}   {c["text"]}')
        if c["group"] != "urgent":
            for turn in c["recent"]:
                print("  Prior", turn["user"], "→", turn["assistant"])
        for profile in ir.PROFILES:
            for label, row in rows[profile][i].items():
                if arm != "all" and label not in (arm, "control"):
                    continue
                value = answer(row) or "WITHHELD  " + ", ".join(t["issue"] for t in row["takes"])
                print(f"{profile:9} {label}   {value}")


def unique(pairs):
    check(len(dict(pairs))==len(pairs), "Duplicate vote key")
    return dict(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("--both", action="store_true", required=True)
    dest = run.add_mutually_exclusive_group()
    dest.add_argument("--resume", type=Path)
    dest.add_argument("--output", type=Path)
    audit = sub.add_parser("verify")
    audit.add_argument("folder", type=Path)
    audit.add_argument("--votes", type=Path)
    display = sub.add_parser("print")
    display.add_argument("folder", type=Path)
    display.add_argument("--arm", choices=[*iv.ARMS, "all"], default="all")
    display.add_argument("--role", choices=[*studio.ROLES, "australian"])
    args = parser.parse_args()
    if args.command == "plan":
        cases = list(iv.cases())
        count = sum(len(list(iv.requests(c, lab016.MODELS["stock"]))) for c in cases)
        print(f"Frozen baseline verified. {len(cases)} cards and {count} draws per model. {2*count} total. Text only.")
        print("  ".join(f"{a} {name}" for a, name in iv.ARMS.items()))
    elif args.command == "run":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        path = (args.resume or args.output or rt.ROOT/"evidence"/("lab017-"+stamp)).expanduser().resolve()
        print("Run directory", path, flush=True)
        collect(path, bool(args.resume))
    else:
        path = args.folder.expanduser().resolve()
        spec, rows = verify(path)
        if args.command == "print":
            show(spec, rows, args.arm, args.role)
        elif args.votes:
            check(args.votes.stat().st_size < 100000, "Oversized votes")
            votes = json.loads(args.votes.read_bytes(), object_pairs_hook=unique)
            result = adjudicate(spec, rows, votes)
            print(json.dumps(result, indent=2))
            print("Votes SHA256", rt.digest(args.votes))
            if any(arms[a]["targets"] != "PASS" for p in result.values() for arms in p["roles"].values() for a in "DF"):
                sys.exit(2)
        else:
            print((path/"summary.txt").read_text())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        sys.exit(f"LAB-017 stopped. {exc}")

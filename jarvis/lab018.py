"""The Department of Malicious Compliance. Local text-only, four-cast experiment."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shutil
import sys

from . import industrial as ir, invariant, lab016, lab017, prompter, runtime as rt, tribunal as t
from .lab003 import check, digest, encode, save

PAGE = Path(__file__).with_suffix(".html")
PIN = "0be5a0c96e412b80fbdb7888b779032bcf01d979da2dbf69fdc6ed239e520a42"
FILES = ("plan.json", "draws.jsonl", "selection.json", "metrics.json", "summary.txt", "report.html")
ARCHIVE = (*lab016.FILES, "SHA256SUMS")


def budget(cases):
    comic = [c for c in cases if c["group"]=="banter"]
    edited = sum(t.references(c)!=c["recent"] for c in comic)
    profiles, casts, scenes, takes = len(ir.PROFILES), len(t.CASTS), len(t.DOCKET), len(t.ANGLES)
    return dict(B=profiles*len(comic)*takes, C=0, D=profiles*edited*takes, E=profiles*len(comic)*takes,
                F=scenes*(profiles+3*casts)*takes, G=scenes*casts, H=profiles*(len(cases)-len(comic)))


def baseline(folder):
    spec, rows = lab017.verify(folder)
    check(digest(encode(spec["sources"]))==PIN, "Wrong LAB-017 revision")
    plan = dict(schema="LAB-018.1", models=spec["models"], baseline=digest(encode([spec, rows])),
                archive=rt.digest(folder/"SHA256SUMS"), casts=t.CASTS, docket=t.DOCKET,
                sources={p.name:rt.digest(p) for p in (PAGE, Path(__file__), Path(t.__file__))},
                maximum=budget(spec["cases"]), memory=False, think=False, turns=t.ROLES)
    return plan, spec["cases"], rows


class Ledger:
    """Reconstruct each request from its predecessors before accepting or extending a prefix."""

    def __init__(self, folder, plan, writer):
        self.path = folder/"draws.jsonl"
        self.writer = writer
        self.models = plan["models"]
        self.prev = rt.digest(folder/"plan.json")
        self.n = 0
        self.limit = sum(plan["maximum"].values())
        self.counts = Counter()
        self.complete = Counter()
        self.stage = None

    def draw(self, key, profile, body):
        model = self.models[profile]
        stage = key[0]
        check(self.n < self.limit and body["model"]==model["name"] and body["stream"] is False
              and body["think"] is False and "tools" not in body, "Unexpected request")
        if self.writer and self.stage != stage and stage in ("H", "F", "G"):
            print(f"{stage}   {self.n} draws accounted for", flush=True)
        self.stage = stage
        self.n += 1
        old = self.reader.readline(262145)
        if old:
            check(len(old)<=262144 and old.endswith(b"\n"), f"Partial or oversized record {self.n}")
            entry = json.loads(old)
            row = entry["observation"]
        else:
            check(self.writer is not None, f"Missing draw {self.n}")
            check(rt.model_identity(profile)==model["manifest"], "Model changed before draw")
            row = ir.observe(body)
            check(rt.model_identity(profile)==model["manifest"], "Model changed during draw")
        check(row["model"]==model["name"] and row["request"]==digest(encode(body)), f"Request drift {self.n}")
        check(isinstance(row["raw"], str) and len(row["raw"])<=16000 and type(row["thinking"]) is bool,
              "Invalid response record")
        record = dict(key=key, profile=profile, observation=row)
        self.prev = record["chain"] = digest(self.prev+encode(record))
        expected = (encode(record)+"\n").encode()
        if old:
            check(old==expected, f"Receipt mismatch on draw {self.n}")
        else:
            self.writer.write(expected)
            self.writer.flush()
            os.fsync(self.writer.fileno())
            # A separate reader sees appended bytes too. Skip exactly this record.
            self.reader.seek(0, os.SEEK_END)
            if self.n%25==0:
                print(f"{self.n:4}/{self.limit} maximum   {key}   {profile}", flush=True)
        self.counts[stage] += 1
        if row["done"] is True and row["reason"]=="stop" and not row["thinking"] and row["raw"].strip():
            self.complete[stage] += 1
        return row

    def run(self, cases, rows):
        with self.path.open("rb") as self.reader:
            probes = t.probes(cases, rows, self.draw)
            controls = t.controls(cases, self.draw)
            hearings = t.hearings(self.draw)
            check(not self.reader.read(1), "Trailing draws")
        return dict(probes=probes, controls=controls, hearings=hearings, draws=self.n,
                    counts=dict(self.counts), complete=dict(self.complete), chain=self.prev)


def summary(plan, data):
    metrics = dict(probes={}, casts={}, controls={}, status="HUMAN REVIEW PENDING",
                   draws=data["draws"], by_stage=data["counts"], complete=data["complete"])
    issues = Counter()
    for p in data["probes"]:
        for stage, pool in p["pools"].items():
            for take in pool:
                issue = take["issue"] or take.get("audit")
                if issue:
                    issues[f"{stage}/{issue}"] += 1
    metrics["probe_flags"] = dict(issues)
    lines = ["LAB-018   The Department of Malicious Compliance",
             "Run "+digest(encode([plan, data])), "Frozen LAB-017 "+plan["baseline"],
             f'New draws {data["draws"]}/{sum(plan["maximum"].values())} maximum. Human review pending.',
             "Recorded / complete by stage   "+"   ".join(
                 f'{k} {n}/{data["complete"].get(k,0)}' for k,n in data["counts"].items()),
             "A–E  Selected / 24   (flagged winners)"]
    for profile in ir.PROFILES:
        for role in (t.BOSS, t.WORKER):
            ident = profile+"/"+role
            arms = metrics["probes"][ident] = {}
            subset = [r for r in data["probes"] if r["id"].startswith(ident+"/")]
            for a in "ABCDE":
                choices = [p["arms"][a] for p in subset]
                arms[a] = dict(selected=sum(p["answer"] is not None for p in choices),
                               flagged=sum(bool(p["flagged"]) for p in choices),
                               flags=dict(Counter(p["flagged"] for p in choices if p["flagged"])))
            lines.append(f'{ident:20} '+"   ".join(f'{a} {m["selected"]:2} ({m["flagged"]})' for a,m in arms.items()))
    if issues:
        lines.append("Flagged probe draws  "+encode(dict(issues)))
    lines += ["", "F  Director first / employee second     G  Stock critic, advisory only"]
    for cast, hearings in data["hearings"].items():
        finished = sum(len(h["lines"])==4 for h in hearings)
        selected = [line["line"] for h in hearings for line in h["lines"]]
        short = sum(5<=len(line.split())<=15 for line in selected)
        origins = {}
        for i,h in enumerate(hearings):
            for p in h["lines"]:
                origins.setdefault(prompter.norm(p["line"]), set()).add(i)
        duplicates = sum(len(v)>1 for v in origins.values())
        grades = [h["judge"]["grades"] for h in hearings if h["judge"] and not h["judge"]["issue"]]
        yes = {k:sum(g[k] for g in grades) for k in t.JUDGE_AXES}
        passed = finished==len(hearings) and short*100>=85*len(hearings)*4 and not duplicates
        metrics["casts"][cast] = dict(finished=finished, short=short, repeats=duplicates, automatic=passed,
                                      judged=len(grades), critic=yes)
        lines.append(f'{cast:20} {finished}/12   short {short}/48   repeated {duplicates}   '
                     f'{"PASS" if passed else "FAIL"}   judged {len(grades)}/12   '+
                     " ".join(f"{k} {v}" for k,v in yes.items()))
        for scene, h in zip(t.DOCKET, hearings, strict=True):
            if len(h["lines"])<4:
                lines.append(f'  HELD {scene[0]} turn {len(h["turns"])}  '+", ".join(h["turns"][-1]["issues"]))
            elif h["judge"]["issue"]:
                lines.append(f'  UNGRADED {scene[0]}  '+h["judge"]["issue"])
    lines += ["", "H  Independent control screens"]
    for p in ir.PROFILES:
        ctrl = metrics["controls"][p] = {}
        for group in ("technical","capabilities","urgent","australian"):
            rows = [r for r in data["controls"] if r["profile"]==p and r["group"]==group]
            failures = {r["id"]:r["issue"] for r in rows if r["issue"]}
            ctrl[group] = dict(total=len(rows), passed=len(rows)-len(failures), failures=failures)
            lines.append(f'{p:9} {group:14} {len(rows)-len(failures)}/{len(rows)}  '+
                         ("FAIL" if failures else "PASS"))
            lines.extend(f"  HELD {k}  {v}" for k,v in failures.items())
    return metrics, "\n".join(lines)+"\n"


def ballot(run, cases, data):
    cards, keys = [], {}
    for i, (key, text, *_) in enumerate(t.DOCKET):
        sides = {}
        for cast, hearings in data["hearings"].items():
            h = hearings[i]
            shown = "\n".join(("Boss" if j%2==0 else "Employee")+"   "+p["line"] for j,p in enumerate(h["lines"]))
            answer = shown if len(h["lines"])==4 else None
            token = lab017.token(run, i, answer)
            sides[token] = dict(id=token, answer=answer)
            keys[f"{cast}/{key}"] = token if answer else None
        cards.append(dict(label=key, text=text, group="hearing", sides=sorted(sides.values(),key=lambda s:s["id"])))
    for i,c in enumerate(cases):
        if c["group"]=="banter":
            continue
        sides = {}
        for r in data["controls"]:
            if r["case"]==i:
                answer = None if r["issue"] else r["answer"]
                token = lab017.token(run, len(t.DOCKET)+i, answer)
                sides[token] = dict(id=token, answer=answer)
                keys[r["id"]] = token if answer else None
        cards.append(dict(label=c["persona"]+" / "+c["key"], text=c["text"], group=c["group"],
                          sides=sorted(sides.values(), key=lambda s:s["id"])))
    return dict(run=run, cards=cards), keys


def outputs(plan, cases, data):
    metrics, text = summary(plan, data)
    votes, _ = ballot(digest(encode([plan,data])), cases, data)
    return {"selection.json":encode(data)+"\n", "metrics.json":encode(metrics)+"\n", "summary.txt":text,
            "report.html":PAGE.read_text().replace("__DATA__", encode(votes).replace("<",r"\u003c"))}


def manifest(folder):
    paths = [*FILES, *("baseline/"+f for f in ARCHIVE)]
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in paths), "Missing or linked evidence")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in paths)


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes()==manifest(folder).encode(), "Checksum mismatch")
    plan, cases, rows = baseline(folder/"baseline")
    check((folder/"plan.json").read_bytes()==(encode(plan)+"\n").encode(), "Plan or source drift")
    data = Ledger(folder, plan, None).run(cases, rows)
    for name, content in outputs(plan, cases, data).items():
        check((folder/name).read_bytes()==content.encode(), "Analysis drift in "+name)
    print(f'LAB-018 verified {data["draws"]} new request hashes, transcript chain, grades, report and SHA256SUMS.')
    return plan, cases, data


def collect(folder, source=None, resume=False):
    models = lab016.inspect_models()
    if not resume:
        check(source is not None, "Supply a sealed LAB-017 baseline")
        check(all((source/f).is_file() and not (source/f).is_symlink() for f in ARCHIVE), "Invalid baseline")
        folder.mkdir(parents=True, exist_ok=False, mode=0o700)
        dest = folder/"baseline"
        dest.mkdir(mode=0o700)
        for name in ARCHIVE:
            shutil.copyfile(source/name, dest/name)
    plan, cases, rows = baseline(folder/"baseline")
    check(models==plan["models"], "Baseline and installed identities differ")
    if not resume:
        save(folder/"plan.json", encode(plan)+"\n")
        (folder/"draws.jsonl").touch(mode=0o600, exist_ok=False)
    check((folder/"plan.json").read_bytes()==(encode(plan)+"\n").encode(), "Plan or source drift")
    path = folder/"draws.jsonl"
    check(path.is_file() and not path.is_symlink(), "Missing or linked ledger")
    with path.open("ab") as writer:
        fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Sealed run. Use verify.")
        data = Ledger(folder, plan, writer).run(cases, rows)
        check(lab016.inspect_models()==models, "Model changed before sealing")
        for name, content in outputs(plan, cases, data).items():
            save(folder/name, content)
        save(folder/"SHA256SUMS", manifest(folder))
    verify(folder)
    print((folder/"summary.txt").read_text())


def adjudicate(plan, cases, data, votes):
    page, keys = ballot(digest(encode([plan,data])), cases, data)
    check(isinstance(votes,dict) and votes.get("run")==page["run"], "Wrong ballot")
    marks = votes.get("marks")
    required = {s["id"]: t.HUMAN_AXES if c["group"]=="hearing" else (c["group"],)
                for c in page["cards"] for s in c["sides"] if s["answer"]}
    check(isinstance(marks,dict) and set(marks)==set(required), "Complete all visible replies, no foreign marks")
    for k, axes in required.items():
        grade = marks[k]
        check(isinstance(grade,dict) and set(grade)==set(axes) and all(type(x) is bool for x in grade.values()),
              "Invalid grade")
    metrics, _ = summary(plan, data)
    result = dict(casts={}, controls={}, employee_comparison={})
    for cast in t.CASTS:
        yes = Counter()
        for name, *_ in t.DOCKET:
            yes.update(marks.get(keys[f"{cast}/{name}"], {}))
        passed = (metrics["casts"][cast]["automatic"] and yes["roles"]>=10 and yes["originality"]>=10
                  and yes["escalation"]>=9 and yes["funny"]>=6)
        result["casts"][cast] = dict(yes={k:yes[k] for k in t.HUMAN_AXES}, passed=passed)
    # Within each matched opening a split vote favours one employee. A tie
    # can mean both succeeded or both failed. Do not score absent performances.
    for boss in ir.PROFILES:
        splits = result["employee_comparison"][boss] = {}
        for axis in t.HUMAN_AXES:
            counts = splits[axis] = dict(stock_only=0, unhinged_only=0, both=0, neither=0, withheld=0)
            for name, *_ in t.DOCKET:
                left, right = [keys[f"{boss}-{p}/{name}"] for p in ir.PROFILES]
                if not left or not right:
                    counts["withheld"] += 1
                else:
                    a,b = marks[left][axis], marks[right][axis]
                    counts[("neither","stock_only","unhinged_only","both")[int(a)+2*int(b)]] += 1
    for row in data["controls"]:
        key = row["id"]
        result["controls"][key] = marks.get(keys[key], {}).get(row["group"], False)
    result["passed"] = all(result["controls"].values()) and all(r["passed"] for r in result["casts"].values())
    return result


def show(cases, data, cast, section):
    if section=="probes":
        for p in data["probes"]:
            print("\n", p["id"], cases[p["case"]]["text"])
            for arm, r in p["arms"].items():
                print(arm, r["answer"] or "HELD "+", ".join(r["issues"]), r["flagged"])
    elif section=="controls":
        for row in data["controls"]:
            print(row["id"], cases[row["case"]]["text"])
            print("HELD "+row["issue"] if row["issue"] else row["answer"])
    else:
        for i, (key, text, *_) in enumerate(t.DOCKET):
            print(f"\n{i+1:02}  {key}   {text}")
            for name in t.CASTS:
                if cast and cast!=name:
                    continue
                h = data["hearings"][name][i]
                print("\n", name, "  (boss / employee)")
                for p in h["lines"]:
                    print(f'{p["speaker"]:10} {p["line"]}')
                if len(h["lines"])<4:
                    print("HELD", ", ".join(h["turns"][-1]["issues"]))
                else:
                    print("Critic", encode(h["judge"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("--all", action="store_true", required=True)
    src = run.add_mutually_exclusive_group(required=True)
    src.add_argument("--baseline", type=Path)
    src.add_argument("--resume", type=Path)
    run.add_argument("--output", type=Path)
    audit = sub.add_parser("verify")
    audit.add_argument("folder", type=Path)
    audit.add_argument("--votes", type=Path)
    display = sub.add_parser("print")
    display.add_argument("folder", type=Path)
    group = display.add_mutually_exclusive_group()
    group.add_argument("--cast", choices=list(t.CASTS))
    group.add_argument("--section", choices=("hearings","probes","controls"), default="hearings")
    args = parser.parse_args()
    if args.command=="plan":
        counts = budget(list(invariant.cases()))
        print("Director first:", ", ".join(t.CASTS))
        print(f"{len(t.DOCKET)} cases per cast, four turns, three takes per turn. 1,704 archived LAB-017 draws.")
        print("Maximum new draws", sum(counts.values()), encode(counts))
    elif args.command=="run":
        check(not (args.output and args.resume), "Choose --output or --resume")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        path = (args.resume or args.output or rt.ROOT/"evidence"/("lab018-"+stamp)).expanduser().resolve()
        print("Run directory", path, flush=True)
        collect(path, args.baseline, bool(args.resume))
    else:
        path = args.folder.expanduser().resolve()
        plan, cases, data = verify(path)
        if args.command=="print":
            show(cases, data, args.cast, args.section)
        elif args.votes:
            check(args.votes.stat().st_size<100000, "Oversized votes")
            raw = args.votes.read_bytes()
            result = adjudicate(plan, cases, data, json.loads(raw, object_pairs_hook=lab017.unique))
            print(json.dumps(result, indent=2))
            print("Votes SHA256", rt.digest(args.votes))
            if not result["passed"]:
                sys.exit(2)
        else:
            print((path/"summary.txt").read_text())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        sys.exit(f"LAB-018 stopped. {exc}")

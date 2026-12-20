"""LAB-020. The Department of Unnecessary Explanations. Local text-only qualification."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import shutil
import sys

from . import explanations as ex, jury019, lab016, lab017, lab018, lab019, runtime as rt, tribunal as t
from .lab003 import check, digest, encode, save

PIN = "13c035fd6e7a0a4605a154a47a18252d6caa8f4e3ece7b3d4392ac8e05544213"
PAGE = Path(__file__).with_suffix(".html")
ARCHIVE = (*lab019.FILES,"SHA256SUMS",*("jury/"+f for f in (*jury019.FILES,"SHA256SUMS")))
FILES = (*lab018.FILES,*("baseline/"+f for f in ARCHIVE))


def regular(folder,names):
    for name in names:
        path = folder/name
        check(path.is_file() and not path.is_symlink() and
              all(not p.is_symlink() for p in path.parents if p.is_relative_to(folder)),
              "Missing or linked evidence "+name)


def manifest(folder):
    regular(folder,FILES)
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in FILES)


def baseline(source,expected=None):
    regular(source,ARCHIVE)
    spec,records,page,keys = lab019.verify(source)
    check(digest(encode(spec["sources"]))==PIN,"Unexpected LAB-019 revision")
    check(expected is None or expected==page["run"],"Unexpected LAB-019 run "+page["run"])
    opinions = jury019.verify(source/"jury",page,spec["models"])
    plan = dict(schema="LAB-020.1",source=page["run"],archive=rt.digest(source/"SHA256SUMS"),
                prior_jury=rt.digest(source/"jury"/"SHA256SUMS"),models=spec["models"],
                sources={p.name:rt.digest(p) for p in (Path(__file__),PAGE,Path(ex.__file__))},
                casts=t.CASTS,arms=ex.ARMS,maximum=ex.budget(),think=False,memory=False)
    prior = {(r["cast"],r["scene"]):keys.get((r["cast"],r["scene"],"B")) for r in records["rows"]}
    return plan,records,prior,opinions


def replay(folder,context,writer=None):
    plan,old,prior,opinions = context
    check((folder/"plan.json").read_bytes()==(encode(plan)+"\n").encode(),"Plan or source drift")
    ledger = lab018.Ledger(folder,plan,writer)
    with ledger.path.open("rb") as ledger.reader:
        rows,pools = ex.perform(old,ledger.draw)
        # Card keys bind the completed actor ledger before either critic is consulted.
        actor_hash = ledger.prev
        page,keys = ex.ballot(actor_hash,rows,old["controls"])
        jury = ex.jury(page,ledger.draw)
        check(not ledger.reader.read(1),"Trailing draws")
    check(all(ledger.counts[k]<=limit for k,limit in plan["maximum"].items()),"Stage budget exceeded")
    for row in rows:
        token = prior[row["cast"],row["scene"]]
        row["prior_grades"] = {p:ratings[token] for p,ratings in opinions.items()} if token else {}
    records = dict(rows=rows,pools=pools,controls=old["controls"],jury=jury,actor_hash=actor_hash,
                   counts=dict(ledger.counts),complete=dict(ledger.complete),draws=ledger.n,chain=ledger.prev)
    page["run"] = digest(encode([plan,records]))
    return records,page,keys


def results(plan,records,page,keys):
    rows,pools = records["rows"],records["pools"]
    stats = dict(coverage=ex.coverage(rows,pools),critics={},flags={},controls={},
                 human="PENDING",draws=records["draws"],counts=records["counts"],complete=records["complete"])
    for p in pools.values():
        flags = stats["flags"].setdefault(p["beat"],Counter())
        flags.update(s["issue"] for s in p["takes"] if s["issue"])
    lines = ["LAB-020   The Department of Unnecessary Explanations","Run "+page["run"],
             "Frozen LAB-019 "+plan["source"],"Frozen jury seal "+plan["prior_jury"],
             f'{records["draws"]}/{sum(plan["maximum"].values())} maximum new requests. Owner review pending.',
             "Recorded / complete   "+"   ".join(f'{k} {records["counts"].get(k,0)}/{records["complete"].get(k,0)}'
                                                 for k in plan["maximum"]),
             "", "   ".join(f"{k} {v}" for k,v in ex.ARMS.items()),
             "Director / employee     A   B   C   D   E   F    available"]
    for cast,arms in stats["coverage"].items():
        lines.append(f"{cast:22} "+"  ".join(f'{m["available"]:2}' for m in arms.values())+
                     f'   of {arms["A"]["scheduled"]}')
    lines.append("Arm    Actor draws with dependencies    Decisions")
    for arm,m in stats["coverage"]["all"].items():
        lines.append(f'{arm}      {m["actor_draws"]:4}                            '+encode(m["reasons"]))
    lines.append("Candidate flags   "+encode(stats["flags"]))
    for profile,grades in records["jury"].items():
        valid = {k:g["grades"] for k,g in grades.items() if not g["issue"]}
        comparison = ex.compare(rows,keys,valid)
        shared = []
        for r in rows:
            old = r["prior_grades"].get(profile)
            current = valid.get(keys.get((r["cast"],r["scene"],"A")))
            if old and not old["issue"] and current:
                shared.append((old["grades"],current))
        drift = {axis:sum(a[axis]!=b[axis] for a,b in shared) for axis in t.JUDGE_AXES}
        stats["critics"][profile] = dict(comparison=comparison,valid=len(valid),invalid=len(grades)-len(valid),
                                         paired_prior=len(shared),changed=drift)
        lines += ["",f"G   {profile} advisory critic {len(valid)}/{len(grades)} valid. Funny / keep / graded"]
        for cast,result in comparison.items():
            lines.append(f"{cast:20} "+"   ".join(f'{a} {m["funny"]}/{m["keep"]}/{m["n"]}'
                                                  for a,m in result["totals"].items()))
        lines.append("Paired changes   "+encode(comparison["all"]["pairs"]))
        lines.append(f"Changed grades on {len(shared)} repeated A cuts under the new rubric   "+encode(drift))
    lines += ["", "H   Independent review of frozen controls"]
    for c in records["controls"]:
        counts = stats["controls"].setdefault(c["profile"]+"/"+c["group"],Counter())
        counts[c["issue"] or "accepted_by_screen"] += 1
    for k,v in stats["controls"].items():
        lines.append(f"{k:23} "+encode(v))
    n = sum(c["group"]=="scene" for c in page["cards"])
    lines.append(f'Ballot   {n} unique scenes, {len(page["cards"])-n} unique controls.')
    return stats,"\n".join(lines)+"\n"


def outputs(plan,records,page,keys):
    stats,summary = results(plan,records,page,keys)
    return {"selection.json":encode(records)+"\n","metrics.json":encode(stats)+"\n","summary.txt":summary,
            "report.html":PAGE.read_text().replace("__DATA__",encode(page).replace("<",r"\u003c"))}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes()==manifest(folder).encode(),"LAB-020 checksum mismatch")
    context = baseline(folder/"baseline")
    result = replay(folder,context)
    for f,content in outputs(context[0],*result).items():
        check((folder/f).read_bytes()==content.encode(),"Analysis drift in "+f)
    print(f'LAB-020 verified {result[0]["draws"]} request hashes, actor decisions, jury, ballot and SHA256SUMS.')
    return result


def collect(folder,source=None,expected=None):
    folder = folder.resolve()
    models = lab016.inspect_models()
    archive = folder/"baseline"
    path = folder/"draws.jsonl"
    if source is not None:
        source = source.resolve()
        check(not folder.is_relative_to(source),"Keep LAB-020 outside LAB-019")
        regular(source,ARCHIVE)
        folder.mkdir(parents=True,mode=0o700,exist_ok=False)
        for name in ARCHIVE:
            (archive/name).parent.mkdir(parents=True,mode=0o700,exist_ok=True)
            shutil.copyfile(source/name,archive/name)
    check(not archive.is_symlink(),"Invalid baseline")
    context = baseline(archive,expected)
    plan = context[0]
    check(plan["models"]==models,"Installed models differ from LAB-019")
    if source is not None:
        save(folder/"plan.json",encode(plan)+"\n")
        path.touch(mode=0o600,exist_ok=False)
    regular(folder,("draws.jsonl","plan.json"))
    with path.open("ab") as writer:
        fcntl.flock(writer,fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(),"Sealed run. Use verify.")
        result = replay(folder,context,writer)
        check(lab016.inspect_models()==models,"Model change before seal")
        for name,content in outputs(plan,*result).items():
            save(folder/name,content)
        save(folder/"SHA256SUMS",manifest(folder))
    verify(folder)
    print((folder/"summary.txt").read_text())


def show(records,arm,cast):
    premises = {s[0]:s[1] for s in t.DOCKET}
    for row in records["rows"]:
        if cast and cast!=row["cast"]:
            continue
        print("\n",row["cast"],row["scene"],premises[row["scene"]])
        seen = {}
        for a in (arm or ex.ARMS):
            cut = row["arms"][a]
            lines = tuple(cut["lines"])
            print(a,cut["reason"],*cut.get("flags",[]))
            if lines and lines in seen:
                print("  Same as",seen[lines])
            elif lines:
                seen[lines] = a
                for i,line in enumerate(lines):
                    print(f"  {t.ROLES[i]:10} {line}")
            elif a!="A":
                pool = records["pools"][cut["groups"][-1]]
                print("  HELD",", ".join(x["issue"] for x in pool["takes"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("--all",action="store_true",required=True)
    src = run.add_mutually_exclusive_group(required=True)
    src.add_argument("--source",type=Path)
    src.add_argument("--resume",type=Path)
    run.add_argument("--expect-run")
    run.add_argument("--output",type=Path)
    audit = sub.add_parser("verify")
    audit.add_argument("folder",type=Path)
    audit.add_argument("--votes",type=Path)
    audit.add_argument("--controls-only",action="store_true")
    display = sub.add_parser("print")
    display.add_argument("folder",type=Path)
    display.add_argument("--arm",choices=list(ex.ARMS))
    display.add_argument("--cast",choices=list(t.CASTS))
    args = parser.parse_args()
    if args.command=="plan":
        print("Director first",", ".join(t.CASTS))
        print("12 incidents each. Both local critics. Frozen LAB-019 with jury required.")
        print("Maximum new requests",sum(ex.budget().values()),encode(ex.budget()))
    elif args.command=="run":
        check(not (args.resume and args.output),"Choose --resume or --output")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        folder = (args.resume or args.output or rt.ROOT/"evidence"/("lab020-"+stamp)).expanduser().resolve()
        print("Run directory",folder,flush=True)
        collect(folder,args.source.expanduser() if args.source else None,args.expect_run)
    else:
        path = args.folder.expanduser().resolve()
        records,page,keys = verify(path)
        if args.command=="print":
            show(records,args.arm,args.cast)
        elif args.votes:
            check(args.votes.stat().st_size<200000,"Oversized ballot")
            votes = json.loads(args.votes.read_bytes(),object_pairs_hook=lab017.unique)
            print(json.dumps(ex.score(page,keys,records,votes,controls_only=args.controls_only),indent=2))
            print("Votes SHA256",rt.digest(args.votes))
        else:
            check(not args.controls_only,"Supply --votes with --controls-only")
            print((path/"summary.txt").read_text())


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,RecursionError) as exc:
        sys.exit(f"LAB-020 stopped. {exc}")

"""LAB-021. The Department of Missing Punchlines. Local text-only qualification."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import shutil
import sys

from . import lab016, lab017, lab018, lab020, punchlines as acts, runtime as rt, tribunal as t
from .lab003 import check, digest, encode, save
from .lab020 import regular

PIN = "00a140eef7b0c10a766c235f977f9f10033a8fcc03a4b2ce8392d8d9a7294c1c"
PAGE = Path(__file__).with_suffix(".html")
ARCHIVE = (*lab020.FILES,"SHA256SUMS")
FILES = (*lab018.FILES,*("baseline/"+f for f in ARCHIVE))


def manifest(folder):
    regular(folder,FILES)
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in FILES)


def baseline(source,expected=None):
    regular(source,ARCHIVE)
    records,page,_ = lab020.verify(source)
    spec = json.loads((source/"plan.json").read_bytes())
    check(digest(encode(spec["sources"]))==PIN,"Unexpected LAB-020 revision")
    check(expected is None or expected==page["run"],"Unexpected LAB-020 run "+page["run"])
    check(set(acts.FILES)=={s[0] for s in t.DOCKET},"Incomplete evidence locker")
    plan = dict(schema="LAB-021.1",source=page["run"],archive=rt.digest(source/"SHA256SUMS"),
                models=spec["models"],prior_draws=records["draws"],
                prior_replies=acts.archived_replies(records),
                sources={p.name:rt.digest(p) for p in (Path(__file__),PAGE,Path(acts.__file__))},
                casts=t.CASTS,arms=acts.ARMS,contrasts=acts.PAIRS,maximum=acts.budget(),
                evidence={k:acts.evidence(k) for k in acts.FILES},think=False,memory=False)
    return plan,records


def replay(folder,context,writer=None):
    plan,old = context
    check((folder/"plan.json").read_bytes()==(encode(plan)+"\n").encode(),"Plan or source drift")
    ledger = lab018.Ledger(folder,plan,writer)
    with ledger.path.open("rb") as ledger.reader:
        rows,pools = acts.perform(old,ledger.draw)
        check(not ledger.reader.read(1),"Trailing draws")
    check(all(n<=plan["maximum"][k] for k,n in ledger.counts.items()),"Stage budget exceeded")
    check(len(rows)==len(t.CASTS)*len(t.DOCKET) and ledger.n==sum(len(p["takes"]) for p in pools.values()),
          "Actor inventory mismatch")
    records = dict(rows=rows,pools=pools,controls=old["controls"],counts=dict(ledger.counts),
                   complete=dict(ledger.complete),draws=ledger.n,chain=ledger.prev)
    run = digest(encode([plan,records]))
    return records,*acts.ballot(run,records)


def outputs(plan,records,page,keys,aliases):
    stats = acts.metrics(records)
    stats["prior_replies"] = plan["prior_replies"]
    stats["pairs"] = {p:dict(
        missing=sum(pair==p and token=="missing" for (_,_,pair),(token,_) in keys.items()),
        identical=sum(pair==p and token=="identical" for (_,_,pair),(token,_) in keys.items()),
        comparable=sum(pair==p and order is not None for (_,_,pair),(_,order) in keys.items()))
        for p in acts.PAIRS}
    lines = ["LAB-021   The Department of Missing Punchlines","Run "+page["run"],
             "Frozen LAB-020 "+plan["source"],"Owner review pending. Availability only.",
             "LAB-020 one-word / available employee replies   "+"   ".join(
                 f'{k} {m["one_word"]}/{m["available"]}' for k,m in plan["prior_replies"].items()),
             f'{records["draws"]}/{sum(plan["maximum"].values())} maximum new actor requests.',
             "Recorded / complete   "+"   ".join(f'{k} {records["counts"].get(k,0)}/{records["complete"].get(k,0)}'
                                                 for k in plan["maximum"]),
             "", "   ".join(f"{k} {v}" for k,v in acts.ARMS.items()),
             "Director / employee     A   B   C   D   E   F    available"]
    for cast,arms in stats["coverage"].items():
        lines.append(f"{cast:22} "+"  ".join(f'{m["available"]:2}' for m in arms.values())+
                     f'   of {arms["A"]["scheduled"]}')
    for arm,m in stats["coverage"]["all"].items():
        lines.append(f'{arm}   one-word replies {m["one_word"]}   '+encode(m["decisions"]))
    lines += ["","G   Candidate screens"]
    lines.extend(f"{k:16} "+encode(v) for k,v in stats["flags"].items())
    lines += ["",f'H   {len(page["pairs"])} unique blind comparisons. No model votes.']
    lines.extend(f"{k}   "+encode(v) for k,v in stats["pairs"].items())
    held = sum(bool(c["issue"]) for c in records["controls"])
    lines += ["",f'I   {held}/{len(records["controls"])} archived holds. '
              f'{len(page["controls"])} distinct control cards, {len(aliases)} reviewable requests.']
    lines.extend(f"{k:23} "+encode(v) for k,v in stats["controls"].items())
    return {"selection.json":encode(records)+"\n","metrics.json":encode(stats)+"\n",
            "summary.txt":"\n".join(lines)+"\n",
            "report.html":PAGE.read_text().replace("__DATA__",encode(page).replace("<",r"\u003c"))}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes()==manifest(folder).encode(),"LAB-021 checksum mismatch")
    context = baseline(folder/"baseline")
    result = replay(folder,context)
    for f,content in outputs(context[0],*result).items():
        check((folder/f).read_bytes()==content.encode(),"Analysis drift in "+f)
    print(f'LAB-021 verified {result[0]["draws"]} request hashes, actor decisions, pair ballot, controls and SHA256SUMS.')
    return result


def collect(folder,source=None,expected=None):
    check(rt.ALLOW_UNHINGED,"Enable both casts with JARVIS_UNHINGED=1")
    folder = folder.resolve()
    archive = folder/"baseline"
    path = folder/"draws.jsonl"
    if source is not None:
        source = source.resolve()
        check(not folder.is_relative_to(source),"Keep LAB-021 outside LAB-020")
        regular(source,ARCHIVE)
        folder.mkdir(parents=True,mode=0o700,exist_ok=False)
        for name in ARCHIVE:
            (archive/name).parent.mkdir(parents=True,mode=0o700,exist_ok=True)
            shutil.copyfile(source/name,archive/name)
    check(not archive.is_symlink(),"Invalid baseline")
    context = baseline(archive,expected)
    plan = context[0]
    models = lab016.inspect_models()
    check(plan["models"]==models,"Installed models differ from LAB-020")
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
        for a in (arm or acts.ARMS):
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
    audit.add_argument("--section",choices=("all","pairs","controls"),default="all")
    display = sub.add_parser("print")
    display.add_argument("folder",type=Path)
    display.add_argument("--arm",choices=list(acts.ARMS))
    display.add_argument("--cast",choices=list(t.CASTS))
    args = parser.parse_args()
    if args.command=="plan":
        print("Director first",", ".join(t.CASTS))
        print("12 incidents each. Frozen LAB-020. Actors only, human head-to-head voting.")
        print("Maximum new requests",sum(acts.budget().values()),encode(acts.budget()))
    elif args.command=="run":
        check(not (args.resume and args.output),"Choose --resume or --output")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        folder = (args.resume or args.output or rt.ROOT/"evidence"/("lab021-"+stamp)).expanduser().resolve()
        print("Run directory",folder,flush=True)
        collect(folder,args.source.expanduser() if args.source else None,args.expect_run)
    else:
        path = args.folder.expanduser().resolve()
        records,page,keys,aliases = verify(path)
        if args.command=="print":
            show(records,args.arm,args.cast)
        elif args.votes:
            check(args.votes.stat().st_size<200000,"Oversized ballot")
            votes = json.loads(args.votes.read_bytes(),object_pairs_hook=lab017.unique)
            print(json.dumps(acts.score(page,keys,aliases,records,votes,args.section),indent=2))
            print("Votes SHA256",rt.digest(args.votes))
        else:
            check(args.section=="all","Supply --votes with --section")
            print((path/"summary.txt").read_text())


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,RecursionError) as exc:
        sys.exit(f"LAB-021 stopped. {exc}")

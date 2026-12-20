"""LAB-022. The Department of Unintended Consequences. Local text-only qualification."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import shutil
import sys

from . import industrial as ir, lab016, lab017, lab018, lab021, runtime as rt, tribunal as t
from . import consequences as acts, tribunal022 as jury
from .lab003 import check, digest, encode, save
from .lab020 import regular

PIN = "a0525100880ecb3fe3f557d2b5fdc9e610447832cc2c4ecd4b9a7540aa53faa9"
PAGE = lab021.PAGE
ARCHIVE = (*lab021.FILES,"SHA256SUMS")
FILES = (*lab018.FILES,*("baseline/"+f for f in ARCHIVE))


def manifest(folder):
    regular(folder,FILES)
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in FILES)


def baseline(source,expected=None):
    regular(source,ARCHIVE)
    records,page,_,_ = lab021.verify(source)
    spec = json.loads((source/"plan.json").read_bytes())
    check(digest(encode(spec["sources"]))==PIN,"Unexpected LAB-021 revision")
    check(expected is None or expected==page["run"],"Unexpected LAB-021 run "+page["run"])
    plan = dict(schema="LAB-022.1",source=page["run"],archive=rt.digest(source/"SHA256SUMS"),
                models=spec["models"],prior_draws=records["draws"],
                sources={p.name:rt.digest(p) for p in (Path(__file__),PAGE,Path(acts.__file__),Path(jury.__file__))},
                casts=t.CASTS,arms=acts.ARMS,contrasts=acts.PAIRS,maximum=acts.budget(),
                incidents=acts.SETS,critics=list(ir.PROFILES),reversed_order=True,think=False,memory=False)
    return plan,records


def replay(folder,context,writer=None):
    plan,old = context
    check((folder/"plan.json").read_bytes()==(encode(plan)+"\n").encode(),"Plan or source drift")
    ledger = lab018.Ledger(folder,plan,writer)
    with ledger.path.open("rb") as ledger.reader:
        rows,pools = acts.perform(old,ledger.draw)
        trials = jury.convene(rows,ledger.draw)
        check(not ledger.reader.read(1),"Trailing draws")
    check(all(n<=plan["maximum"][k] for k,n in ledger.counts.items()),"Stage budget exceeded")
    check(ledger.counts["H"]==4*len(trials),"Tribunal inventory mismatch")
    check(len(rows)==len(t.CASTS)*sum(map(len,acts.SETS.values())) and
          ledger.n-ledger.counts["H"]==sum(len(p["takes"]) for p in pools.values()),
          "Actor inventory mismatch")
    records = dict(rows=rows,trials=trials,pools=pools,controls=old["controls"],counts=dict(ledger.counts),
                   complete=dict(ledger.complete),draws=ledger.n,chain=ledger.prev)
    run = digest(encode([plan,records]))
    return records,*jury.ballot(run,records)


def metrics(records):
    screens,controls = {},{}
    for group,pool in records["pools"].items():
        arm,section,*_ = group.split("/")
        stats = screens.setdefault(section+"/"+arm,dict(issues=Counter(),all=Counter(),selected=Counter()))
        for i,take in enumerate(pool["takes"]):
            stats["issues"][take["issue"] or "eligible"] += 1
            for bucket in ("all","selected") if i==pool["winner"] else ("all",):
                stats[bucket]["total"] += 1
                stats[bucket].update(k for k,v in take["flags"].items() if v)
    for c in records["controls"]:
        controls.setdefault(c["profile"]+"/"+c["group"],Counter())[c["issue"] or "accepted_by_screen"] += 1
    return dict(sets=jury.tallies(records),tribunal=jury.diagnostics(records["trials"]),screens=screens,
                controls=controls,draws=records["draws"],counts=records["counts"],complete=records["complete"],
                shortlist=jury.shortlist(records["trials"]),owner="PENDING")


def outputs(plan,records,page,keys,aliases):
    stats = metrics(records)
    lines = ["LAB-022   The Department of Unintended Consequences","Run "+page["run"],
             "Frozen LAB-021 "+plan["source"],"Tribunal advisory only. Owner review pending.",
             f'{records["draws"]}/{sum(plan["maximum"].values())} maximum new requests.',
             "Recorded / complete   "+"   ".join(f'{k} {records["counts"].get(k,0)}/{records["complete"].get(k,0)}'
                                                 for k in plan["maximum"]),
             "", "   ".join(f"{k} {v}" for k,v in acts.ARMS.items())]
    for section,casts in stats["sets"].items():
        arms = "ABCDEF" if section=="familiar" else "BCDEF"
        lines += ["",section.upper()+"   Available scenes, director first",
                  "Director / employee    "+"   ".join(arms)]
        for cast,data in casts.items():
            lines.append(f"{cast:21} "+"  ".join(f'{data["coverage"][a]:2}' for a in arms)+
                         f'   of {data["scheduled"]}')
        lines.append("Consensus by cast   first wins / second wins / comparable pairs")
        for cast in t.CASTS:
            tallies = []
            for pair,votes in casts[cast]["pairs"].items():
                c = votes["consensus"]
                n = sum(c.values())-c["missing"]-c["identical"]
                tallies.append(f'{pair} {c[pair[0]]}/{c[pair[1]]}/{n}')
            lines.append(f"{cast:21} "+"   ".join(tallies))
        lines.append("Consensus by pair across all casts")
        for pair,votes in casts["all"]["pairs"].items():
            lines.append(f'{pair}   '+encode(votes["consensus"]))
    lines += ["","G   Screens by set and arm. Flags can overlap."]
    for key,m in sorted(stats["screens"].items()):
        lines.append(f'{key:12} issues {encode(m["issues"])}  selected {encode(m["selected"])}')
    lines += ["",f'H   {len(records["trials"])} unique pairs. Two critics in both orders.',
              "Unique pair verdicts   "+encode(stats["tribunal"]["decisions"])]
    for p,d in stats["tribunal"]["judges"].items():
        lines.append(f"{p:10} "+encode(d))
    lines.append(f'Optional shortlist   {len(keys)} pairs. Full cast and critic breakdown in metrics.json.')
    held = sum(bool(c["issue"]) for c in records["controls"])
    lines += ["",f'I   {held}/{len(records["controls"])} archived holds. '
              f'{len(page["controls"])} distinct control cards, {len(aliases)} reviewable requests.']
    lines.extend(f"{k:23} "+encode(v) for k,v in stats["controls"].items())
    # Reuse the verified LAB-021 offline renderer. Only the blind shortlist enters its scenes tab.
    template = (PAGE.read_text().replace("LAB-021","LAB-022").replace("Missing Punchlines","Unintended Consequences")
                .replace("Human comedy tribunal","Optional owner shortlist")
                .replace("Export before closing to keep your votes.",
                         "The automated tribunal is complete. Export before closing to keep optional owner votes."))
    return {"selection.json":encode(records)+"\n","metrics.json":encode(stats)+"\n",
            "summary.txt":"\n".join(lines)+"\n",
            "report.html":template.replace("__DATA__",encode(page).replace("<",r"\u003c"))}



def verify(folder):
    check((folder/"SHA256SUMS").read_bytes()==manifest(folder).encode(),"LAB-022 checksum mismatch")
    context = baseline(folder/"baseline")
    result = replay(folder,context)
    for f,content in outputs(context[0],*result).items():
        check((folder/f).read_bytes()==content.encode(),"Analysis drift in "+f)
    print(f'LAB-022 verified {result[0]["draws"]} request hashes, actor decisions, reversed jury, shortlist, controls and SHA256SUMS.')
    return result


def collect(folder,source=None,expected=None):
    check(rt.ALLOW_UNHINGED,"Enable both casts with JARVIS_UNHINGED=1")
    folder = folder.resolve()
    archive = folder/"baseline"
    path = folder/"draws.jsonl"
    if source is not None:
        source = source.resolve()
        check(not folder.is_relative_to(source),"Keep LAB-022 outside LAB-021")
        regular(source,ARCHIVE)
        folder.mkdir(parents=True,mode=0o700,exist_ok=False)
        for name in ARCHIVE:
            (archive/name).parent.mkdir(parents=True,mode=0o700,exist_ok=True)
            shutil.copyfile(source/name,archive/name)
    check(not archive.is_symlink(),"Invalid baseline")
    context = baseline(archive,expected)
    plan = context[0]
    models = lab016.inspect_models()
    check(plan["models"]==models,"Installed models differ from LAB-021")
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


def show(records,page,keys,args):
    if args.shortlist:
        check(not (args.arm or args.cast or args.set),"Use --shortlist alone")
        for i,card in enumerate(page["pairs"],1):
            trial = records["trials"][keys[card["id"]]]
            print(f'\n{i:02}  {trial["section"]}   {trial["prompt"]}')
            for side in ("left","right"):
                print(side.upper())
                for j,line in enumerate(trial[side]):
                    print(f"  {acts.SPEAKERS[j]:10} {line}")
            print("Advisory",trial["decision"],encode(trial["judges"]))
            for row in records["rows"]:
                for pair,match in row["matches"].items():
                    if match.get("id")==keys[card["id"]]:
                        print(row["cast"],pair,"left/right",match["order"])
        return
    for row in records["rows"]:
        if (args.cast and args.cast!=row["cast"]) or (args.set and args.set!=row["section"]):
            continue
        if args.arm and args.arm not in row["arms"]:
            continue
        print("\n",row["section"],row["cast"],row["scene"],acts.SETS[row["section"]][row["scene"]])
        for arm in acts.ARMS:
            if arm not in row["arms"] or (args.arm and arm!=args.arm):
                continue
            cut = row["arms"][arm]
            print(arm,cut["reason"])
            for i,line in enumerate(cut["lines"]):
                print(f"  {acts.SPEAKERS[i]:10} {line}")
            if not cut["lines"] and arm!="A":
                pool = records["pools"].get(cut["groups"][-1])
                if pool:
                    print("  HELD",", ".join(x["issue"] for x in pool["takes"]))
        if not args.arm:
            for pair,match in row["matches"].items():
                if match["status"]!="paired":
                    print(pair,match["status"])
                    continue
                trial = records["trials"][match["id"]]
                print(pair,"left/right",match["order"],"advisory",trial["decision"],encode(trial["judges"]))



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
    display.add_argument("--set",choices=list(acts.SETS))
    display.add_argument("--shortlist",action="store_true")
    args = parser.parse_args()
    if args.command=="plan":
        print("Director first",", ".join(t.CASTS))
        print("12 familiar + 12 unseen per cast. Frozen LAB-021. Both critics in both orders.")
        print("Maximum new requests",sum(acts.budget().values()),encode(acts.budget()))
    elif args.command=="run":
        check(not (args.resume and args.output),"Choose --resume or --output")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        folder = (args.resume or args.output or rt.ROOT/"evidence"/("lab022-"+stamp)).expanduser().resolve()
        print("Run directory",folder,flush=True)
        collect(folder,args.source.expanduser() if args.source else None,args.expect_run)
    else:
        path = args.folder.expanduser().resolve()
        records,page,keys,aliases = verify(path)
        if args.command=="print":
            show(records,page,keys,args)
        elif args.votes:
            check(args.votes.stat().st_size<200000,"Oversized ballot")
            votes = json.loads(args.votes.read_bytes(),object_pairs_hook=lab017.unique)
            print(json.dumps(jury.score(page,keys,aliases,records,votes,args.section),indent=2))
            print("Votes SHA256",rt.digest(args.votes))
        else:
            check(args.section=="all","Supply --votes with --section")
            print((path/"summary.txt").read_text())


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,RecursionError) as exc:
        sys.exit(f"LAB-022 stopped. {exc}")

"""The Department of Diminishing Returns. Replay all four casts from sealed LAB-018 evidence."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

from . import jury019, lab017, lab018, returns as cuts, runtime as rt, tribunal as t
from .lab003 import check, digest, encode, save

PAGE = Path(__file__).with_suffix(".html")
PIN = "0ca66ee8912411baa5cabf0497730d1cb55ec7272690374af6e2565fc21bb16f"
ARCHIVE = (*lab018.FILES, "SHA256SUMS", *("baseline/"+f for f in lab018.ARCHIVE))
FILES = ("plan.json", "selection.json", "metrics.json", "summary.txt", "report.html",
         *("archive/"+f for f in ARCHIVE))


def manifest(folder):
    check(all((folder/f).is_file() and not (folder/f).is_symlink() for f in FILES),
          "Missing or linked result")
    return "".join(f"{rt.digest(folder/f)}  {f}\n" for f in FILES)


def analyze(source, expected=None):
    old, cases, data = lab018.verify(source)
    check(digest(encode(old["sources"]))==PIN, "Wrong LAB-018 revision")
    identity = digest(encode([old,data]))
    check(expected is None or expected==identity, "Unexpected LAB-018 run "+identity)
    plan = dict(schema="LAB-019.1", source=identity, baseline=old["baseline"], models=old["models"],
                archive=rt.digest(source/"SHA256SUMS"), archived_draws=data["draws"],
                candidates=data["counts"].get("F",0), new_draws=0, arms=cuts.ARMS, casts=t.CASTS,
                sources={p.name:rt.digest(p) for p in (Path(__file__),PAGE,Path(cuts.__file__),
                                                      Path(jury019.__file__))})
    records = cuts.analyze(cases, data)
    page, keys = cuts.ballot(digest(encode([plan,records])), records)
    return plan, records, page, keys


def summary(plan, records, page, stats):
    scenes = sum(c["group"]=="scene" for c in page["cards"])
    lines = ["LAB-019   The Department of Diminishing Returns", "Run "+page["run"],
             "Frozen LAB-018 "+plan["source"], "Nested LAB-017 "+plan["baseline"],
             f'{plan["archived_draws"]} archived LAB-018 requests including {plan["candidates"]} actor takes.',
             "Zero new requests. Human review pending. Figures measure availability only.",
             "", "A historical, B two, C three, D four, E adaptive, F consequence",
             "Director / employee    "+"   ".join(cuts.ARMS)+"    (available hearings)"]
    for cast, arms in stats["arms"].items():
        lines.append(f'{cast:21} '+"  ".join(f'{m["available"]:2}' for m in arms.values())+
                     f'   of {arms["A"]["scheduled"]}')
    lines += ["", "Arm   Unique takes inspected   Short / lines   Flagged cuts   Decisions"]
    for a,m in stats["arms"]["all"].items():
        lines.append(f'{a:5} {m["draws"]:5}                  {m["short"]:3}/{m["lines"]:<3}         '
                     f'{m["flagged"]:2}             '+encode(m["decisions"]))
    lines += ["", "Turn   Pools   New effect signals   Candidate flags"]
    for turn,m in stats["pools"].items():
        lines.append(f'{turn:6} {m["pools"]:4}    {m["effects"]:4}                 '+encode(m["issues"]))
        if m["held"]:
            lines.append(f'       {m["held"]} fully screened pools   '+encode(m["held_issues"]))
    valid = [r["critic"]["grades"] for r in records["rows"] if r["critic"] and not r["critic"]["issue"]]
    lines += ["", f"G   Archived Stock critic on {len(valid)} full hearings   "+
              encode({k:sum(g[k] for g in valid) for k in t.JUDGE_AXES}),
              f"Ballot   {scenes} unique cuts and {len(page['cards'])-scenes} unique control answers.",
              f"Optional independent jury would request {2*scenes} ratings.",
              "", "H   LAB-018 screens pending independent review"]
    for name,m in stats["controls"].items():
        lines.append(f'{name:24} {m["held"]}/{m["total"]} held')
    return "\n".join(lines)+"\n"


def outputs(plan, records, page, keys):
    stats = cuts.metrics(records)
    return {"plan.json":encode(plan)+"\n", "selection.json":encode(records)+"\n",
            "metrics.json":encode(stats)+"\n", "summary.txt":summary(plan,records,page,stats),
            "report.html":PAGE.read_text().replace("__DATA__",encode(page).replace("<",r"\u003c"))}


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes()==manifest(folder).encode(), "LAB-019 checksum mismatch")
    result = analyze(folder/"archive")
    for name,text in outputs(*result).items():
        check((folder/name).read_bytes()==text.encode(), "Analysis drift in "+name)
    print("Verified LAB-019 archive, cut provenance, decisions, ballot and SHA256SUMS.")
    return result


def collect(folder, source, expected=None):
    source, folder = source.resolve(), folder.resolve()
    check(not folder.is_relative_to(source), "Choose output outside LAB-018")
    check(not (source/"baseline").is_symlink() and
          all((source/f).is_file() and not (source/f).is_symlink() for f in ARCHIVE),
          "Supply a sealed LAB-018 directory including baseline/")
    # Only allowlisted evidence crosses the boundary. Verify the exact copy we analyse.
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    archive = folder/"archive"
    (archive/"baseline").mkdir(parents=True, mode=0o700)
    for f in ARCHIVE:
        shutil.copyfile(source/f, archive/f)
    result = analyze(archive, expected)
    for name,text in outputs(*result).items():
        save(folder/name, text)
    save(folder/"SHA256SUMS", manifest(folder))
    verify(folder)
    print((folder/"summary.txt").read_text())


def show(records, cast, arm):
    premises = {s[0]:s[1] for s in t.DOCKET}
    for r in records["rows"]:
        if cast and r["cast"]!=cast:
            continue
        print("\n", r["cast"], r["scene"], premises[r["scene"]])
        for a in (arm or "EF"):
            choice = r["arms"][a]
            print(a, choice["reason"], *choice["flags"])
            for i,(line,n) in enumerate(zip(choice["lines"],choice["takes"],strict=True)):
                print(f"  {t.ROLES[i]:10} take {n+1}   {line}")
            if choice["reason"] in ("archive_held","held","screened","unavailable"):
                print("  Final pool", [s["issue"] for s in r["audit"][choice["inspected"]-1]])


def show_jury(records, keys, grades):
    for profile, opinions in grades.items():
        print(f"\n{profile} critic   roles/originality/escalation of graded cuts")
        comparison = cuts.jury_comparison(records, keys, opinions)
        for cast, counts in comparison.items():
            print(f"{cast:20}", "   ".join(
                f'{a} {g["roles"]}/{g["originality"]}/{g["escalation"]} of {g["n"]}'
                for a,g in counts["available"].items()))
        print("Matched changes across all casts", encode(
            comparison["all"]["marginal"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("--all", action="store_true", required=True)
    run.add_argument("--source", type=Path, required=True)
    run.add_argument("--expect-run")
    run.add_argument("--output", type=Path)
    audit = sub.add_parser("verify")
    audit.add_argument("folder",type=Path)
    audit.add_argument("--votes",type=Path)
    audit.add_argument("--jury",action="store_true")
    display = sub.add_parser("print")
    display.add_argument("folder",type=Path)
    display.add_argument("--cast",choices=list(t.CASTS))
    display.add_argument("--arm",choices=list(cuts.ARMS))
    jury = sub.add_parser("jury")
    jury.add_argument("folder",type=Path)
    jury.add_argument("--both",action="store_true",required=True)
    jury.add_argument("--resume",action="store_true")
    args = parser.parse_args()
    if args.command=="plan":
        print("Director first", ", ".join(t.CASTS))
        print("48 hearings, 44 controls, zero inference. Separate optional local jury.")
        return
    if args.command=="run":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        path = (args.output or rt.ROOT/"evidence"/("lab019-"+stamp)).expanduser().resolve()
        print("Run directory", path, flush=True)
        collect(path, args.source.expanduser(), args.expect_run)
        return
    path = args.folder.expanduser().resolve()
    plan, records, page, keys = verify(path)
    if args.command=="print":
        show(records, args.cast, args.arm)
    elif args.command=="jury":
        grades = jury019.collect(path/"jury", page, plan["models"], args.resume)
        show_jury(records, keys, grades)
    else:
        grades = jury019.verify(path/"jury", page, plan["models"]) if args.jury else None
        if args.votes:
            check(args.votes.stat().st_size<200000, "Oversized votes")
            raw = args.votes.read_text(encoding="utf-8")
            result = cuts.score(page, keys, records, json.loads(raw,object_pairs_hook=lab017.unique), grades)
            print(json.dumps(result, indent=2))
            print("Votes SHA256", rt.digest(args.votes))
        else:
            print((path/"summary.txt").read_text())
            if grades:
                show_jury(records, keys, grades)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, RecursionError) as exc:
        sys.exit(f"LAB-019 stopped. {exc}")

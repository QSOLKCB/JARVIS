"""LAB-007. Regroup the same recorded takes, then run the frozen LAB-006 editor twice."""
from collections import Counter, defaultdict

from . import originality, sermon, variety
from .lab003 import check, digest, encode

DEADPAN = (sermon.MINIMAL + " Understate the most absurd consequence as if it were a minor inconvenience. "
           "Keep a straight face and leave the scale of the problem for the listener to infer.")
OTHER = ("bureaucrat", "accountant", "contrarian")
SYSTEMS = {"deadpan": DEADPAN, **{a: originality.SYSTEMS[a] for a in OTHER}}
ARCHIVE = {"broadcaster": originality.SYSTEMS["broadcaster"], **{a: SYSTEMS[a] for a in OTHER}}
PHRASES = ("waste of time", "invented the wheel")
SIDES = ("solo", "room")


def trigrams(text):
    words = text.split()
    return {" ".join(t) for t in zip(words, words[1:], words[2:])}


def arrange(spec, rows, systems):
    """Make two partitions of a 4×4 block. A bad take excludes the block on both sides."""
    writers = list(systems)
    check(len(writers) == variety.WIDTH and all(spec["systems"].get(w) == systems[w] for w in writers),
          "Missing or altered writing direction")
    index = {(r["model"], r["case"], r["temp"], r["seed"], r["arm"]): r for r in rows}
    order = list(variety.order(spec))
    check(len(index) == len(rows) == len(spec["models"])*len(order)*4*len(spec["systems"]),
          "Incomplete or duplicate records")
    solo, room, source = [], [], {}
    for model in sorted(spec["models"]):
        for block, (case, temp, seeds) in enumerate(order):
            grid = [[index[model, case, temp, seed, w] for seed in seeds] for w in writers]
            invalid = {(i, j): issue for i, line in enumerate(grid) for j, row in enumerate(line)
                       if (issue := variety.candidate(row, spec["prompts"][case])["issue"])}
            for lane, writer in enumerate(writers):
                for j, seed in enumerate(seeds):
                    # Across four blocks each lane gets each writer in each tie-break position.
                    i = (lane+j+block) % 4
                    source[model, writer, case, temp, seed] = writers[i]
                    for dest, k in ((solo, lane), (room, i)):
                        row = grid[k][j]
                        issue = invalid.get((k, j), "incomplete block") if invalid else ""
                        dest.append(dict(row, arm=writer, issue=issue))
    return solo, room, source


def annotate(pool, source):
    for take in pool["takes"]:
        key = (pool["model"], pool["arm"], pool["case"], pool["temp"], take["seed"])
        take["writer"] = source[key] if source is not None else pool["arm"]
    if pool["pick"] is None:
        return
    texts = [t["normal"] for t in pool["takes"]]
    pool["shared"] = sorted(set.intersection(*(trigrams(s) for s in texts)))
    pool["openings"] = len({t["opening"] for t in pool["takes"]})


def describe(pairs, writers):
    valid = [p for p in pairs if p["solo"]["pick"] is not None]
    out = dict(valid=len(valid), excluded=len(pairs)-len(valid), changed=sum(p["changed"] for p in valid))
    for side in SIDES:
        pools = [p[side] for p in valid]
        picks = [pool["takes"][pool["pick"]] for pool in pools]
        # Independent lanes can still converge on the same line within a block.
        blocks = defaultdict(list)
        for pool, take in zip(pools, picks, strict=True):
            block = (pool["model"], pool["case"], pool["temp"], pool["takes"][0]["seed"])
            blocks[block].append(take["normal"])
        complete = [lines for lines in blocks.values() if len(lines) == 4]
        stats = variety.describe(pools)["editor"]
        stats.update(blocks=len(complete), collisions=sum(len(set(b)) < 4 for b in complete),
                     uniform=sum(p["distinct"] == 1 for p in pools),
                     four_starts=sum(p["openings"] == 4 for p in pools),
                     shared=sum(bool(p["shared"]) for p in pools),
                     top_shared=Counter(s for p in pools for s in p["shared"]).most_common(5),
                     tied=sum(p["tied"] for p in pools),
                     writers={w: sum(t["writer"] == w for t in picks) for w in writers})
        stats["phrases"] = {s: dict(selected=sum(s in trigrams(t["normal"]) for t in picks),
                                    locked=sum(s in p["shared"] for p in pools)) for s in PHRASES}
        out[side] = stats
    return out


def analyse(spec, rows, systems):
    solo, room, source = arrange(spec, rows, systems)
    plan = dict(spec, systems=systems)
    sides = [variety.analyse(plan, group)["pools"] for group in (solo, room)]
    pairs, cells = [], defaultdict(list)
    for a, b in zip(*sides, strict=True):
        check(a["id"] == b["id"] and (a["pick"] is None) == (b["pick"] is None), "Unmatched pools")
        annotate(a, None)
        annotate(b, source)
        changed = a["pick"] is not None and a["takes"][a["pick"]]["text"] != b["takes"][b["pick"]]["text"]
        pair = dict(id=digest(encode(["lab007", a["id"]])), model=a["model"], case=a["case"],
                    arm=a["arm"], temp=a["temp"], changed=changed, solo=a, room=b)
        pairs.append(pair)
        for key in (a["model"], a["model"]+"/"+a["arm"], "setup/"+a["case"]):
            cells[key].append(pair)
    return dict(pools=pairs, all=describe(pairs, systems),
                cells={k: describe(v, systems) for k, v in cells.items()})

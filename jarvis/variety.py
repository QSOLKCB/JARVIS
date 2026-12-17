"""A deterministic, causal editor for four independent LAB-005 style takes."""
from collections import Counter, defaultdict
from itertools import product
import re
from statistics import median

from . import originality, redundancy, sermon
from .lab003 import check, digest, encode

WIDTH = 4
WINDOW = 8
FILLERS = {"mate", "well", "look", "ah", "oi", "yeah", "nah", "so", "now", "right"}
EXPLAINS = re.compile(r"\b(?:the (?:joke|irony|punchline) (?:is|here)|in other words|"
                      r"(?:that's|this is|it's) (?:funny|ironic) because|let me explain|"
                      r"the humour (?:comes|lies)|which means|this highlights)\b")
CANNED = re.compile(r"\b(?:as an ai|how can i (?:assist|help)|i'm here to help|"
                    r"g'day mate|fair dinkum|crikey|strewth|shrimp on the barbie)\b")


def order(spec):
    """Use the same ordering for every model and arm, independent of text and collection order."""
    seeds = spec["seeds"]
    check(4 <= len(seeds) <= 32 and len(seeds) % WIDTH == 0 and len(set(seeds)) == len(seeds),
          "Use 4 to 32 distinct seeds in multiples of four")
    cells = list(product(spec["prompts"], spec["temperatures"], range(0, len(seeds), WIDTH)))
    for case, temp, start in sorted(cells, key=lambda cell: digest(encode(["order", cell]))):
        group = seeds[start:start+WIDTH]
        yield case, temp, sorted(group, key=lambda s: digest(encode(["first", case, temp, s])))


def candidate(row, prompt):
    r = originality.enrich(row, prompt)
    line = dict(seed=r["seed"], raw=r["answer"], text=r["clean"], issue=r["issue"])
    if line["issue"] or not r["length"]:
        line["issue"] = line["issue"] or "no words"
        return line
    words = r["normal"].split()
    i = 0
    while i < len(words) and words[i] in FILLERS:
        i += 1
    first = words[i:i+2] or words[:2]
    you = first[0] in redundancy.YOU
    line.update(normal=r["normal"], words=len(words), opening=" ".join(first),
                family="you" if you else first[0], mate=words[0] == "mate",
                cues=sum(r["anchors"]), one_line=r["flags"]["one_line"],
                restates=r["flags"]["restates"], label=r["flags"]["label"],
                explains=bool(EXPLAINS.search(r["normal"])),
                canned=bool(CANNED.search(r["normal"])) or words.count("mate") > 1 or i >= 3,
                mild=bool(r["mild"]), strong=bool(r["strong"]))
    return line


def score(line, history, previous=None):
    """History contains only earlier picks from this model and direction."""
    def matches(key):
        return sum(line[key] == h[key] for h in history)

    grams = sermon.phrases(line["normal"].split())
    overlap = any(grams & sermon.phrases(h["normal"].split()) for h in history)
    n = line["words"]
    return dict(premise=3*line["cues"], restatement=-4*line["restates"],
                brevity=(3 if 3 <= n <= 12 else 1 if n <= 15 else -min(6, n-15)),
                lines=-4*("\n" in line["text"] or "\r" in line["text"]),
                explanation=-8*line["explains"], delivery=-5*line["canned"]-2*line["label"],
                opening=-min(6, 2*matches("opening")+matches("family")),
                vocative=-min(4, sum(h["mate"] for h in history)) if line["mate"] else 0,
                reuse=-16 if matches("normal") else -10 if previous is not None else -5 if overlap else 0)


def describe(pools):
    valid = [p for p in pools if p["pick"] is not None]
    result = dict(valid=len(valid), excluded=len(pools)-len(valid),
                  changed=sum(p["changed"] for p in valid),
                  uniform=sum(p["distinct"] == 1 for p in valid),
                  tied=sum(p["tied"] for p in valid))
    for key in ("first", "editor"):
        lines = [p["takes"][0 if key == "first" else p["pick"]] for p in valid]
        counts = {k: sum(bool(r[k]) for r in lines)
                  for k in ("mate", "one_line", "explains", "restates", "mild", "strong", "canned")}
        counts.update(you=sum(r["family"] == "you" for r in lines),
                      both=sum(r["cues"] == 2 for r in lines),
                      distinct=len({r["normal"] for r in lines}),
                      median_words=median(r["words"] for r in lines) if lines else None,
                      openings=Counter(r["opening"] for r in lines).most_common(5),
                      repeats=sum(p[key+"_repeat"] for p in valid),
                      familiar=sum(p[key+"_opening"] for p in valid))
        result[key] = counts
    return result


def analyse(spec, rows):
    index = {(r["model"], r["arm"], r["case"], r["temp"], r["seed"]): r for r in rows}
    sequence = list(order(spec))
    check(len(index) == len(rows) == WIDTH*len(sequence)*len(spec["models"])*len(spec["systems"]),
          "Missing, duplicate or extra candidate")
    pools, cells = [], defaultdict(list)
    for model, arm in product(sorted(spec["models"]), sorted(spec["systems"])):
        last_pick = {}
        history = {"first": [], "editor": []}
        for case, temp, seeds in sequence:
            takes = [candidate(index[model, arm, case, temp, s], spec["prompts"][case]) for s in seeds]
            ident = digest(encode([model, arm, case, temp, seeds]))
            pool = dict(id=ident, model=model, arm=arm, case=case, temp=temp, takes=takes,
                        history=[i for i, _ in history["editor"]], pick=None, changed=False)
            pools.append(pool)
            cells[model].append(pool)
            cells[model+"/"+arm].append(pool)
            if any(t["issue"] for t in takes):
                continue
            prior = [h for _, h in history["editor"]]
            for t in takes:
                t["previous"] = last_pick.get(t["normal"])
                t["points"] = score(t, prior, t["previous"])
                t["total"] = sum(t["points"].values())
            pick = max(range(WIDTH), key=lambda i: takes[i]["total"])
            best = takes[pick]
            last_pick[best["normal"]] = len(pools)-1
            pool.update(pick=pick, changed=best["text"] != takes[0]["text"],
                        distinct=len({t["normal"] for t in takes}),
                        tied=sum(t["total"] == best["total"] for t in takes) > 1)
            for key, line in (("first", takes[0]), ("editor", best)):
                for flag, field in (("repeat", "normal"), ("opening", "opening")):
                    pool[key+"_"+flag] = any(h[field] == line[field] for _, h in history[key])
                history[key] = (history[key]+[(len(pools)-1, line)])[-WINDOW:]
    return dict(pools=pools, cells={k: describe(v) for k, v in cells.items()}, all=describe(pools))

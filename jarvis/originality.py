"""Fixed LAB-005 writing directions and descriptive text measures. No inference."""
from collections import Counter, defaultdict
from math import comb
import re
from statistics import median

from . import redundancy, sermon
from .lab003 import check, digest, encode

DIRECTIONS = {
    "broadcaster": "Report the absurd situation as a momentous news event with complete seriousness.",
    "bureaucrat": "Invent one absurd administrative consequence that follows from this particular situation.",
    "accountant": "Expose the absurdity by reckoning the cost or return. Use only quantities the speaker gives you. "
                  "If figures are missing, make the trade-off clear without inventing any.",
    "engineer": "Take the technical premise to its logical extreme and reveal one specific consequence.",
    "contrarian": "Reverse the relationship between the intended benefit and what actually happened.",
    "minimalist": "Find the fewest words that still make this particular absurdity land. Aim for eight or fewer.",
}
CHOICE = ("Silently choose the most fitting device for this premise. Report it as serious news, invent an "
          "administrative consequence, reckon the cost using only given facts, extrapolate technically, "
          "reverse the intended benefit, or use extreme brevity. Deliver only the line.")
SYSTEMS = {"control": sermon.EXAMPLE_SYSTEM,
           **{name: sermon.MINIMAL+" "+text for name, text in DIRECTIONS.items()},
           "ministry": sermon.MINIMAL+" "+CHOICE}

# Match the actual role leaks in LAB-004. Do not erase an inline mention of the name.
LABEL = re.compile(r"^[^\S\n]*(?:\*\*)?(?:JARVIS|JARVS)(?:\*\*)?[ \t]*:(?:\*\*)?[ \t]*", re.I | re.M)
EXAMPLE_STARTS = {tuple(sermon.words(reply)[:2]) for _, reply in sermon.EXAMPLES}
FUNCTION = set(("a an the i me my we our you your he she it its they their that this these those "
                "at in on to by for from of up with as out into if and or but so just no not never "
                "do did does don't didn't is isn't are was were be been have has had will can would "
                "i'm i've it's we're that's there's you'll you've you're you'd").split())
FLAGS = ("label", "leading", "raw_you", "you", "your", "demo_start", "example_overlap", "restates",
         "both", "one_line", "mild", "strong", "cross_text", "cross_end", "cross_frame")


def clean(text):
    return LABEL.sub("", text.strip()).strip()


def issue(row):
    return row["issue"] or ("" if clean(row["answer"]) else "label only")


def enrich(row, setup):
    """Keep evidence verbatim. Only the analysis view has the labels removed."""
    raw = row["answer"].strip()
    line = clean(raw)
    result = dict(row, clean=line, issue=issue(row), key=digest(encode([row["case"], line])))
    if result["issue"]:
        return result
    features = sermon.features(dict(case=row["case"], answer=line))
    tokens = features["normal"].split()
    start = tokens[:1]
    grams = sermon.phrases(tokens)
    # A shallow function-word shape, not a parser. Ignore completely masked or short frames.
    shape = [t if t in FUNCTION else "_" for t in tokens[:4]]
    flags = sermon.flags(dict(features, answer=line))
    flags.update(label=bool(LABEL.search(raw)), leading=bool(LABEL.match(raw)),
                 raw_you=next(iter(sermon.words(raw)), "") in redundancy.YOU,
                 you=bool(start and start[0] in redundancy.YOU), your=start == ["your"],
                 demo_start=tuple(tokens[:2]) in EXAMPLE_STARTS,
                 restates=bool(grams & sermon.phrases(sermon.words(setup))))
    result.update(features, flags=flags, opening=" ".join(tokens[:2]) if len(tokens) >= 2 else "",
                  shape=" ".join(shape) if len(shape) == 4 and shape.count("_") < 4 else "")
    return result


def mark_reuse(rows):
    """Only other premises in the same model and writing condition qualify."""
    for field, flag in (("normal", "cross_text"), ("ending", "cross_end"), ("shape", "cross_frame")):
        cases = defaultdict(set)
        for r in rows:
            if not r["issue"] and r[field]:
                cases[r[field]].add(r["case"])
        for r in rows:
            if not r["issue"]:
                r["flags"][flag] = len(cases[r[field]]) > 1


def diversity(counts):
    """Expected proportion of distinct types in a draw of 42 tokens without replacement."""
    n = sum(counts.values())
    if n < 42:
        return None
    total = comb(n, 42)
    return round(sum(total-comb(n-k, 42) for k in counts.values()) / (42*total), 5)


def describe(rows):
    valid = [r for r in rows if not r["issue"]]
    words = Counter(w for r in valid for w in r["normal"].split())
    stats = {flag: sum(r["flags"][flag] for r in valid) for flag in FLAGS}
    for key in ("opening", "shape", "ending"):
        counts = Counter(r[key] for r in valid if r[key])
        stats[key+"s"] = counts.most_common(5)
        stats[key+"_repeat"] = sum(n for n in counts.values() if n > 1)
    stats.update(valid=len(valid), excluded=len(rows)-len(valid), tokens=sum(words.values()),
                 vocabulary=len(words), hd_d=diversity(words),
                 median_words=median(r["length"] for r in valid) if valid else None,
                 distinct=len({r["normal"] for r in valid if r["normal"]}),
                 label_only=sum(r["issue"] == "label only" for r in rows))
    return stats


def compare(left, right):
    def index(rows):
        out = {(r["case"], r["seed"], r["temp"]): r for r in rows}
        check(len(out) == len(rows), "Duplicate comparison key")
        return out

    a, b = index(left), index(right)
    check(a.keys() == b.keys(), "Mismatched comparison schedules")
    pairs = [(x, b[k]) for k, x in a.items() if not (x["issue"] or b[k]["issue"])]
    stats = dict(matched=len(pairs), excluded=len(a)-len(pairs),
                 identical=sum(x["clean"] == y["clean"] for x, y in pairs))
    for flag in FLAGS:
        changes = [int(y["flags"][flag])-int(x["flags"][flag]) for x, y in pairs]
        stats[flag] = dict(lost=changes.count(-1), gained=changes.count(1),
                           delta_pp=round(100*sum(changes)/len(pairs), 2) if pairs else None)
    return stats


def analyse(spec, rows):
    groups = {m+"/"+a: [] for m in sorted(spec["models"]) for a in SYSTEMS}
    enriched = []
    for row in rows:
        item = enrich(row, spec["prompts"][row["case"]])
        enriched.append(item)
        groups[row["model"]+"/"+row["arm"]].append(item)
    for group in groups.values():
        mark_reuse(group)
    pairs = [(m+"/control", m+"/"+a) for m in sorted(spec["models"]) for a in SYSTEMS if a != "control"]
    if "trial14" in spec["models"]:
        pairs.extend(("stock/"+a, "trial14/"+a) for a in SYSTEMS)
    result = {}
    for case in ["all", *sorted(spec["prompts"])]:
        cells = {k: [r for r in v if case == "all" or r["case"] == case] for k, v in groups.items()}
        result[case] = dict(cells={k: describe(v) for k, v in cells.items()},
                            contrasts={a+" → "+b: compare(cells[a], cells[b]) for a, b in pairs},
                            temperatures={k: {str(t): describe([r for r in v if r["temp"] == t])
                                              for t in spec["temperatures"]} for k, v in cells.items()})
    return enriched, result

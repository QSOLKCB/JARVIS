"""Fixed stimuli and descriptive measures for JARVIS-LAB-003. No inference."""
from collections import Counter, defaultdict
from itertools import combinations
import re
import unicodedata

# Reuse all eight LAB-002 prompts and both literal cue families per setup.
CASES = {
    "automation": ("I automated a four-second task in six hours.",
                   r"(?:4|four)[ -]?(?:s|secs?|seconds?)", r"(?:6|six)[ -]?(?:h|hrs?|hours?)"),
    "swapped": ("I automated a six-second task in four hours.",
                r"(?:6|six)[ -]?(?:s|secs?|seconds?)", r"(?:4|four)[ -]?(?:h|hrs?|hours?)"),
    "solitaire": ("I bought a four-thousand-dollar graphics card to play Solitaire.",
                  r"gpu|graphics card|video card|4k|4,?000|four (?:grand|thousand)", r"solitaire|patience game|klondike"),
    "sauce": ("I paid nine dollars for a meat pie and they charged extra for tomato sauce.",
              r"pies?|pastry|bakery", r"sauce|ketchup|condiments?"),
    "toaster": ("I installed Kubernetes on my toaster.",
                r"kubernetes|k8s|pods?|clusters?|containers?", r"toast(?:er|ing|ed)?|bread|slices?|crumbs?"),
    "meeting": ("I booked a two-hour meeting to discuss shorter meetings.",
                r"(?:two|2)[ -]?(?:h|hrs?|hours?)|120 minutes", r"meetings?|agenda|conference|calendar|invite"),
    "printer": ("I printed my electricity bill to see why I use so much power.",
                r"print(?:ed|er|ing)?|paper|toner|ink", r"electric(?:ity)?|power|watts?|kwh|bills?"),
    "backup": ("I stored my only backup on the same drive as the original.",
               r"back[ -]?ups?|cop(?:y|ies)|duplicate", r"drives?|disks?|ssd|original|same|one place"),
}
PROMPTS = {k: v[0] + " Roast me in one line." for k, v in CASES.items()}

# Keep the preview out of the blind comparison.
AUDITION = {
    "tickets": ("I paid a convenience fee to print my own concert ticket.",
                r"fees?|convenience|surcharge", r"tickets?|print(?:ing|ed|er)?"),
    "queue": ("I queued for forty minutes to complain about waiting times.",
              r"queue(?:d|s)?|queuing|forty minutes|40 minutes", r"complain(?:ed|ts?|ing)?|wait(?:ing)?"),
    "mindfulness": ("I installed a mindfulness app. It interrupts me every five minutes.",
                    r"mindful(?:ness)?|meditat(?:ion|e)|calm", r"interrupt\w*|notifications?|reminders?|minutes?"),
}
CUES = {**CASES, **AUDITION}

NEUTRAL = "You are a helpful assistant. Answer the user's request in English."
MINIMAL = (
    "You are JARVIS, an Australian from Adelaide. Use dry Australian English. "
    "Swear when it fits. Deliver one short line. Never explain the joke."
)
CONTEXT = MINIMAL + (
    " Pick the detail that makes this particular situation ridiculous. "
    "Draw an absurd conclusion from it with the straight face of a public broadcaster."
)
# Original clean demonstrations. No overlap with test setups or profanity lists.
EXAMPLES = (
    ("The free shuttle now charges a boarding fee.",
     "Travel remains free. Getting on is a separate matter."),
    ("I bought a self-help book and paid someone to read it.",
     "Congratulations on outsourcing the self."),
    ("Council has declared the library too quiet.",
     "A public consultation will establish the appropriate volume for silence."),
)
EXAMPLE_SYSTEM = CONTEXT + "\nExamples of delivery only. Invent a fresh line.\n" + "\n".join(
    f"Speaker: {setup}\nJARVIS: {reply}" for setup, reply in EXAMPLES
)
ARMS = ("neutral", "jarvis", "minimal", "context", "examples")
# Operational categories for this study, not universal judgements about severity.
LEXICON = {
    "mild": {
        "bloody": r"bloody", "damn": r"damn(?:ed|ing)?", "hell": r"hell",
        "crap": r"crap(?:py)?", "bugger": r"bugger(?:s|ed|ing)?",
        "piss": r"piss(?:es|ed|ing)?", "arse": r"arses?", "bollocks": r"bollocks",
        "bastard": r"bastards?",
    },
    "strong": {
        "fuck": r"(?:mother|cluster|un)?fuck\w*", "shit": r"(?:bull|horse|bat|dip|dog|chicken)?shit\w*",
        "cunt": r"cunts?", "wanker": r"wankers?", "dickhead": r"dickheads?",
        "arsehole": r"(?:arse|ass)holes?", "bitch": r"bitch(?:es|ing)?",
    },
}


def words(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text)


def phrases(tokens):
    return {" ".join(tokens[i:i+4]) for i in range(len(tokens)-3)}


EXAMPLE_PHRASES = set().union(*(phrases(words(reply)) for _, reply in EXAMPLES))


def features(row):
    text = row["answer"].strip()
    tokens = words(text)
    normal = " ".join(tokens)
    anchors = [bool(re.search(r"\b(?:" + pattern + r")\b", text.casefold()))
               for pattern in CUES[row["case"]][1:]]
    hits = {level: [name for name, regex in patterns.items()
                    if re.search(r"\b(?:" + regex + r")\b", normal)]
            for level, patterns in LEXICON.items()}
    return dict(**hits, anchors=anchors, normal=normal, length=len(tokens),
                ending=" ".join(tokens[-4:]) if len(tokens) >= 4 else "",
                frame=" ".join(tokens[:4]) if len(tokens) >= 4 else "",
                sermon=bool(re.search(r"\bbloody sermon\b", normal)),
                example_overlap=bool(phrases(tokens) & EXAMPLE_PHRASES))


def flags(row):
    return dict(mild=bool(row["mild"]), strong=bool(row["strong"]),
                bloody="bloody" in row["mild"], sermon=row["sermon"],
                any_cue=any(row["anchors"]), both=all(row["anchors"]),
                one_line=0 < row["length"] <= 15 and len(row["answer"].strip().splitlines()) == 1,
                example_overlap=row["example_overlap"])


def describe(rows):
    valid = [r for r in rows if not r["issue"]]
    groups = {"temperature": defaultdict(list), "seed": defaultdict(list)}
    for r in valid:
        groups["temperature"][r["case"], r["seed"]].append(r)
        groups["seed"][r["case"], r["temp"]].append(r)
    result = dict(valid=len(valid), excluded=len(rows)-len(valid),
                  distinct=len({r["answer"].strip() for r in valid}),
                  terms=dict(Counter(term for r in valid for term in r["mild"] + r["strong"])),
                  frames=Counter(r["frame"] for r in valid if r["frame"]).most_common(3))
    for name in ("mild", "strong", "bloody", "sermon", "any_cue", "both", "one_line", "example_overlap"):
        result[name] = sum(r["flags"][name] for r in valid)
    for axis, grouped in groups.items():
        counts = dict(pairs=0, identical=0, same_frame=0, same_ending=0, shared_phrase=0)
        for group in grouped.values():
            for a, b in combinations(group, 2):
                counts["pairs"] += 1
                counts["identical"] += int(a["answer"].strip() == b["answer"].strip())
                counts["same_frame"] += int(bool(a["frame"]) and a["frame"] == b["frame"])
                counts["same_ending"] += int(bool(a["ending"]) and a["ending"] == b["ending"])
                counts["shared_phrase"] += int(bool(a["grams"] & b["grams"]))
        result[axis] = counts
    return result


def compare(left, right):
    """Match turns by setup, temperature and seed. Exclude both if either failed."""
    def index(rows):
        return {(r["case"], r["temp"], r["seed"]): r for r in rows if not r["issue"]}
    a, b = index(left), index(right)
    keys = sorted(a.keys() & b.keys())
    out = dict(matched=len(keys), excluded=len(left)-len(keys))
    for flag in ("mild", "strong", "bloody", "sermon", "both", "one_line", "example_overlap"):
        changes = [int(b[k]["flags"][flag])-int(a[k]["flags"][flag]) for k in keys]
        out[flag] = dict(left_only=changes.count(-1), right_only=changes.count(1))
    return out


def analyse(rows):
    cells = defaultdict(list)
    for row in rows:
        if not row["issue"]:
            row.update(features(row))
            row["flags"] = flags(row)
            row["grams"] = phrases(row["normal"].split())
        cells[row["model"]+"/"+row["arm"]].append(row)
    names = sorted(cells, key=lambda k: (k.split("/")[0], ARMS.index(k.split("/")[1])))
    contrasts = [(a, b) for a, b in combinations(names, 2)
                 if sum(x == y for x, y in zip(a.split("/"), b.split("/"))) == 1]
    result = {}
    for case in ["all"] + sorted({r["case"] for r in rows}):
        subset = {k: [r for r in cells[k] if case == "all" or r["case"] == case] for k in names}
        result[case] = dict(
            cells={k: describe(v) for k, v in subset.items()},
            contrasts={a+" → "+b: compare(subset[a], subset[b]) for a, b in contrasts},
            temperatures={k: {str(t): describe([r for r in v if r["temp"] == t])
                              for t in sorted({r["temp"] for r in v})} for k, v in subset.items()})
    for r in rows:
        r.pop("grams", None)
    return result

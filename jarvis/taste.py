"""LAB-015. Owner ballots, fixed pools and balanced critic comparisons."""
from collections import Counter, defaultdict
from itertools import combinations
import math
from pathlib import Path
from statistics import mean

from . import charm, encore, joke, naturalisation as au, runtime as rt, timing
from .lab003 import check, digest, encode

TEST = rt.ROOT/"labs/taste/exam.txt"
PAGE = Path(__file__).with_name("lab015.html")
JUDGES = ("frozen", "critic")
MODES = ("pair", "four")
PASS = "pass"


def card(key, turns, texts):
    options = [dict(id=digest(encode([key, text])), text=text) for text in dict.fromkeys(texts)]
    return dict(id=key, turns=turns, options=sorted(options, key=lambda o: o["id"]))


def ballot(data):
    deck = []
    for c in data["deck"]:
        if c["suite"] in encore.COMEDY:
            # Use only the four writer draws. Omit the old choices and model names.
            texts = [o["answer"] for o in c["options"] if any(a.startswith("draw") for a in o["arms"])]
            if len(texts) >= 2:
                deck.append(card(digest("taste/"+c["id"]), c["turns"], texts))
    check(deck, "No usable LAB-014 comedy draws")
    return dict(kind="training", run=digest(encode(["LAB-015", data["run"], deck])), deck=deck)


def validate_votes(data, saved):
    check(isinstance(saved, dict) and set(saved) == {"run", "kind", "votes"}
          and saved["run"] == data["run"] and saved["kind"] == data["kind"]
          and isinstance(saved["votes"], dict), "Wrong ballot or run")
    valid = {c["id"]: [PASS]+[o["id"] for o in c["options"]] for c in data["deck"]}
    for key, vote in saved["votes"].items():
        check(key in valid and vote in valid[key], "Unknown card or answer")
    return saved["votes"]


def rotations(order):
    return [order[i:]+order[:i] for i in range(len(order))]


def lessons(data, saved):
    check(data["kind"] == "training", "Exam choices cannot train the critic")
    votes = validate_votes(data, saved)
    examples = []
    for c in data["deck"]:
        choice = votes.get(c["id"])
        if choice in (None, PASS):
            continue
        opts = c["options"]
        winner = next(i for i, o in enumerate(opts) if o["id"] == choice)
        groups = [[winner, j] for j in range(len(opts)) if j != winner]
        if len(opts) == 4:
            groups.append(list(range(4)))
        for group in groups:
            for order in rotations(group):
                replies = [dict(answer=o["text"]) for o in opts]
                messages = encore.ballot(c, replies, order)
                examples.append(dict(card=c["id"], messages=messages, size=len(order),
                                     answer=encore.LABELS[order.index(winner)]))
    check(examples, "Pick at least one favourite. Passes and blank cards teach no preference.")
    return examples


def jobs():
    # Keep the held-out conversations separate from known prompts and teaching material.
    old = encore.cases()+joke.cases()+timing.cases()+charm.training()+au.curriculum()[0]
    old += timing.curriculum()["direct"]+joke.curriculum()["lessons"]+encore.curriculum()["discovery"]
    seen = {charm.norm(t) for c in old for t in c["turns"][::2]}
    seen.update(charm.norm(row[0]) for row in timing.lines(encore.KEEP))
    rows = timing.lines(TEST)
    check(len(rows) == 24, "Expected 24 unseen scenes")
    result = []
    for n, turns in enumerate(rows, 1):
        check(len(turns) == (1 if n <= 12 else 3) and all(map(au.plain, turns)), "Malformed test case")
        for t in turns[::2]:
            key = charm.norm(t)
            check(key not in seen, f"Repeated or prior prompt in case {n}")
            seen.add(key)
        seeds = [int(digest(encode(["taste", n, j]))[:8], 16) for j in range(8)]
        result.append(dict(case=f"taste-{n:02}", turns=turns, seeds=seeds, limit=128))
    check(len({s for job in result for s in job["seeds"]}) == 192, "Repeated seed")
    return result


def validate_pool(job, row):
    check(set(row) == {"job", "replies"} and encode(row["job"]) == encode(job)
          and isinstance(row["replies"], list) and len(row["replies"]) == 8, "Wrong writer pool")
    return all([encore.complete(r, job["limit"]) for r in row["replies"]])


def slots(row):
    texts = [r["answer"] for r in row["replies"]]
    unique = {texts.index(t) for t in texts}
    return sorted(unique, key=lambda i: digest(encode([row["job"], texts[i]])))


def blocks(n, mode):
    """For eight entries each pair meets in three of 14 four-way blocks."""
    if mode == "pair":
        return list(combinations(range(n), 2))
    if n < 8:
        return list(combinations(range(n), 4))
    # Affine planes in F_2^3. Each distinct pair lies in exactly three planes.
    return [tuple(i for i in range(8) if (i & mask).bit_count() % 2 == parity)
            for mask in range(1, 8) for parity in (0, 1)]


def orders(row, mode):
    indices = slots(row)
    return [order for group in blocks(len(indices), mode)
            for order in rotations([indices[i] for i in group])]


def rank(row, mode, scores):
    schedule = orders(row, mode)
    check(isinstance(scores, list) and len(scores) == len(schedule), "Missing or extra scores")
    if not schedule:
        return None
    margins, labels, wins = defaultdict(list), defaultdict(list), Counter()
    for order, values in zip(schedule, scores, strict=True):
        check(isinstance(values, list) and len(values) == len(order) and all(
            type(x) in (int, float) and math.isfinite(x) and -1e6 <= x <= 0 for x in values),
            "Invalid label log probabilities")
        best = max(values)
        tied = [i for i, v in enumerate(values) if best-v < 1e-6]
        wins[encore.LABELS[tied[0]] if len(tied) == 1 else "tie"] += 1
        for i, (j, v) in enumerate(zip(order, values)):
            # Log margin against the mean of the other labels on this ballot.
            delta = v-mean(values[:i]+values[i+1:])
            margins[j].append(delta)
            labels[encore.LABELS[i]].append(delta)
    raw = {j: mean(v) for j, v in margins.items()}
    lengths = {j: len(row["replies"][j]["answer"].split()) for j in raw}
    centre = mean(lengths.values())
    dx = {j: x-centre for j, x in lengths.items()}
    variance = sum(x*x for x in dx.values())
    slope = sum(dx[j]*raw[j] for j in raw)/variance if variance else 0.
    # Only subtract positive within-pool length association. Retain both rankings.
    adjusted = {j: v-max(0., slope)*dx[j] for j, v in raw.items()}

    def winners(values):
        return sorted(j for j, v in values.items() if max(values.values())-v < 1e-6)
    return dict(raw=winners(raw), adjusted=winners(adjusted), slope=slope, wins=dict(wins),
                positions={k: mean(v) for k, v in labels.items()},
                margins=[dict(slot=j, raw=raw[j], adjusted=adjusted[j]) for j in sorted(raw)])


def usable(row):
    return validate_pool(row["job"], row) and len(slots(row)) >= 4


def validate_scores(row, judge, record):
    check(set(record) == {"judge", "pool", *MODES} and record["judge"] == judge
          and record["pool"] == digest(encode(row)), "Critic/pool mismatch")
    return {mode: rank(row, mode, record[mode]) for mode in MODES}


def analyse(plan, pools, records):
    run = digest(encode([plan, pools, records]))
    deck, excluded, audit = [], [], []
    stream = iter(records)
    for job, row in zip(jobs(), pools, strict=True):
        ok = validate_pool(job, row)
        if not ok or len(slots(row)) < 4:
            excluded.append(dict(case=job["case"], reason="incomplete" if not ok else "under four distinct"))
            continue
        texts = [r["answer"] for r in row["replies"]]
        c = card(digest(encode([run, job["case"]])), job["turns"], texts)
        ids = {o["text"]: o["id"] for o in c["options"]}
        draw = [ids[t] for t in texts]
        sizes = [len(t.split()) for t in texts]
        picks = dict(first=draw[:1], random=draw, shortest=[d for d, s in zip(draw, sizes) if s == min(sizes)])
        for judge in JUDGES:
            record = next(stream, None)
            check(record is not None, "Missing critic record")
            for mode, detail in validate_scores(row, judge, record).items():
                name = judge+"-"+mode
                audit.append(dict(case=job["case"], method=name, **detail))
                for version in ("raw", "adjusted"):
                    picks[name+"-"+version] = [draw[i] for i in detail[version]]
        deck.append(dict(c, case=job["case"], picks=picks))
    check(len(records) == len(JUDGES)*len(deck), "Extra critic records")
    return dict(kind="exam", run=run, deck=sorted(deck, key=lambda c: c["id"]), excluded=excluded, audit=audit)


def results(data, saved):
    check(data["kind"] == "exam", "Expected exam ratings")
    votes = validate_votes(data, saved)
    stats, comparisons = defaultdict(Counter), defaultdict(Counter)
    for c in data["deck"]:
        marks = votes.get(c["id"])
        sizes = {o["id"]: len(o["text"].split()) for o in c["options"]}
        credits = {}
        for arm, choices in c["picks"].items():
            stats[arm].update(pools=1, words=mean(sizes[k] for k in choices),
                              longest=mean(sizes[k] == max(sizes.values()) for k in choices))
            if marks not in (None, PASS):
                credits[arm] = choices.count(marks)/len(choices)
                stats[arm].update(rated=1, hits=credits[arm])
        # Each prompt contributes once, regardless of the number of rotations.
        for name, credit in credits.items():
            if not name.startswith("critic-"):
                continue
            frozen = name.replace("critic-", "frozen-")
            delta = credit-credits[frozen]
            result = "better" if delta > 0 else "worse" if delta < 0 else "equal"
            comparisons[name][result] += 1
            comparisons[name]["net_hits"] += delta
    methods = {k: dict(rated=v["rated"], hits=v["hits"], pools=v["pools"],
                       mean_words=v["words"]/v["pools"], longest_share=v["longest"]/v["pools"])
               for k, v in stats.items()}
    return dict(methods=methods, versus_frozen=dict(comparisons), passed=list(votes.values()).count(PASS),
                missing=len(data["deck"])-len(votes), excluded=len(data["excluded"]))

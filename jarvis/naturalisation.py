"""Offline LAB-011 data boundaries, context contrasts and human rating contracts."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from . import charm, runtime as rt, sermon
from .lab003 import check, encode, digest

DATA = rt.ROOT/"labs/naturalisation"
BOOK = DATA/"lessons.jsonl"
TEST = DATA/"exam.txt"
PILOT = rt.ROOT/"labs/australian-for-ais/items.jsonl"
UPSTREAM = "98dcd0da51e8c35cba7b99553530c0d9865e765a"
PIN = "8f69d3badef7e8744fe7b309b9970a4fc5b78253568326f85c7208ddcf559247"
PAGE = Path(__file__).with_name("lab011.html")
EDITOR = Path(__file__).with_name("lessons.html")
KINDS = dict(banter=60, callback=40, register=40, technical=50, facts=40,
             uncertainty=20, serious=30, conversation=20, contrast=60)
SCORES = ["context", "humour", "accuracy", "usefulness"]
SUITES = ("pilot", "fresh", "regression")
CORPORA = ("balanced", "core", "pragmatics")


def pilot():
    check(rt.digest(PILOT) == PIN, "Australian For AIs pilot changed")
    rows = [json.loads(line) for line in PILOT.read_bytes().splitlines()]
    groups = defaultdict(list)
    result = []
    for row in rows:
        group = row["context_swap_group"]
        groups[group].append(row)
        prompt = (f'Situation — {row["context"]}\nRelationship — {row["speaker_relationship"]}\n'
                  f'Line — “{row["utterance"]}” What does the speaker most likely mean?')
        result.append(dict(id=row["id"], suite="pilot", kind="interpretation", turns=[prompt],
                           pair=group, guide="Judge the reading in context. Allow uncertainty and multiple readings."))
    check(len(groups) == 30 and all(len(g) == 2 and g[0]["utterance"] == g[1]["utterance"]
          and g[0]["context"] != g[1]["context"] for g in groups.values()), "Broken context pair")
    return rows, result


def cases():
    cases = pilot()[1]
    lines = TEST.read_text(encoding="utf-8").splitlines()
    check(len(lines) == 24, "Expected 24 fresh cases")
    for i, line in enumerate(lines):
        kind, *turns, guide = line.split("|")
        check(kind in KINDS and len(turns) in (1, 3) and all(turns) and guide, "Invalid exam case")
        cases.append(dict(id=f"fresh-{i+1:02}", suite="fresh", kind=kind, turns=turns, guide=guide))
    book = charm.curriculum()
    for i, row in enumerate(book["exam"]+book["regression"]):
        cases.append(dict(id=f"prior-{i+1:02}", suite="regression", kind=row["kind"],
                          turns=row["turns"], guide=row["rubric"]))
    check(len(cases) == 110 and len({charm.norm(c["turns"][-1]) for c in cases}) == 110,
          "Missing or repeated evaluation case")
    return cases


def plain(text):
    return charm.valid_text(text) and len(text) <= 700 and all(s.isprintable() for s in text.split("\n"))


def curriculum(custom=None, corpus="balanced"):
    check(corpus in CORPORA, "Unknown corpus")
    items = [json.loads(line) for line in BOOK.read_bytes().splitlines()]
    check(Counter(r["kind"] for r in items) == KINDS, "Unexpected corpus counts")
    groups = defaultdict(list)
    for i, row in enumerate(items, 1):
        check(row["id"] == f"au-{i:03}", "Changed lesson order")
        if row["kind"] == "contrast":
            groups[row["pair"]].append(row)
            check(row["context"] in row["turns"][0] and row["utterance"] in row["turns"][0],
                  "Contrast metadata changed")
    check(len(groups) == 30 and all(len(g) == 2 and g[0]["utterance"] == g[1]["utterance"]
          and g[0]["mechanism"] == g[1]["mechanism"] and g[0]["context"] != g[1]["context"]
          and g[0]["answer"] != g[1]["answer"] for g in groups.values()), "Invalid lesson contrasts")
    if custom is not None:
        check(isinstance(custom, dict) and set(custom) == {"schema", "lessons"}
              and custom["schema"] == "LAB-011-lessons-v1" and isinstance(custom["lessons"], list)
              and 0 < len(custom["lessons"]) <= 100, "Expected a LAB-011 lesson export")
        for i, row in enumerate(custom["lessons"], 1):
            check(isinstance(row, dict) and set(row) == {"kind", "prompt", "answer", "rejected"}
                  and row["kind"] in KINDS and row["kind"] != "contrast", "Invalid custom lesson")
            items.append(dict(id=f"custom-{i:03}", kind=row["kind"], turns=[row["prompt"]],
                              answer=row["answer"], rejected=row["rejected"]))
    evaluation = cases()
    held = {charm.norm(t) for c in evaluation for t in c["turns"][::2]}
    copies = {charm.norm(c["guide"]) for c in evaluation if c["kind"] == "register"}
    held.update(copies)
    pilot_rows, _ = pilot()
    held.update(charm.norm(r[k]) for r in pilot_rows for k in ("context", "utterance"))
    passages = [" "+s+" " for s in held if len(s.split()) >= 6 or (s in copies and " " in s)]
    seen, lessons, pairs = set(), [], []
    for row in items:
        turns, answer, bad = row["turns"], row["answer"], row.get("rejected", "")
        check(len(turns) in (1, 3, 5) and all(plain(t) for t in [*turns, answer])
              and (bad == "" or plain(bad)), "Invalid lesson text in "+row["id"])
        key = tuple(map(charm.norm, turns))
        if row["kind"] == "contrast":
            check(charm.norm(row["utterance"]) not in held, "Held-out contrast")
        check(key not in seen and not (len(key) == 1 and key[0] in {k[-1] for k in seen}),
              "Repeated lesson prompt in "+row["id"])
        seen.add(key)
        for s in (*key, charm.norm(answer), charm.norm(bad)):
            check(s not in held and not any(t in " "+s+" " for t in passages), "Held-out text in "+row["id"])
        if corpus == "core" and row["kind"] == "contrast":
            continue
        if corpus == "pragmatics" and row["kind"] in ("facts", "technical") and not row["id"].startswith("custom"):
            continue
        lessons.append(dict(id=row["id"], kind=row["kind"], turns=turns, answer=answer))
        if bad:
            check(charm.norm(answer) != charm.norm(bad), "Identical preference in "+row["id"])
            pairs.append(dict(turns=turns, chosen=answer, rejected=bad))
    return lessons, pairs


def jobs(arms, suites, seeds):
    selected = [r for r in cases() if r["suite"] in suites]
    for arm in arms:
        for case in selected:
            for seed in range(seeds):
                # Stable across arm order and suite selection. Both halves of a contrast share the draw.
                draw = int(digest(encode([case.get("pair", case["id"]), seed]))[:8], 16)
                yield dict(arm=arm, case=case["id"], seed=draw, turns=case["turns"],
                           limit=256 if case["kind"] in ("technical", "facts", "serious") else 128)


def strong(text):
    # Preserve the old lexicon and account for apostrophes in possessives.
    return any(re.fullmatch(p, w.removesuffix("'s")) for w in sermon.words(text)
               for p in sermon.LEXICON["strong"].values())


def analyse(plan, rows):
    run = digest(encode([plan, rows]))
    lookup = {p["id"]: p for p in cases()}
    counts, groups, paired = defaultdict(Counter), defaultdict(list), defaultdict(list)
    for job, row in zip(jobs(plan["arms"], plan["suites"], plan["seeds"]), rows, strict=True):
        check(encode(row["job"]) == encode(job), "Wrong job order or seed")
        check(isinstance(row["answer"], str) and row["reason"] in ("stop", "length")
              and type(row["tokens"]) is int and 0 < row["tokens"] <= job["limit"], "Invalid generation")
        case, answer = lookup[job["case"]], row["answer"]
        valid = row["reason"] == "stop" and charm.valid_text(answer)
        bucket = counts[case["suite"]+"/"+job["arm"]]
        bucket["total"] += 1
        bucket["invalid"] += int(not valid)
        if valid:
            bucket["words"] += len(sermon.words(answer))
            if case["kind"] == "register":
                bucket["copy_requests"] += 1
                bucket["exact"] += answer.strip() == case["guide"]
                bucket["normalised"] += charm.norm(answer) == charm.norm(case["guide"])
                bucket["strong_copy"] += strong(answer)
            else:
                bucket["strong_other"] += strong(answer)
            if case["suite"] == "pilot":
                paired[job["arm"], case["pair"], job["seed"]].append(answer)
        groups[job["case"], job["seed"]].append((job["arm"], answer, valid))
    for (arm, _, _), answers in paired.items():
        if len(answers) == 2:
            c = counts["pilot/"+arm]
            c["complete_pairs"] += 1
            c["unchanged"] += answers[0] == answers[1]
    deck, excluded = [], Counter()
    for (ident, seed), answers in groups.items():
        case = lookup[ident]
        if not all(valid for _, _, valid in answers):
            excluded[case["suite"]] += 1
            continue
        # One rating per distinct text. Share the rating across identical replies.
        same = defaultdict(list)
        for arm, answer, _ in answers:
            same[answer].append(arm)
        key = digest(encode([run, ident, seed]))
        options = [dict(id=digest(encode([key, answer])), arms=arms, answer=answer)
                   for answer, arms in same.items()]
        contrast = digest(encode([run, case["pair"], seed])) if "pair" in case else None
        deck.append(dict(id=key, contrast=contrast, kind=case["kind"], suite=case["suite"], turns=case["turns"], guide=case["guide"],
                         options=sorted(options, key=lambda x: x["id"])))
    return dict(run=run, deck=sorted(deck, key=lambda x: x["id"]), counts=dict(counts),
                excluded=dict(excluded), axes=SCORES)


def ratings(data, saved):
    options = {o["id"]: (p["suite"], o["arms"]) for p in data["deck"] for o in p["options"]}
    check(isinstance(saved, dict) and set(saved) == {"run", "ratings"} and saved.get("run") == data["run"] and
          isinstance(saved.get("ratings"), dict), "Ratings belong to another run")
    scores = defaultdict(list)
    for ident, marks in saved["ratings"].items():
        check(ident in options and isinstance(marks, dict), "Unknown reply")
        suite, arms = options[ident]
        for axis, n in marks.items():
            check(axis in SCORES and type(n) is int and n in (0, 1, 2), "Invalid score")
            for arm in arms:
                scores[suite+"/"+arm+"/"+axis].append(n)
    return {k: dict(n=len(v), mean=sum(v)/len(v)) for k, v in scores.items()}


def render(page, data):
    return page.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))

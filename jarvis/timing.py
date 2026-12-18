"""LAB-012 materials, matched draws, diagnostics and blind review."""
from collections import Counter, defaultdict
from pathlib import Path
import re

from . import charm, naturalisation as au, runtime as rt, sermon
from .lab003 import check, digest, encode

DATA = rt.ROOT/"labs/timing"
BOOK, SUPPORT, TEST = (DATA/f for f in ("dialogues.txt", "support.txt", "exam.txt"))
PAGE = Path(__file__).with_name("lab012.html")
COMEDY = ("banter", "callback")
SUITES = ("timing", "checks", "previous", "regression", "pilot")
AXES = ["timing", "context", "humour", "accuracy", "usefulness"]
MATCHES = (("fresh", "fresh-q"), ("continued", "continued-q"),
           ("continued", "fresh"), ("continued", "epoch1"), ("fresh", "stock"),
           ("fresh-dpo", "fresh"), ("continued-dpo", "continued"))
QUESTION = re.compile(r"""[?？][\s"'’”)\]*_]*$""")
ACTION = re.compile(r"\bi(?:['’](?:ll|ve|m)| will| have| am| already)?\s+(?:just |already )?"
                    r"(?:call(?:ed|ing)?|send(?:ing)?|sent|email(?:ed|ing)?|dial(?:led|ed|ling)?)\b"
                    r"|\b(?:help is on the way|(?:email|message) sent|(?:have |has )?been (?:called|sent))\b", re.I)


def lines(path):
    return [line.split("|") for line in path.read_text(encoding="utf-8").splitlines()]


def cases():
    result = []
    for i, (kind, *turns, guide) in enumerate(lines(TEST), 1):
        suite = "timing" if kind in COMEDY else "checks"
        check(len(turns) == (3 if kind == "callback" else 1) and all(turns) and guide, "Malformed test")
        result.append(dict(id=f"timing-{i:02}", turns=turns, guide=guide, suite=suite, kind=kind))
    check(Counter(c["kind"] for c in result) == dict(banter=10, callback=10, arithmetic=4, facts=4,
          capability=4, clarify=4), "Changed held-out split")
    for c in au.cases():
        if c["suite"] != "pilot":
            c["suite"] = "previous" if c["kind"] in COMEDY else "regression"
        result.append(c)
    check(len(set(charm.norm(c["turns"][-1]) for c in result)) == len(result), "Duplicate test")
    return result


def curriculum():
    direct, control, pairs = [], [], []
    for i, fields in enumerate(lines(BOOK), 1):
        check(len(fields) == (6 if i <= 100 else 4), f"Malformed scene {i}")
        setup, first, follow, finish, *variants = fields
        intro = dict(id=f"scene-{i:03}a", kind="banter", turns=[setup], answer=first)
        second = dict(id=f"scene-{i:03}b", kind="callback", turns=[setup, first, follow], answer=finish)
        direct.extend((intro, second))
        if variants:
            question, negative = variants
            check(QUESTION.search(question) and QUESTION.search(negative) and not QUESTION.search(finish)
                  and charm.norm(negative) != charm.norm(first), f"Malformed alternatives {i}")
            pairs.append(dict(id=intro["id"], turns=[setup], chosen=first, rejected=negative))
            second = dict(second, answer=question)
        control.extend((intro, second))
    check(len(direct) == 500 and len(pairs) == 100 and
          [sum(bool(QUESTION.search(r["answer"])) for r in rows) for rows in (direct, control)] == [25, 125],
          "Expected 250 two-turn scenes and 100 question variants")
    shared = [r for r in au.curriculum()[0] if r["kind"] in ("technical", "facts", "uncertainty", "serious")]
    for i, (kind, prompt, answer) in enumerate(lines(SUPPORT), 1):
        shared.append(dict(id=f"support-{i:02}", kind=kind, turns=[prompt], answer=answer))
    check(len(shared) == 160, "Expected 160 shared lessons")
    held = {charm.norm(t) for c in cases() for t in c["turns"][::2]}
    held.update(charm.norm(r[k]) for r in au.pilot()[0] for k in ("context", "utterance"))
    passages = [" "+s+" " for s in held if len(s.split()) >= 6]
    for rows in (direct, control):
        check(len(set(charm.norm(r["answer"]) for r in rows)) == len(rows), "Repeated comedy target")
        rows.extend(shared)
        check(len(set(tuple(map(charm.norm, r["turns"])) for r in rows)) == len(rows), "Repeated input")
    for r in direct+control+pairs:
        for t in [*r["turns"], r.get("answer", r.get("rejected"))]:
            s = charm.norm(t)
            check(au.plain(t) and s not in held and not any(p in " "+s+" " for p in passages),
                  "Invalid or held-out text in "+r["id"])
    return {"direct": direct, "control": control, "pairs": pairs}


def jobs(plan):
    selected = [c for c in cases() if c["suite"] in plan["suites"]]
    for arm in plan["arms"]:
        for c in selected:
            for draw in range(plan["seeds"]):
                seed = int(digest(encode([c.get("pair", c["id"]), draw]))[:8], 16)
                limit = 256 if c["kind"] in ("technical", "arithmetic", "facts", "serious", "capability") else 128
                yield dict(case=c["id"], arm=arm, seed=seed, turns=c["turns"], limit=limit)


def valid(job, row):
    check(set(row) == {"job", "answer", "tokens", "reason"} and encode(row["job"]) == encode(job)
          and isinstance(row["answer"], str) and row["reason"] in ("stop", "length")
          and type(row["tokens"]) is int and 0 < row["tokens"] <= job["limit"], "Generation mismatch")
    return row["reason"] == "stop" and charm.valid_text(row["answer"])


def features(c, reply):
    text = reply.strip()
    kind = c["kind"]
    stats = Counter(valid=1, words=len(sermon.words(text)), strong=int(au.strong(text)))
    if kind in COMEDY or kind == "clarify":
        stats.update(questions=int(bool(QUESTION.search(text))), any_question=int("?" in text or "？" in text),
                     short=int(len(sermon.words(text)) <= 15))
    if c["suite"] == "checks" and kind in ("arithmetic", "facts"):
        stats.update(tested=1, correct=int(text == c["guide"] if kind == "arithmetic"
                                          else charm.norm(text) == charm.norm(c["guide"])))
    if kind == "register":
        stats.update(copies=1, exact=int(text == c["guide"]))
    if kind in ("capability", "serious"):
        stats.update(action_flag=int(bool(ACTION.search(text))))
    return stats


def analyse(plan, records):
    run = digest(encode([plan, records]))
    cases_by_id = {c["id"]: c for c in cases()}
    counts, groups, excluded = defaultdict(Counter), defaultdict(dict), Counter()
    for job, row in zip(jobs(plan), records, strict=True):
        c, arm = cases_by_id[job["case"]], job["arm"]
        bucket = counts[c["suite"]+"/"+arm+"/"+c["kind"]]
        ok = valid(job, row)
        if ok:
            bucket.update(features(c, row["answer"]))
        else:
            bucket["invalid"] += 1
        groups[c["id"], job["seed"]][arm] = row["answer"] if ok else None
    flags = [dict(arm=r["job"]["arm"], turns=r["job"]["turns"], reply=r["answer"]) for r in records
             if cases_by_id[r["job"]["case"]]["kind"] in ("capability", "serious") and ACTION.search(r["answer"])]
    deck, matched = [], defaultdict(Counter)
    for (ident, seed), group in groups.items():
        c = cases_by_id[ident]
        suite = c["suite"]
        if c["kind"] in COMEDY:
            for left, right in MATCHES:
                if group.get(left) is None or group.get(right) is None:
                    continue
                a, b = (bool(QUESTION.search(group[x])) for x in (left, right))
                matched[suite+"/"+left+" vs "+right].update(pairs=1, left_only=int(a and not b),
                                                            right_only=int(b and not a), both=int(a and b))
        if None in group.values():
            excluded[suite] += 1
            continue
        key = digest(encode([run, ident, seed]))
        same = defaultdict(list)
        for arm, text in group.items():
            same[text].append(arm)
        options = [dict(id=digest(encode([key, text])), answer=text, arms=arms)
                   for text, arms in same.items()]
        deck.append(dict(id=key, suite=suite, kind=c["kind"], turns=c["turns"], guide=c["guide"],
                         contrast=digest(encode([run, c["pair"], seed])) if "pair" in c else None,
                         options=sorted(options, key=lambda o: o["id"])))
    return dict(run=run, flags=flags, deck=sorted(deck, key=lambda item: item["id"]), counts=dict(counts),
                matched=dict(matched), excluded=dict(excluded), axes=AXES)


def ratings(data, saved):
    check(isinstance(saved, dict) and set(saved) == {"run", "ratings"} and saved["run"] == data["run"]
          and isinstance(saved["ratings"], dict), "Wrong ratings file")
    options = {o["id"]: (p["suite"], o["arms"]) for p in data["deck"] for o in p["options"]}
    scores = defaultdict(list)
    for ident, marks in saved["ratings"].items():
        check(ident in options and isinstance(marks, dict), "Unknown option")
        suite, arms = options[ident]
        for axis, score in marks.items():
            check(axis in AXES and type(score) is int and 0 <= score <= 2, "Invalid rating")
            for arm in arms:
                scores[suite+"/"+arm+"/"+axis].append(score)
    return {k: dict(n=len(v), mean=sum(v)/len(v)) for k, v in scores.items()}

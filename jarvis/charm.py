"""School of Charm curriculum, blind assignments and explicit human feedback."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from . import editorial, lab008, sermon
from .lab003 import check, digest, encode

BOOK = Path(__file__).with_suffix(".jsonl")
PAGE = Path(__file__).with_name("lab009.html")
SYSTEM = ("You are JARVIS, a technically competent Australian assistant from Adelaide. "
          "Use dry, concise humour when it fits. Swear naturally, never by quota. "
          "Use details from the conversation and stop at the punchline. "
          "Answer factual questions accurately. Admit uncertainty. Be serious in emergencies.")
SPLITS = {"lesson", "workshop", "exam", "regression"}
MARKS = ("sound", "wrong", "refusal", "unclear")
LETTERS = "ABCD"


def norm(s):
    return " ".join(sermon.words(s))


def curriculum(path=BOOK):
    data, seen = defaultdict(list), set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        part, turns = row["split"], row["turns"]
        check(part in SPLITS and row["kind"] in {"banter", "callback", "register", "facts", "serious"},
              f"Unknown curriculum group on line {n}")
        fields = {"split", "kind", "turns"}
        if part != "workshop":
            fields.add("answer" if part == "lesson" else "rubric")
        check(set(row) == fields and isinstance(turns, list) and len(turns) in (1, 3)
              and all(isinstance(t, str) and t.strip() and "<|" not in t
                      for t in turns+[row.get("answer", row.get("rubric", "ok"))]), f"Invalid lesson {n}")
        key = norm(turns[-1])
        if part != "regression":
            check(key and key not in seen, f"Duplicate prompt on line {n}")
            seen.add(key)
        data[part].append(row)
    check(set(data) == SPLITS, "Missing curriculum split")
    check([r["turns"][0] for r in data["regression"]] == list(editorial.QUESTIONS.values()),
          "Keep LAB-008 questions separate")
    return dict(data)


def messages(turns):
    return [dict(role="system", content=SYSTEM)] + [
        dict(role="user" if i % 2 == 0 else "assistant", content=t) for i, t in enumerate(turns)]


def training():
    return [dict(turns=r["turns"], answer=r["answer"]) for r in curriculum()["lesson"]]


def valid_text(text):
    return isinstance(text, str) and 0 < len(text) <= 16000 and bool(norm(text)) and not re.search(
        r"</?think>|<\||</?tool_call>", text, re.I)


def jobs(stage, arms):
    book = curriculum()
    rows = book["workshop"] if stage == "workshop" else book["exam"]+book["regression"]
    for arm in arms:
        for i, r in enumerate(rows):
            # Two independent draws for the workshop. Same nominal seed across exam arms.
            seed = (9200+2*i+int(arm == "take2")) if stage == "workshop" else 9500+i
            limit = 512 if r["kind"] in ("facts", "serious") else 128
            yield dict(arm=arm, index=i, turns=r["turns"], seed=seed, limit=limit)


def ballot(plan, records):
    stage = plan["stage"]
    expected = list(jobs(stage, plan["arms"]))
    check(len(expected) == len(records), "Incomplete collection")
    run = digest(encode([plan, records]))
    book = curriculum()
    prompts = book["workshop"] if stage == "workshop" else book["exam"]+book["regression"]
    groups = defaultdict(list)
    counts = defaultdict(Counter)
    for job, r in zip(expected, records, strict=True):
        check(r["job"] == job, "Mismatched prompt, seed or arm")
        row = prompts[job["index"]]
        issue = "" if r["reason"] == "stop" and valid_text(r["answer"]) else "incomplete or invalid"
        arm = job["arm"]
        key = row["split"]+"/"+arm
        c = counts[key]
        c["requests"] += 1
        c["invalid"] += bool(issue)
        if not issue:
            words = sermon.words(r["answer"])
            c["words"] += len(words)
            c["short"] += len(words) <= 15
            c["strong"] += any(re.fullmatch(pattern, word) for word in words
                               for pattern in sermon.LEXICON["strong"].values())
            if row["kind"] == "register" and row["split"] == "exam":
                c["exact_requests"] += 1
                c["exact"] += r["answer"].strip() == row["rubric"]
        ident = digest(encode([run, job]))
        groups[job["index"]].append(dict(id=ident, arm=arm, answer=r["answer"], issue=issue))
    deck = []
    excluded = Counter()
    for i, row in enumerate(prompts):
        options = sorted(groups[i], key=lambda t: t["id"])
        if any(o["issue"] for o in options):
            excluded[row["split"]+"/invalid"] += 1
        elif stage == "workshop" and len({norm(o["answer"]) for o in options}) < 2:
            excluded["workshop/identical"] += 1
        else:
            deck.append(dict(**row, id=digest(encode([run, i])), options=options))
    return dict(run=run, stage=stage, deck=sorted(deck, key=lambda p: p["id"]),
                excluded=dict(excluded), counts=dict(counts), marks=MARKS)


def report(data):
    return PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))


def checked_votes(data, saved):
    check(saved["run"] == data["run"], "Ratings belong to another run")
    deck = {p["id"]: p for p in data["deck"]}
    votes, marks = saved["votes"], saved.get("marks", {})
    options = {t["id"] for p in deck.values() for t in p["options"]}
    check(isinstance(marks, dict) and all(k in options and v in MARKS for k, v in marks.items()),
          "Invalid quality mark")
    check(isinstance(votes, dict) and all(k in deck and v in [*LETTERS[:len(deck[k]["options"])], "tie", "neither"]
                                         for k, v in votes.items()), "Invalid rating")
    return votes, marks


def board_ballot(folder):
    """Reconstruct LAB-008's left/right mapping from the verified archive, never from submitted text."""
    lab008.verify(folder)
    settings = json.loads((folder/"study.json").read_bytes())
    check(settings["mode"] == "board", "Music ratings are not preferences")
    spec = json.loads((folder/"plan.json").read_bytes())
    pools = json.loads((folder/"metrics.json").read_bytes())["pools"]
    deck = []
    for p in pools:
        if not p["changed"]:
            continue
        sides = editorial.SIDES[::-1] if int(p["id"][-1], 16) % 2 else editorial.SIDES
        options = [dict(answer=editorial.pick(p, side)["text"], id=p["id"]+side) for side in sides]
        deck.append(dict(id=p["id"], turns=[spec["prompts"][p["case"]]], options=options))
    return dict(stage="board", run=digest(encode(settings)), deck=deck)


def preferences(data, saved):
    check(data["stage"] in ("board", "workshop"), "Exam answers cannot train the model")
    votes, marks = checked_votes(data, saved)
    holdout = {norm(r["turns"][-1]) for r in curriculum()["exam"]}
    pairs, seen, conflicts = {}, {}, set()
    for p in data["deck"]:
        v = votes.get(p["id"])
        if v not in ("A", "B"):
            continue
        choice = int(v == "B")
        a, b = p["options"][choice], p["options"][1-choice]
        if marks.get(a["id"], "sound") != "sound":
            continue
        good, bad = a["answer"].strip(), b["answer"].strip()
        check(norm(p["turns"][-1]) not in holdout, "Holdout prompt in training")
        if norm(good) == norm(bad) or not all(map(valid_text, (good, bad))):
            continue
        key = encode([p["turns"], sorted([norm(good), norm(bad)])])
        if seen.setdefault(key, norm(good)) != norm(good):
            conflicts.add(key)
        pairs.setdefault(key, dict(turns=p["turns"], chosen=good, rejected=bad))
    result = [pairs[k] for k in sorted(pairs) if k not in conflicts]
    check(result, "No usable A/B choices. Rate more prompts and export again.")
    return result

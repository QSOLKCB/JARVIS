"""Derive LAB-010 examples only from a replayed LAB-009 workshop and explicit decisions."""
from pathlib import Path
import json

from . import charm
from .lab003 import check, encode

PAGE = Path(__file__).with_name("lab010.html")
LIMIT = 320


def read_votes(path):
    def unique(entries):
        obj = dict(entries)
        check(len(obj) == len(entries), "Duplicate rating field")
        return obj

    with path.open("rb") as f:
        raw = f.read(500001)
    check(len(raw) <= 500000, "Oversize ballot")
    return json.loads(raw, object_pairs_hook=unique)


def validate(data, saved):
    check(data["stage"] == "workshop", "Only the LAB-009 workshop may supply examples")
    check(isinstance(saved, dict) and saved.keys() <= {"run", "votes", "marks", "rewrites"}
          and saved.get("run") == data["run"], "Wrong workshop or ballot format")
    votes, edits = saved.get("votes"), saved.get("rewrites", {})
    check(isinstance(votes, dict) and isinstance(edits, dict) and saved.get("marks", {}) == {},
          "Expected workshop votes and rewrites without quality marks")
    deck = {p["id"]: p for p in data["deck"]}
    check(all(k in deck and v in ("A", "B", "tie", "neither", "rewrite") for k, v in votes.items()),
          "Unknown prompt or decision")
    check(set(edits) == {k for k, v in votes.items() if v == "rewrite"}, "Missing or orphaned rewrite")
    for key, text in edits.items():
        check(isinstance(text, str) and len(text) <= LIMIT and charm.valid_text(text)
              and all(c.isprintable() for c in text), f"Invalid rewrite {key[:8]}. Use one short plain line.")
        check(charm.norm(text) not in {charm.norm(o["answer"]) for o in deck[key]["options"]},
              f"Rewrite {key[:8]} copies a take. Keep A or B instead.")
    return dict(run=data["run"], votes=votes, marks={}, rewrites=edits)


def examples(data, saved):
    ballot = validate(data, saved)
    book = charm.curriculum()
    held = {charm.norm(r["turns"][-1]) for split in ("exam", "regression") for r in book[split]}
    lessons, pairs = [], []
    for p in data["deck"]:
        key, turns = p["id"], p["turns"]
        check(p["split"] == "workshop" and charm.norm(turns[-1]) not in held, "Holdout in workshop")
        decision = ballot["votes"].get(key)
        if decision in (None, "tie", "neither"):
            continue
        takes = [o["answer"].strip() for o in p["options"]]
        if decision == "rewrite":
            good = ballot["rewrites"][key].strip()
            lessons.append(dict(turns=turns, answer=good))
        else:
            good = takes.pop(int(decision == "B"))
        for bad in takes:
            pairs.append(dict(turns=turns, chosen=good, rejected=bad))
    return lessons, pairs


def review(data, saved=None):
    ballot = validate(data, saved if saved is not None else dict(run=data["run"], votes={}))
    cards = [dict(id=p["id"], turns=p["turns"], takes=[o["answer"] for o in p["options"]])
             for p in data["deck"]]
    payload = encode(dict(cards=cards, ballot=ballot, limit=LIMIT)).replace("<", r"\u003c")
    return PAGE.read_text(encoding="utf-8").replace("__DATA__", payload)

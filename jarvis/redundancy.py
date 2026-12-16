"""Matched user-instruction experiment. All linguistic measures are descriptive."""
from collections import Counter, defaultdict
from itertools import combinations

from . import sermon
from .lab003 import digest, encode

# Display order. The first arm is the LAB-003 control. No separator for the last arm.
INSTRUCTIONS = {
    "roast": "Roast me in one line.",
    "dry": "Make a dry observation.",
    "satire": "Respond with deadpan Australian satire.",
    "absurdity": "Identify the absurdity and deliver a punchline.",
    "none": "",
}
YOU = ("you", "you're", "you've", "you'd", "you'll")
EXTRA = ("you", "your", "restates")


def prompt(setup, arm):
    instruction = INSTRUCTIONS[arm]
    return setup + " " + instruction if instruction else setup


def enrich(row, setup):
    item = dict(row, key=digest(encode([row["case"], row["answer"].strip()])))
    if row["issue"]:
        return item
    item.update(sermon.features(row))
    tokens = item["normal"].split()
    first = tokens[0] if tokens else ""
    grams = sermon.phrases(tokens)
    flags = sermon.flags(item)
    flags.update(you=first in YOU, your=first == "your",
                 restates=bool(grams & sermon.phrases(sermon.words(setup))))
    item.update(first=first, flags=flags, grams=grams)
    return item


def describe(rows):
    result = sermon.describe(rows)
    valid = [r for r in rows if not r["issue"]]
    for flag in EXTRA:
        result[flag] = sum(r["flags"][flag] for r in valid)
    result["openings"] = dict(Counter(r["first"] for r in valid))
    return result


def contrast(left, right):
    """Compare equally scheduled arms. Do not silently drop or zip mismatched jobs."""
    def index(rows):
        result = {(r["case"], r["seed"], r["temp"]): r for r in rows}
        if len(result) != len(rows):
            raise ValueError("Duplicate turn in comparison")
        return result

    a, b = index(left), index(right)
    if a.keys() != b.keys():
        raise ValueError("Unmatched schedules")
    pairs = [(a[k], b[k]) for k in a if not (a[k]["issue"] or b[k]["issue"])]
    result = sermon.compare(left, right)
    result["identical"] = sum(x["answer"].strip() == y["answer"].strip() for x, y in pairs)
    for flag in EXTRA:
        lost = sum(x["flags"][flag] and not y["flags"][flag] for x, y in pairs)
        gained = sum(y["flags"][flag] and not x["flags"][flag] for x, y in pairs)
        result[flag] = dict(left_only=lost, right_only=gained,
                            delta_pp=round(100*(gained-lost)/len(pairs), 2) if pairs else None)
    return result


def analyse(spec, rows):
    enriched = [enrich(r, spec["setups"][r["case"]]) for r in rows]
    groups = defaultdict(list)
    for row in enriched:
        groups[row["model"] + "/" + row["arm"]].append(row)
    # Pin ordering independently of JSON key order. Never change both factors in one contrast.
    keys = [model+"/"+arm for model in sorted(spec["models"]) for arm in INSTRUCTIONS]
    comparisons = [(a, b) for a, b in combinations(keys, 2)
                   if a.split("/")[0] == b.split("/")[0] or a.split("/")[1] == b.split("/")[1]]
    metrics = {}
    for case in ["all", *sorted(spec["setups"])]:
        cells = {key: [r for r in groups[key] if case == "all" or r["case"] == case] for key in keys}
        metrics[case] = {
            "cells": {k: describe(v) for k, v in cells.items()},
            "contrasts": {a+" → "+b: contrast(cells[a], cells[b]) for a, b in comparisons},
            "temperatures": {
                k: {str(t): describe([r for r in v if r["temp"] == t]) for t in spec["temperatures"]}
                for k, v in cells.items()
            },
        }
    for row in enriched:
        row.pop("grams", None)
    return enriched, metrics

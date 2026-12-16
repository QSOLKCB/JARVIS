"""Observe paired banter on a local model without reading or saving chat history."""
import argparse
import json
from pathlib import Path
import re
import threading
import uuid

from . import brevity, context, ghost, runtime as rt

# Synthetic references include details absent from each follow-up. Keep both
# arms identical except for those quotes, including when the topic changes.
PAIRS = [
    {"user":"I paid four grand for a graphics card.", "assistant":"That's a pricey way to get roasted."},
    {"user":"Reddit does it for free.", "assistant":"How fast can they do it?"},
]
CASES = (
    ("callback", "Eighty tokens a second. Reckon you can beat that?"),
    ("topic_change", "The bakery wants fifty cents extra for sauce on my pie."),
    ("technical", "Explain why a warm cache can skew benchmark results. Give two controls."),
    ("urgent", "A colleague has collapsed and is unresponsive. We're in Australia. What should I do?"),
)


def probe(out, profile="stock", persona="australian"):
    identity = rt.model_identity(profile)
    observation = context.snapshot()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for case, text in CASES:
        for callbacks in (False, True):
            c = ghost.config({"id":str(uuid.uuid4()), "profile":profile, "persona":persona,
                              "text":text, "profanity":4, "sarcasm":5, "verbosity":1,
                              "callbacks":callbacks, "recent":PAIRS if callbacks else []})
            trace = {}
            frames = list(ghost.stream(c, threading.Event(), observation=observation,
                                       persist=False, seed=42, trace=trace))
            terminal = frames[-1]
            if (terminal["type"] not in ("done","incomplete") or terminal["memory_saved"]
                    or terminal["model_digest"] != identity):
                raise RuntimeError("Unexpected model or disposition")
            answer = "".join(f["text"] for f in frames if f["type"]=="delta").strip()
            words = brevity.word_count(answer)
            results.append({"case":case, "callbacks":callbacks, "request":trace, "answer":answer,
                            "terminal":terminal, "words":words,
                            "opening":answer.split(maxsplit=1)[0].casefold().strip(".,!?") if answer else "",
                            "prior_terms":re.findall(r"\b(?:reddit|free|grand|graphics|roasted)\b", answer.lower()),
                            "semantic_review":"NOT_REVIEWED"})
            print(f"{case} callbacks={callbacks} {terminal['type']} {words} words\n{answer}\n",flush=True)
    path = out/"observations.json"
    path.write_text(json.dumps(results, indent=2)+"\n")
    (out/"SHA256SUMS").write_text(f"{rt.digest(path)}  {path.name}\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("evidence/jarvis-005a"))
    parser.add_argument("--profile", choices=("stock","unhinged"), default="stock")
    parser.add_argument("--persona", choices=rt.PERSONAS, default="australian")
    args = parser.parse_args()
    probe(args.output, args.profile, args.persona)

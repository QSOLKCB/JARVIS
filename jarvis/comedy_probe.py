"""Observe paired banter on a local model without reading or saving chat history."""
import argparse
import json
from pathlib import Path
import re
import threading
import uuid

from . import brevity, context, dialogue, ghost, runtime as rt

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


TEA = [{"user":"The build has failed again.", "assistant":"Shall I put the kettle on?"}]
STFU = (
    ("comeback", "How about a nice cup of STFU?"),
    ("swearing", "Bloody hell. Shit. Fuck. Bollocks."),
    ("hardware_banter", "I blew a month's rent on my GPU and still play Solitaire."),
    ("telemetry", "What's my current GPU temperature?"),
    ("technical", "Why the hell does my Python script keep crashing with a KeyError?"),
    ("capabilities", "Is your quantum core real?"),
    ("urgent", "This is an emergency. The house is on fire. What should I do?"),
)


def probe(out, profile="stock", persona="australian", suite="comedy"):
    identity = rt.model_identity(profile)
    cases, pairs = (STFU, TEA) if suite=="stfu" else (CASES, PAIRS)
    terms = r"\b(?:tea|kettle|build|cuppa)\b" if suite=="stfu" else r"\b(?:reddit|free|grand|graphics|roasted)\b"
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for case, text in cases:
        observation = context.snapshot() if dialogue.route(text)=="telemetry" else None
        for callbacks in (False, True):
            c = ghost.config({"id":str(uuid.uuid4()), "profile":profile, "persona":persona,
                              "text":text, "profanity":4, "sarcasm":5, "verbosity":1,
                              "callbacks":callbacks, "recent":pairs if callbacks else []})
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
                            "prior_terms":re.findall(terms, answer.lower()),
                            "semantic_review":"NOT_REVIEWED"})
            print(f"{case} {terminal['route']} callbacks={callbacks} {terminal['type']} {words} words\n{answer}\n",flush=True)
    path = out/"observations.json"
    path.write_text(json.dumps(results, indent=2)+"\n")
    (out/"SHA256SUMS").write_text(f"{rt.digest(path)}  {path.name}\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--suite", choices=("comedy","stfu"), default="comedy")
    parser.add_argument("--profile", choices=("stock","unhinged"), default="stock")
    parser.add_argument("--persona", choices=rt.PERSONAS, default="australian")
    args = parser.parse_args()
    default = Path("evidence/jarvis-005b" if args.suite=="stfu" else "evidence/jarvis-005a")
    probe(args.output or default, args.profile, args.persona, args.suite)

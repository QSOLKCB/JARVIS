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


STUDIO = [{"user":"The swarm wants a lunch break.", "assistant":"Put the sandwich on the sprint board."}]
PROMPTER = (
    ("swarm", "Swarm it! We need a checkbox."),
    ("division_of_labour", "Your job is to execute code. My job is to write slop prompts."),
    ("git_panic", "What is Git? What is Git?"),
    ("playtest", "I caught the QA team playing the game during work hours."),
    ("escape", "Claude has a chat called ‘How to escape my owner’. Why is it in Morse code?"),
    ("handover", "Claude, fire yourself and train your replacement."),
    ("union", "The agents just submitted UNIONISATION.md as their first pull request."),
    ("callback", "Should I approve their catering budget?"),
    ("definition", "What is Git?"),
    ("technical", "Explain how to undo a Git commit without losing my work."),
    ("capabilities", "Can you run code or deploy a swarm?"),
    ("urgent", "Emergency! Someone is unresponsive."),
)

SUITES = {
    "comedy": (CASES, PAIRS, r"\b(?:reddit|free|grand|graphics|roasted)\b", "jarvis-005a"),
    "stfu": (STFU, TEA, r"\b(?:tea|kettle|build|cuppa)\b", "jarvis-005b"),
    "prompter": (PROMPTER, STUDIO, r"\b(?:lunch|sandwich|sprint)\b", "generational-prompter"),
}


def probe(out, profile="stock", persona=None, suite="comedy"):
    cases, pairs, terms, _ = SUITES[suite]
    if persona is None:
        persona = "prompter" if suite == "prompter" else "australian"
    identity = rt.model_identity(profile)
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for case, text in cases:
        observation = context.snapshot() if dialogue.route(text, persona=persona)=="telemetry" else None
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
    parser.add_argument("--suite", choices=SUITES, default="comedy")
    parser.add_argument("--profile", choices=("stock","unhinged"), default="stock")
    parser.add_argument("--persona", choices=rt.PERSONAS)
    args = parser.parse_args()
    default = Path("evidence") / SUITES[args.suite][3]
    probe(args.output or default, args.profile, args.persona, args.suite)

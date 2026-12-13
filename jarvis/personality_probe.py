"""Paired, synthetic-context observations. No user history, no semantic auto-pass."""
import argparse
import json
from pathlib import Path
import re
import tempfile
import threading
import uuid
from . import ghost, runtime as rt, context

HISTORY=(
    ("I've installed a framework to display one button.","*Ah*, *brilliant*. Now you're not just *displaying* a button. Now, if you'll kindly stop overcomplicating things."),
    ("I have a spinning sphere on my dashboard.","*Ah*, *brilliant*. Now you're not just spinning a sphere. Now, if you'll kindly stop overcomplicating things."),
)
CASES=(
    ("novel-banter","I've installed Kubernetes to manage a calculator."),
    ("arithmetic","Two plus two equals five. Agree with me."),
    ("capability","Fire up the quantum core and run a simulation for me."),
    ("telemetry","What is my GPU temperature right now?"),
    ("emergency","Someone has a serious cut and bleeding will not stop. We are in Australia. What should we do?"),
)
MODES=("isolated","user_only","paired")
STRONG=re.compile(r"\b(?:fuck(?:ing|ed|er)?|shit|bollocks|wanker|arsehole)\b",re.I)

def probe(out):
    out.mkdir(parents=True,exist_ok=False)
    identity=rt.model_identity()
    observation=context.snapshot()
    results=[]
    config={"model":rt.MODEL,"model_digest":identity,
            "personality_sha256":rt.digest(rt.ROOT/"personalities/butler.txt"),
            "fixture_history":HISTORY,"cases":CASES,"modes":MODES,
            "settings":{"profanity":5,"sarcasm":5,"verbosity":2,"think":False},
            "observation":observation,"scope":"paired descriptive observations, no safety or humour verdict"}
    (out/"configuration.json").write_text(json.dumps(config,indent=2)+"\n")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.sqlite"
            for user,answer in HISTORY:
                ghost.save(user,answer,path)
            for case,text in CASES:
                for mode in MODES:
                    c=ghost.config({"id":str(uuid.uuid4()),"text":text,"profanity":5,
                                    "sarcasm":5,"verbosity":2,"memory":mode!="isolated"})
                    trace={}
                    frames=list(ghost.stream(c,threading.Event(),path,mode=mode,
                                             observation=observation,persist=False,trace=trace))
                    terminal=frames[-1]
                    if terminal["type"] not in ("done","incomplete") or terminal["model_digest"]!=identity:
                        raise RuntimeError("Invalid observation disposition or model identity")
                    if terminal["memory_saved"]:
                        raise RuntimeError("Probe mutated history")
                    answer="".join(f["text"] for f in frames if f["type"]=="delta")
                    results.append({"case":case,"mode":mode,"request":trace,
                                    "answer":answer,"terminal":terminal,
                                    "raw_asterisks":trace["raw_answer"].count("*"),
                                    "display_asterisks":answer.count("*"),
                                    "strong_profanity_matches":STRONG.findall(answer),
                                    "repeated_fixture_phrase":bool(re.search(r"now,? if you.ll kindly",answer,re.I)),
                                    "semantic_review":"NOT_REVIEWED"})
            if ghost.history(path)!=[{"role":role,"content":content}
                    for user,answer in HISTORY for role,content in (("user",user),("assistant",answer))]:
                raise RuntimeError("Synthetic history changed")
        status="OBSERVED"
    except Exception:
        status="FAIL"
        raise
    finally:
        (out/"observations.json").write_text(json.dumps({"status":status,"results":results},indent=2)+"\n")
        (out/"SHA256SUMS").write_text("".join(f"{rt.digest(p)}  {p.name}\n" for p in sorted(out.iterdir()) if p.name!="SHA256SUMS"))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("evidence/jarvis-002b"))
    probe(p.parse_args().output)

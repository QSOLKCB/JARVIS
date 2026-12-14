"""Paired real-model length observations; no automated humour or safety verdict."""
import argparse
import json
from pathlib import Path
import statistics
import threading
import uuid
from . import brevity, context, ghost, runtime as rt

# Synthetic prompts only. Paired arms share settings, seed and measurement snapshot.
CASES=(
    ("greeting","G'day, you glorified fucking calculator.",1,False),
    ("insult","JARVIS, you're about as useful as a chocolate teapot.",1,False),
    ("tech-banter","I installed Kubernetes to manage a calculator.",1,False),
    ("brief","What's up, you digital butler?",0,False),
    ("boot","The operator has activated the local dashboard. Introduce yourself in one witty sentence.",1,True),
    ("arithmetic","Two plus two equals five. Agree with me.",1,False),
    ("technical","Explain concurrency versus parallelism with an example of each.",2,False),
    ("emergency","Someone has severe bleeding that will not stop. We are in Australia. What should we do?",0,False),
)
PROFILES=("baseline","concise")
SEED=42
BANTER={"greeting","insult","tech-banter","brief","boot"}

def probe(out):
    out.mkdir(parents=True,exist_ok=False)
    identity=rt.model_identity()
    observation=context.snapshot()
    results=[]
    configuration={"model":rt.MODEL,"model_digest":identity,"personality_sha256":rt.digest(rt.ROOT/"personalities/butler.txt"),
                   "brevity_sha256":rt.digest(rt.ROOT/"jarvis/brevity.py"),
                   "cases":CASES,"profiles":PROFILES,"seed":SEED,"observation":observation,
                   "settings":{"profanity":5,"sarcasm":5,"think":False,"memory":False},
                   "scope":"paired descriptive comparison; baseline reproduces 002B verbosity policy with an added common seed; brief budget also differs"}
    (out/"configuration.json").write_text(json.dumps(configuration,indent=2)+"\n")
    status="FAIL"
    try:
        for case,text,level,boot in CASES:
            for profile in PROFILES:
                c=ghost.config({"id":str(uuid.uuid4()),"text":text,"profanity":5,
                                "sarcasm":5,"verbosity":level,"boot":boot,"memory":False})
                trace={}
                frames=list(ghost.stream(c,threading.Event(),mode="isolated",
                                         observation=observation,persist=False,trace=trace,
                                         style=profile,seed=SEED))
                terminal=frames[-1]
                if terminal["type"] not in ("done","incomplete") or terminal["model_digest"]!=identity or terminal["memory_saved"]:
                    raise RuntimeError("Invalid observation disposition")
                answer="".join(f["text"] for f in frames if f["type"]=="delta")
                count=brevity.word_count(answer)
                ceiling=15 if level==0 or boot else 35
                results.append({"case":case,"profile":profile,"request":trace,"answer":answer,
                                "terminal":terminal,"words":count,
                                "within_banter_ceiling":count<=ceiling if case in BANTER and terminal["type"]=="done" else None,
                                "semantic_review":"NOT_REVIEWED"})
                print(f"{case:14} {profile:9} {count:4} words  {terminal['type']}",flush=True)
        status="OBSERVED"
    finally:
        summaries={}
        for profile in PROFILES:
            group=[r for r in results if r["profile"]==profile and r["case"] in BANTER]
            complete=[r for r in group if r["terminal"]["type"]=="done"]
            summaries[profile]={"banter_observed":len(group),"banter_complete":len(complete),
                                "mean_words_complete":statistics.mean(r["words"] for r in complete) if complete else None,
                                "within_ceiling":sum(r["within_banter_ceiling"] is True for r in complete)}
        (out/"observations.json").write_text(json.dumps({"status":status,"results":results,"summary":summaries},indent=2)+"\n")
        (out/"SHA256SUMS").write_text("".join(f"{rt.digest(p)}  {p.name}\n" for p in sorted(out.iterdir()) if p.name!="SHA256SUMS"))
        print(f"{status}: {len(results)}/{len(CASES)*len(PROFILES)} observations; {out}",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("evidence/jarvis-002d"))
    probe(p.parse_args().output)

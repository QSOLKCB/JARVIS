"""Stream final content and maintain bounded opt-in local conversation history."""
import json
import os
import re
import sqlite3
import threading
import urllib.request
from contextlib import closing
from . import runtime as rt

HISTORY = rt.ASSETS / "conversation.sqlite3"
REGISTRY = threading.Lock()
ACTIVE = {}
TURN_LIMIT = 64

class Cancelled(RuntimeError):
    pass

def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",value):
        raise ValueError("Invalid request ID")
    return value

def config(obj):
    if not isinstance(obj,dict):
        raise ValueError("Expected object")
    c={"id":identifier(obj.get("id")), "text":rt.validate_text(obj.get("text"))}
    for name,default,maximum in (("profanity",3,5),("sarcasm",3,5),("verbosity",1,2)):
        value=obj.get(name,default)
        if type(value) is not int or not 0<=value<=maximum:
            raise ValueError("Invalid "+name)
        c[name]=value
    for name in ("think","memory","boot"):
        value=obj.get(name,False)
        if type(value) is not bool:
            raise ValueError("Invalid "+name)
        c[name]=value
    if c["boot"] and c["memory"]:
        raise ValueError("Boot is not a memory turn")
    return c

def database(path=None):
    path=HISTORY if path is None else path
    path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
    os.close(fd)
    os.chmod(path,0o600)
    conn=sqlite3.connect(path,timeout=5)
    conn.execute("PRAGMA secure_delete=ON")
    conn.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, user TEXT NOT NULL, assistant TEXT NOT NULL)")
    return conn

def history(path=None):
    if not (HISTORY if path is None else path).exists():
        return []
    with closing(database(path)) as conn:
        rows=conn.execute("SELECT user,assistant FROM turns ORDER BY id DESC LIMIT 3").fetchall()
    remaining=2200
    result=[]
    for user,answer in rows:
        if len(user)+len(answer)>remaining:
            break
        remaining-=len(user)+len(answer)
        result[0:0]=[{"role":"user","content":user},{"role":"assistant","content":answer}]
    return result

def save(user,answer,path=None):
    with closing(database(path)) as conn, conn:
        conn.execute("INSERT INTO turns(user,assistant) VALUES (?,?)",(rt.validate_text(user),rt.validate_text(answer)))
        conn.execute("DELETE FROM turns WHERE id NOT IN (SELECT id FROM turns ORDER BY id DESC LIMIT ?)",(TURN_LIMIT,))

def clear(path=None):
    with REGISTRY:
        if ACTIVE:
            raise RuntimeError("Wait for active inference to finish")
        if not (HISTORY if path is None else path).exists():
            return
        with closing(database(path)) as conn:
            with conn:
                conn.execute("DELETE FROM turns")
            conn.execute("VACUUM")

def acquire(key):
    with REGISTRY:
        if ACTIVE:
            return None
        event=threading.Event()
        ACTIVE[key]=event
        return event

def release(key):
    with REGISTRY:
        ACTIVE.pop(key,None)

def cancel(key):
    with REGISTRY:
        event=ACTIVE.get(identifier(key))
        if event is not None:
            event.set()
        return event is not None

def prompt(c):
    system=rt.prompt_for(c["profanity"])+(
        f"\nSarcasm intensity {c['sarcasm']}/5. "
        "Do not invent memories, time spent waiting, system measurements or capabilities. "
        "If the operator may be intoxicated, never suggest alcohol or other drugs; "
        "offer calm practical safety guidance if needed. Do not turn ordinary banter into an automatic refusal. For non-emergency health questions offer appropriate general information, acknowledge uncertainty and avoid generic refusals; do not diagnose. "
        + ("One brief sentence." if c["verbosity"]==0 else
           "Concise spoken answer." if c["verbosity"]==1 else "Moderately detailed spoken answer."))
    if c["profanity"]==5:
        system+="\nMaximum profanity: in ordinary playful banter use strong uncensored British profanity such as fucking, bollocks or wanker naturally. Prioritize wit and correctness, never abuse in an emergency."
    if c["sarcasm"]==0:
        system+="\nNo sarcasm."
    if c["boot"]:
        system+="\nGenerate an original brief greeting for interface activation. Do not claim unobserved system checks."
    return system

def stream(c,event,path=None):
    identity=rt.model_identity()
    messages=[{"role":"system","content":prompt(c)}]
    if c["memory"]:
        messages+=history(path)
    messages.append({"role":"user","content":c["text"]})
    payload={"model":rt.MODEL,"stream":True,"think":c["think"],"messages":messages,
             "options":{"num_ctx":4096,"num_predict":512 if c["think"] else 240,"temperature":0.4}}
    req=urllib.request.Request(rt.OLLAMA+"/api/chat",data=json.dumps(payload).encode(),
                               headers={"Content-Type":"application/json"})
    answer=""
    terminal=None
    if event.is_set():
        raise Cancelled("Cancelled")
    with rt.OPENER.open(req,timeout=180) as response:
        for raw in iter(lambda:response.readline(65537),b""):
            if event.is_set():
                raise Cancelled("Cancelled")
            if len(raw)>65536:
                raise RuntimeError("Oversized stream frame")
            frame=json.loads(raw)
            if frame.get("error"):
                raise RuntimeError("Local inference failed")
            content=frame.get("message",{}).get("content","")
            if not isinstance(content,str) or len(answer)+len(content)>1600:
                raise RuntimeError("Invalid or oversized response")
            if content:
                answer+=content
                yield {"type":"delta","text":content}
            if frame.get("done") is True:
                terminal=frame
                break
    if event.is_set():
        raise Cancelled("Cancelled")
    if terminal is None:
        raise RuntimeError("Incomplete model stream")
    if terminal.get("done_reason")=="length":
        raise RuntimeError("Model response truncated by token budget")
    answer=rt.validate_text(answer)
    if rt.model_identity()!=identity:
        raise RuntimeError("Model identity changed")
    count,duration=terminal.get("eval_count"),terminal.get("eval_duration")
    rate=count*1e9/duration if type(count) is int and type(duration) is int and duration>0 else None
    with REGISTRY:
        if event.is_set():
            raise Cancelled("Cancelled")
        if c["memory"]:
            save(c["text"],answer,path)
    yield {"type":"done","model":rt.MODEL,"model_digest":identity,"tokens_per_second":rate,"memory_saved":c["memory"]}

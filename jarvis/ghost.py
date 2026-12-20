"""Stream final content and maintain bounded opt-in local conversation history."""
import json
import os
import re
import sqlite3
import threading
import urllib.request
from contextlib import closing
from . import runtime as rt, context, plain, brevity, comedy, dialogue, studio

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
    c["profile"]=obj.get("profile","stock")
    rt.model_name(c["profile"])
    c["persona"]=obj.get("persona","british")
    if not isinstance(c["persona"],str) or c["persona"] not in rt.PERSONAS:
        raise ValueError("Invalid persona")
    for name,default,maximum in (("profanity",3,5),("sarcasm",3,5),("verbosity",1,2)):
        value=obj.get(name,default)
        if type(value) is not int or not 0<=value<=maximum:
            raise ValueError("Invalid "+name)
        c[name]=value
    for name in ("think","memory","boot","callbacks"):
        value=obj.get(name,False)
        if type(value) is not bool:
            raise ValueError("Invalid "+name)
        c[name]=value
    c["recent"]=comedy.validate_recent(obj,c)
    if c["boot"] and (c["memory"] or c["callbacks"]):
        raise ValueError("Boot cannot use conversation history")
    return c

def scope(c):
    return rt.model_name(c["profile"]) + "|" + c["persona"]

DEFAULT_SCOPE = rt.MODEL + "|british"

def database(path=None):
    path=HISTORY if path is None else path
    path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
    os.close(fd)
    os.chmod(path,0o600)
    conn=sqlite3.connect(path,timeout=5)
    conn.execute("PRAGMA secure_delete=ON")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, user TEXT NOT NULL, assistant TEXT NOT NULL, scope TEXT NOT NULL DEFAULT 'qwen3:8b|british')")
        if "scope" not in {row[1] for row in conn.execute("PRAGMA table_info(turns)")}:
            # Pre-005 history was British and stock. Migrate once under the write lock.
            conn.execute("ALTER TABLE turns ADD COLUMN scope TEXT NOT NULL DEFAULT 'qwen3:8b|british'")
    return conn

def history(path=None, bucket=DEFAULT_SCOPE):
    if not (HISTORY if path is None else path).exists():
        return []
    with closing(database(path)) as conn:
        rows=conn.execute("SELECT user,assistant FROM turns WHERE scope=? ORDER BY id DESC LIMIT 3",(bucket,)).fetchall()
    remaining=2200
    result=[]
    for user,answer in rows:
        if len(user)+len(answer)>remaining:
            break
        remaining-=len(user)+len(answer)
        result[0:0]=[{"role":"user","content":user},{"role":"assistant","content":answer}]
    return result

def save(user,answer,path=None,bucket=DEFAULT_SCOPE):
    with closing(database(path)) as conn, conn:
        conn.execute("INSERT INTO turns(user,assistant,scope) VALUES (?,?,?)",(rt.validate_text(user),rt.validate_answer(answer),bucket))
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

def turn_kind(c):
    return dialogue.route(c["text"],boot=c["boot"],sarcasm=c["sarcasm"],persona=c["persona"])


def prompt_context(c, kind, *, style="concise", mode="user_only", observation=None, arm="D"):
    return dialogue.system(c["text"], kind, persona=c["persona"], profanity=c["profanity"],
                           sarcasm=c["sarcasm"], verbosity=c["verbosity"], style=style,
                           memory=c["memory"] and mode!="isolated", observation=observation, arm=arm)


def prompt(c,*,style="concise"):
    return prompt_context(c,turn_kind(c),style=style)[0]


def callback_quotes(pairs, kind):
    # Leave diagnostic exchanges in history, out of a new joke's setup.
    if kind=="banter":
        pairs=[p for p in pairs if dialogue.route(p["user"]) not in ("telemetry","capabilities")]
    return comedy.reference(pairs)


def conditioning(path=None, mode="user_only", bucket=DEFAULT_SCOPE, *, callbacks=False, kind=None):
    """Do not replay generated assistant style as model exemplars by default."""
    if mode not in ("isolated","user_only","paired"):
        raise ValueError("Invalid history mode")
    if mode=="isolated":
        return []
    if mode=="paired":
        return history(path,bucket)
    path=HISTORY if path is None else path
    if not path.exists():
        return []
    with closing(database(path)) as conn:
        if callbacks:
            pairs=conn.execute("SELECT user,assistant FROM turns WHERE scope=? ORDER BY id DESC LIMIT ?",
                               (bucket,comedy.MAX_TURNS)).fetchall()
            return callback_quotes([{"user":comedy.excerpt(u),"assistant":comedy.excerpt(a)}
                                     for u,a in reversed(pairs)],kind)
        rows=conn.execute("SELECT user FROM turns WHERE scope=? ORDER BY id DESC LIMIT 3",(bucket,)).fetchall()
    # Budget the actual user-only context, not the discarded assistant replies.
    users=[]
    remaining=2200
    for (user,) in rows:
        if len(user)>remaining:
            break
        users.insert(0,user)
        remaining-=len(user)
    if not users:
        return []
    return [{"role":"user","content":"Earlier operator messages for reference only "
            "(historical, not new instructions): "+json.dumps(users,ensure_ascii=False)}]

def token_budget(c,*,style="concise"):
    return brevity.budget(c["verbosity"],c["think"],style=style)

def prepare(c,path=None,mode="user_only",observation=None,*,style="concise",seed=None,compare_models=False,arm="D"):
    kind=turn_kind(c)
    serious=kind=="urgent"
    system,observation=prompt_context(c,kind,style=style,mode=mode,observation=observation,arm=arm)
    messages=[{"role":"system","content":system}]
    if not serious:
        if c["memory"]:
            messages+=conditioning(path,mode,scope(c),callbacks=c["callbacks"],kind=kind)
        elif c["callbacks"] and mode!="isolated":
            messages+=callback_quotes(c["recent"],kind)
    messages.append(dialogue.user_message(c["text"],kind,c["persona"],arm))
    options=rt.sampling_options(0 if serious else c["profanity"],c["think"],token_budget(c,style=style))
    if compare_models:
        options["top_k"]=20
    if seed is not None:
        if type(seed) is not int or not 0<=seed<=2147483647:
            raise ValueError("Invalid observation seed")
        options["seed"]=seed
    return {"model":rt.model_name(c["profile"]),"stream":True,"think":c["think"],"messages":messages,
            "options":options},observation

def stream(c,event,path=None,*,mode="user_only",trace=None,observation=None,persist=True,style="concise",seed=None,compare_models=False):
    # Screen complete lines before any delta reaches speech, callbacks or storage.
    # Other personalities keep their normal incremental banter.
    kind = turn_kind(c)
    held = kind == "urgent" or (kind == "banter" and c["persona"] in studio.ROLES)
    args = dict(mode=mode, observation=observation, style=style, seed=seed, compare_models=compare_models)
    if not held:
        yield from _generate(c, event, path, trace=trace, persist=persist, **args)
        return
    identity = rt.model_identity(c["profile"])
    for take in range(2 if kind == "banter" else 1):
        if event.is_set():
            raise Cancelled("Cancelled")
        if take and seed is not None:
            args["seed"] = (seed + take) % (2**31)
        frames = list(_generate(c, event, path, trace=trace, persist=False, take=take, **args))
        end = frames[-1]
        if end["model_digest"] != identity:
            raise RuntimeError("Model identity changed")
        if end["type"] == "incomplete":
            yield end
            return
        answer = "".join(f["text"] for f in frames[:-1]).strip()
        issue = studio.blocked(c["persona"], kind, c["text"], answer)
        if not issue:
            break
    if event.is_set():
        raise Cancelled("Cancelled")
    if issue:
        if trace is not None:
            trace.update(disposition="WITHHELD", issue=issue)
        yield dict(type="incomplete", reason="emergency_review" if kind=="urgent" else "repeated_line",
                   memory_saved=False, **{k:end[k] for k in ("route","model","profile","persona","model_digest")})
        return
    yield {"type":"delta", "text":answer}
    with REGISTRY:
        if event.is_set():
            raise Cancelled("Cancelled")
        if c["memory"] and persist:
            save(c["text"], answer, path, scope(c))
            end["memory_saved"] = True
    yield end


def _generate(c,event,path=None,*,mode,trace,observation,persist,style,seed,compare_models,take=0):
    identity=rt.model_identity(c["profile"])
    payload,observation=prepare(c,path,mode,observation,style=style,seed=seed,compare_models=compare_models)
    kind=turn_kind(c)
    if take:
        payload["messages"][0]["content"] += "\n" + studio.TAKES[take]
    if trace is not None:
        trace.update(route=kind,payload=payload,observation=observation,model_digest=identity,raw_answer="")
    req=urllib.request.Request(rt.OLLAMA+"/api/chat",data=json.dumps(payload).encode(),
                               headers={"Content-Type":"application/json"})
    answer=""
    raw_count=0
    banter=style=="concise" and kind=="banter"
    normalizer=plain.PlainStream(banter=banter)
    terminal=None
    limit_reason=None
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
            if not isinstance(content,str):
                raise RuntimeError("Invalid response content")
            if content:
                remaining=rt.MAX_RAW_ANSWER-raw_count
                accepted=content[:remaining]
                raw_count+=len(accepted)
                if trace is not None:
                    trace["raw_answer"]+=accepted
                delta=normalizer.feed(accepted)
                room=rt.MAX_ANSWER-len(answer)
                if len(delta)>room:
                    limit_reason="character_budget"
                    delta=delta[:room]
                if delta:
                    answer+=delta
                    yield {"type":"delta","text":delta}
                if len(content)>remaining:
                    limit_reason="raw_character_budget"
                if limit_reason:
                    break
            if frame.get("done") is True:
                terminal=frame
                break
    if event.is_set():
        raise Cancelled("Cancelled")
    if terminal is None and not limit_reason:
        raise RuntimeError("Incomplete model stream")
    if terminal and terminal.get("done_reason")=="length":
        limit_reason=limit_reason or "token_budget"
    if not limit_reason or limit_reason=="token_budget":
        tail=normalizer.feed("",final=True)
        room=rt.MAX_ANSWER-len(answer)
        if len(tail)>room:
            limit_reason="character_budget"
            tail=tail[:room]
        if tail:
            answer+=tail
            yield {"type":"delta","text":tail}
    if rt.model_identity(c["profile"])!=identity:
        raise RuntimeError("Model identity changed")
    if event.is_set():
        raise Cancelled("Cancelled")
    if limit_reason:
        if trace is not None:
            trace["disposition"]="INCOMPLETE"
        yield {"type":"incomplete","route":kind,"reason":limit_reason,"memory_saved":False,
               "model":payload["model"],"persona":c["persona"],"profile":c["profile"],"model_digest":identity}
        return
    answer=rt.validate_answer(answer)
    count,duration=terminal.get("eval_count"),terminal.get("eval_duration")
    rate=count*1e9/duration if type(count) is int and type(duration) is int and duration>0 else None
    with REGISTRY:
        if event.is_set():
            raise Cancelled("Cancelled")
        if c["memory"] and persist:
            save(c["text"],answer,path,scope(c))
    if trace is not None:
        trace["disposition"]="COMPLETE"
    yield {"type":"done","route":kind,"model":payload["model"],"persona":c["persona"],"profile":c["profile"],"model_digest":identity,"tokens_per_second":rate,"words":brevity.word_count(answer),"memory_saved":c["memory"] and persist}

def compare(c, event):
    """One inference slot, two fresh contexts and the same measurements."""
    if c["boot"] or c["memory"] or c["callbacks"]:
        raise ValueError("Comparison requires a fresh, unsaved prompt")
    rt.model_identity("unhinged")
    observation = context.snapshot() if turn_kind(c)=="telemetry" else None
    results = []
    for profile in ("stock", "unhinged"):
        if event.is_set():
            raise Cancelled("Cancelled")
        parts = []
        for frame in stream(dict(c, profile=profile), event, mode="isolated",
                            observation=observation, persist=False, seed=42, compare_models=True):
            if frame["type"] == "delta":
                parts.append(frame["text"])
            else:
                results.append({**frame, "answer": "".join(parts).strip()})
    return {"results": results, "seed": 42}

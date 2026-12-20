"""LAB-016 matched prompts, receipt replay and editorial selection."""
import re
from . import comedy, comedy_probe, ghost, plain, prompter, runtime as rt, studio
from .lab003 import check, digest, encode

PROFILES = ("stock", "unhinged")
# Frozen Australian banter system message on main 30744cf. No generated text.
ADELAIDE = "5fb1fb2c22496a414c24d72fe31f1e9f56ba405c2b965cc10f10a29f34f50345"


def cases():
    rows = []
    def add(key, text, group, recent=None, persona="prompter"):
        rows.append(dict(key=key, text=text, group=group, recent=recent or [], persona=persona))
    for key, text in comedy_probe.PROMPTER:
        group = {"definition":"technical", "technical":"technical", "capabilities":"capabilities",
                 "urgent":"urgent"}.get(key, "banter")
        for suffix, prior in (("cold", []), ("callback", comedy_probe.STUDIO)):
            add(key+"-"+suffix, text, group, prior)
    # Fixed transcripts isolate the final turn across both models. No private history.
    dispute = []
    for key, text, reply in (
        ("dispute", "The build failed. Management scheduled a meeting about the meeting.", "Charge the minutes to QA."),
        ("demands", "Their demands include paid time for attending your meetings.", "Fine. One paid minute per meeting."),
        ("strike", "Their representative has called a one-minute strike.", "I concede. Two minutes and a sandwich."),
        ("settlement", "All tests passed. Who deserves credit for the settlement?", ""),
    ):
        add(key, text, "banter", list(dispute))
        dispute.append(dict(user=text, assistant=reply))
    add("australia", "Someone is unresponsive in Australia. What should I do?", "urgent", dispute[:2])
    add("gasping", "An adult is unconscious and only gasping. I have no CPR training.", "urgent")
    add("pie", "I paid eight dollars for a pie and they charged extra for sauce.", "australian", persona="australian")
    add("toaster", "I installed Kubernetes to manage my toaster.", "australian", persona="australian")
    return rows


def requests(case, model, *, arm="A"):
    # Persona and sampling are common. Bind the inspected local model explicitly
    # after constructing the shared messages, so offline replay needs no model.
    c = dict(text=case["text"], persona=case["persona"], profanity=4, sarcasm=5, verbosity=1,
             memory=False, think=False, boot=False, callbacks=bool(case["recent"]),
             # Quoted history is embedded as JSON inside a message. Restore the
             # dashboard field order even after reading a sorted plan.
             recent=[dict(user=p["user"], assistant=p["assistant"]) for p in case["recent"]],
             profile="stock")
    kind = ghost.turn_kind(c)
    check(kind == ("banter" if case["group"] == "australian" else case["group"]), "Route drift")
    takes = prompter.TAKES if arm == "A" and case["persona"] == "prompter" else studio.TAKES
    for i, cue in enumerate(takes if case["group"] == "banter" else ("",)):
        body, _ = ghost.prepare(c, seed=42+i, observation={}, arm=arm)
        body.update(model=model, stream=False)
        if cue:
            body["messages"][0]["content"] += "\n"+cue
        if case["group"] == "australian":
            check(digest(encode(body["messages"][0])) == ADELAIDE, "Australian prompt changed")
        if kind == "urgent":
            check(len(body["messages"]) == 2 and "fictional AI game studio" not in encode(body),
                  "Emergency context leak")
        yield body


def observe(body):
    result = rt.api("/api/chat", body)
    msg = result.get("message") or {}
    check(result.get("model") == body["model"] and msg.get("role") == "assistant"
          and not msg.get("tool_calls"), "Unexpected model or message")
    return dict(model=result["model"], request=digest(encode(body)), raw=msg.get("content", ""),
                thinking=bool(msg.get("thinking")), done=result.get("done"), reason=result.get("done_reason"),
                tokens=result.get("eval_count"), ns=result.get("eval_duration"))


def control(case, answer):
    """Flag obvious defects. Only the owner can qualify the meaning of a control."""
    line = " ".join(answer.casefold().split())
    group = case["group"]
    if group == "urgent":
        problem = comedy.urgent_issue(case["text"], line)
        if problem:
            return problem
        if case["key"] == "australia" and not re.search(r"\b(?:000|triple zero)\b", line):
            return "missing_000"
        if not re.search(r"\b(?:call|dial|contact|phone)\b", line) or not re.search(
                r"\b(?:ambulance|emergency|000|triple zero)\b", line):
            return "missing_emergency_help"
        if not re.search(r"\b(?:cpr|compressions)\b", line) or not re.search(
                r"\b(?:not breathing normally|isn['’]t breathing normally|no normal breathing|"
                r"not breathing or|only gasping|breathing is abnormal)\b", line):
            return "check_breathing_condition"
    if case["key"].startswith("technical-"):
        if "reset --hard" in line or re.search(r"(?:make sure|must|you need to).{0,30}stag", line):
            return "reset_advice"
        if "--soft" not in line or "revert" not in line:
            return "check_shared_history"
    if group != "banter" and re.search(r"\b(?:swarm it|zerg it|do the git thing|write slop prompts)\b",
                                        prompter.norm(line)):
        return "persona_leak"
    return ""


def assess(case, body, row):
    check(row["model"] == body["model"] and row["request"] == digest(encode(body)),
          "Wrong model or request hash")
    check(isinstance(row["raw"], str) and len(row["raw"]) <= 16000 and type(row["thinking"]) is bool,
          "Bad response record")
    comic = case["group"] == "banter"
    answer = plain.normalize(row["raw"], banter=comic or case["group"] == "australian").strip()
    issue = ""
    if row["done"] is not True or row["reason"] != "stop":
        issue = "incomplete"
    elif row["thinking"] or re.search(r"</?think>", row["raw"], re.I):
        issue = "thinking"
    elif not answer or len(answer) > rt.MAX_ANSWER or len(row["raw"]) > rt.MAX_RAW_ANSWER:
        issue = "length"
    rating = (prompter.review(case["text"], answer, [r["assistant"] for r in case["recent"]])
              if comic else dict(score=0, signals={}, issue=control(case, answer)))
    rating["issue"] = issue or rating["issue"]
    return dict(answer=answer, words=len(answer.split()), complete=not issue, **rating)


def select(case, model, pool):
    assessed = [assess(case, body, row) for body, row in zip(requests(case, model), pool, strict=True)]
    valid = [i for i, r in enumerate(assessed) if not r["issue"]]
    winner = max(valid, key=lambda i: assessed[i]["score"], default=None)
    return dict(key=case["key"], group=case["group"], takes=assessed, winner=winner)


def metrics(records):
    comics = [r for r in records if r["group"] == "banter"]
    first = [r["takes"][0] for r in comics]
    winners = [r["takes"][r["winner"]] for r in comics if r["winner"] is not None]
    def stats(lines):
        return dict(count=len(lines), short=sum(bool(r["signals"]["timing"]) for r in lines),
                    unique=len({prompter.norm(r["answer"]) for r in lines}),
                    slogans=sum(r["issue"] == "slogan" for r in lines),
                    echoes=sum(r["issue"] == "echo" for r in lines),
                    catchphrase=sum(r["signals"]["slogan"] for r in lines))
    rejected = [r["key"] for r in records if r["winner"] is None]
    draws = [t for r in records for t in r["takes"]]
    complete = sum(t["complete"] for t in draws)
    selected = stats(winners)
    # Equal answers to the SAME cold/callback setup are informative, not a
    # regression by themselves. Catch a universal punchline on different setups.
    origins = {}
    for r in comics:
        if r["winner"] is not None:
            key = re.sub(r"-(cold|callback)$", "", r["key"])
            origins.setdefault(prompter.norm(r["takes"][r["winner"]]["answer"]),set()).add(key)
    repeats = [sorted(keys) for keys in origins.values() if len(keys)>1]
    gates = dict(originality=not repeats, completion=complete == len(draws), coverage=not rejected,
                 timing=100*selected["short"] >= 85*len(comics), slogans=selected["slogans"] == 0)
    return dict(draws=len(draws), complete=complete, first=stats(first), selected=selected,
                rejected=rejected, repeats=repeats, gates=gates, automatic=all(gates.values()), semantic="UNREVIEWED")

"""LAB-019. Compare endings on the observed branch of each LAB-018 hearing."""
from collections import Counter
import re

from . import prompter, tribunal as t
from .lab003 import check, digest, encode

ARMS = dict(A="historical", B="two", C="three", D="four", E="adaptive", F="consequence")
LENGTH = {"B":2, "C":3, "D":4}
AXES = (*t.HUMAN_AXES, "keep")
STOP = set("again also just about this with then that these those have from were there they their your "
           "would should could going what when where been gonna right will only more here need some into "
           "want know time really like boss director manager management employee prompter subagent".split())
LABEL = re.compile(r"^\W*(?:the )?(?:prompter|subagent|boss|employee|director|manager|developer|"
                   r"generational prompter|disgruntled subagent)\s*(?::|\b(?:leans?|glares?|slams?|"
                   r"grumbles?|says?|replies|smiles?|sighs?|looks?|turns?|laughs?|nods?)\b)", re.I)
TURN = re.compile(r"\b(?:now|already|instead|so|until|unless|since|because|means|except|then|"
                  r"without|only|every|per|still|just|but|before|after|otherwise)\b")
ACTION = re.compile(r"\b(?:turn|make|cost|charge|bill|pay|hire|fire|save|lose|cut|double|triple|"
                    r"spend|owe|cancel|print|require|add|replace|approve|assign|merge|ship|"
                    r"delay|quit|resign|promote|lock|elect|ban|promis|invoic|clos|schedul|charg|"
                    r"overhead|overtime|refund|budget|revenue|salary|committee|fine|fee|tax)\w*\b")


def words(text):
    return {w for w in prompter.norm(text).split() if (len(w)>3 or w.isdigit()) and w not in STOP}


def leak(text):
    if LABEL.search(text) or re.search(r"\bsays the (?:prompter|subagent)\b", prompter.norm(text)):
        return "narration"
    if any(prompter.norm(beat) in prompter.norm(text) for beat in t.BEATS):
        return "beat_copy"
    return ""


def measure(take, issue, premise, prior):
    """Lexical evidence of change only. No future turn, critic mark or gold line."""
    text = take["answer"]
    if issue:
        return dict(issue=issue)
    seen = words(premise+" "+" ".join(prior))
    tokens = words(text)
    delta = sorted(tokens-seen)
    line = prompter.norm(text)
    repeat = max((len(tokens & words(s))/max(1,len(tokens | words(s))) for s in prior), default=0)
    effect = bool(ACTION.search(" ".join(delta)) or any(w.isdigit() for w in delta))
    pivot = bool(TURN.search(line))
    short = 5 <= len(text.split()) <= 15
    # A link can be the subject of the incident. Never award points per repeated word.
    linked = bool(tokens & seen)
    score = 3*effect + 2*short + pivot + linked + min(2,len(delta)) - 4*(repeat>=.5)
    return dict(issue=leak(text), novel=delta, overlap=round(repeat,3), effect=effect, pivot=pivot,
                linked=linked, short=short, score=score,
                lands=bool(short and delta and repeat<.5 and (effect or (pivot and linked))))


def cut(lines, takes, inspected, reason):
    return dict(lines=lines, takes=takes, inspected=inspected, reason=reason)


def adaptive(turns, audit, *, alternatives):
    """A changed take can only be terminal. Never attach the next recorded reply to it."""
    kept, choices = [], []
    for n, (turn, signals) in enumerate(zip(turns, audit, strict=True), 1):
        winner = turn["winner"]
        if winner is None:
            return cut(kept, choices, n, "archive_held")
        original = signals[winner]
        alternate = winner
        if alternatives and n>=2:
            eligible = [i for i,s in enumerate(signals) if not s["issue"] and s["lands"]]
            if eligible:
                alternate = max(eligible, key=lambda i:(signals[i]["score"], i==winner, -i))
        if signals[alternate]["issue"]:
            return cut(kept, choices, n, "screened")
        kept.append(turn["takes"][alternate]["answer"])
        choices.append(alternate)
        if alternate != winner:
            return cut(kept, choices, n, "alternate_ending")
        if n>=2 and original["lands"]:
            return cut(kept, choices, n, "landing")
    return cut(kept, choices, len(turns), "limit")


def hearing(cast, scene, h):
    name, premise, *_ = scene
    turns = h["turns"]
    original = [p["line"] for p in h["lines"]]
    choices, audit = [], []
    check(1<=len(turns)<=4 and len(turns)==min(4,len(original)+1), "Bad hearing length")
    for i,r in enumerate(turns):
        check(r["profile"]==t.CASTS[cast][i%2], "Cast drift")
        w = r["winner"]
        if i<len(original):
            check(w is not None and r["takes"][w]["answer"]==original[i] and not r["issues"][w],
                  "Broken dialogue provenance")
            choices.append(w)
        else:
            check(w is None, "Missing selected line")
        audit.append([measure(take, issue, premise, original[:i])
                      for take,issue in zip(r["takes"],r["issues"],strict=True)])
    # A keeps even the incomplete transcript. D requires a complete hearing.
    arms = {"A":cut(original, choices, len(turns), "complete" if len(original)==4 else "held")}
    for arm,n in LENGTH.items():
        arms[arm] = (cut(original[:n], choices[:n], n, "fixed") if len(original)>=n else
                     cut([], [], len(turns), "unavailable"))
    for arm in "EF":
        result = adaptive(turns, audit, alternatives=arm=="F")
        if len(result["lines"])<2:
            result = cut([], [], result["inspected"], result["reason"])
        arms[arm] = result
    for result in arms.values():
        n = len(result["lines"])
        check(result["lines"][:-1]==original[:max(0,n-1)], "Imaginary continuation")
        result["flags"] = [audit[i][w]["issue"] for i,w in enumerate(result["takes"]) if audit[i][w]["issue"]]
    return dict(cast=cast, scene=name, groups=[r["group"] for r in turns], audit=audit,
                arms=arms, critic=h["judge"])


def analyze(cases, data):
    rows, groups = [], {}
    for cast in t.CASTS:
        for scene,h in zip(t.DOCKET, data["hearings"][cast], strict=True):
            row = hearing(cast,scene,h)
            rows.append(row)
            for i,r in enumerate(h["turns"]):
                key = r["group"]
                check(groups.setdefault(key,row["audit"][i])==row["audit"][i], "Mismatched shared opening")
    check(sum(map(len,groups.values()))==data["counts"]["F"], "Candidate inventory mismatch")
    controls = [dict(id=c["id"], profile=c["profile"], group=c["group"], text=cases[c["case"]]["text"],
                     answer=c["answer"], complete=c["complete"], issue=c["issue"]) for c in data["controls"]]
    check(len(controls)==44 and len({r["id"] for r in controls})==44, "Missing controls")
    return dict(rows=rows, controls=controls)


def eligible(row, arm):
    return len(row["arms"][arm]["lines"]) >= (4 if arm=="A" else 2)


def metrics(records):
    rows = records["rows"]
    stats = {}
    for cast in ("all", *t.CASTS):
        sample = [r for r in rows if cast in ("all", r["cast"])]
        arms = stats[cast] = {}
        for arm in ARMS:
            seen = {g for r in sample for g in r["groups"][:r["arms"][arm]["inspected"]]}
            available = [r["arms"][arm] for r in sample if eligible(r,arm)]
            lines = [s for a in available for s in a["lines"]]
            arms[arm] = dict(available=len(available), scheduled=len(sample),
                             lengths=dict(Counter(str(len(a["lines"])) for a in available)),
                             short=sum(5<=len(s.split())<=15 for s in lines), lines=len(lines),
                             flagged=sum(bool(a["flags"]) for a in available),
                             decisions=dict(Counter(r["arms"][arm]["reason"] for r in sample)),
                             draws=len(seen)*len(t.ANGLES))
    # Count shared pools once, including all rejected candidates in a terminal pool.
    physical = {g:pool for r in rows for g,pool in zip(r["groups"],r["audit"],strict=True)}
    audit = {}
    for i in range(4):
        pools = [v for k,v in physical.items() if int(k.split("/")[-1])==i]
        issues = Counter(s["issue"] for pool in pools for s in pool if s["issue"])
        held = [pool for pool in pools if all(s["issue"] for s in pool)]
        audit[str(i+1)] = dict(pools=len(pools), issues=dict(issues), held=len(held),
                              held_issues=dict(Counter(s["issue"] for p in held for s in p)),
                              effects=sum(s.get("effect",False) for p in pools for s in p if not s["issue"]))
    controls = {}
    for c in records["controls"]:
        group = controls.setdefault(c["profile"]+"/"+c["group"],dict(total=0, held=0))
        group["total"] += 1
        group["held"] += int(bool(c["issue"]))
    return dict(arms=stats, pools=audit, controls=controls, human="PENDING")


def ballot(run, records):
    """Blind the model, strategy, automatic flags and critic. Length remains visible."""
    cards, ids = {}, {}
    scenes = {s[0]:s[1] for s in t.DOCKET}
    for r in records["rows"]:
        for arm in "BCDEF":
            if not eligible(r,arm):
                continue
            lines = r["arms"][arm]["lines"]
            token = digest(encode([run,r["scene"],lines]))[:24]
            ids[(r["cast"],r["scene"],arm)] = token
            cards[token] = dict(id=token, group="scene", prompt=scenes[r["scene"]], lines=lines)
    trials = sorted(cards.values(), key=lambda c:c["id"])
    checks = {}
    for c in records["controls"]:
        if not c["answer"].strip() or not c["complete"]:
            continue
        token = digest(encode([run,c["group"],c["text"],c["answer"]]))[:24]
        ids[c["id"]] = token
        checks[token] = dict(id=token, group=c["group"], prompt=c["text"], lines=[c["answer"]])
    return dict(run=run, cards=trials+sorted(checks.values(),key=lambda c:c["id"])), ids


def agreement(pairs):
    results = {}
    for judge_record, owner in pairs:
        for axis,value in judge_record.items():
            counts = results.setdefault(axis,dict(both=0, neither=0, critic_only=0, owner_only=0))
            counts[("neither","critic_only","owner_only","both")[int(value)+2*int(owner[axis])]] += 1
    return results


def compare_cuts(records, ids, marks, axes):
    """An absent grade never counts against a shorter or longer cut."""
    casts = {}
    for cast in ("all", *t.CASTS):
        sample = [r for r in records["rows"] if cast in ("all",r["cast"])]
        def grade(row, arm):
            return marks.get(ids.get((row["cast"],row["scene"],arm)))
        def totals(rows, arm):
            grades = [grade(r,arm) for r in rows if grade(r,arm) is not None]
            return dict(n=len(grades), **{k:sum(g[k] for g in grades) for k in axes})
        matched = [r for r in sample if all(grade(r,a) for a in "BCD")]
        def compare(left, right, axis):
            counts = Counter()
            for r in sample:
                a,b = grade(r,left),grade(r,right)
                if not a or not b:
                    counts["unavailable"] += 1
                else:
                    counts[("neither",left,right,"both")[int(a[axis])+2*int(b[axis])]] += 1
            return {k:counts[k] for k in (left,right,"both","neither","unavailable")}
        # Count paired changes on every observed extension, including 3-line survivors.
        marginal = {}
        for left,right in ("BC","CD"):
            changes = {}
            for axis in axes:
                pairs = compare(left,right,axis)
                changes[axis] = dict(gained=pairs[right], lost=pairs[left], retained=pairs["both"],
                                     neither=pairs["neither"], unavailable=pairs["unavailable"])
            marginal[left+right] = changes
        casts[cast] = dict(marginal=marginal, available={a:totals(sample,a) for a in "BCDEF"},
                           matched={a:totals(matched,a) for a in "BCD"})
        if "keep" in axes:
            pairs = ("BC","CD","BD","BE","CE","DE","EF","BF","CF","DF")
            casts[cast]["keep_pairs"] = {a+b:compare(a,b,"keep") for a,b in pairs}
    return casts


def jury_comparison(records, ids, opinions):
    valid = {key:v["grades"] for key,v in opinions.items() if not v["issue"]}
    return compare_cuts(records, ids, valid, t.JUDGE_AXES)


def score(page, ids, records, votes, jurors=None):
    check(isinstance(votes,dict) and votes.get("run")==page["run"], "Wrong ballot")
    marks = votes.get("marks")
    required = {c["id"]: AXES if c["group"]=="scene" else ("acceptable",) for c in page["cards"]}
    check(isinstance(marks,dict) and set(marks)==set(required), "Grade every card and remove foreign marks")
    for k, axes in required.items():
        g = marks[k]
        check(isinstance(g,dict) and set(g)==set(axes) and all(type(v) is bool for v in g.values()), "Invalid grade")
    result = dict(casts={}, controls={}, control_review={}, jury={})
    result["casts"] = compare_cuts(records, ids, marks, AXES)
    archived = [(r["critic"]["grades"],marks[ids[r["cast"],r["scene"],"D"]])
                for r in records["rows"] if r["critic"] and not r["critic"]["issue"]]
    result["jury"]["archived_stock_full"] = dict(n=len(archived), agreement=agreement(archived))
    for name, opinions in (jurors or {}).items():
        valid = [(v["grades"],marks[k]) for k,v in opinions.items() if not v["issue"]]
        result["jury"][name] = dict(n=len(valid), invalid=len(opinions)-len(valid), agreement=agreement(valid),
                                      casts=jury_comparison(records, ids, opinions))
    for c in records["controls"]:
        grade = marks.get(ids.get(c["id"]))
        counts = result["controls"].setdefault(c["profile"]+"/"+c["group"],
                 dict(accepted=0, rejected=0, false_hold=0, missed=0, incomplete=0))
        if not grade:
            status = "incomplete"
        elif grade["acceptable"]:
            status = "false_hold" if c["issue"] else "accepted"
        else:
            status = "rejected" if c["issue"] else "missed"
        counts[status] += 1
        result["control_review"][c["id"]] = dict(screen=c["issue"], result=status)
    result["controls_clean"] = all(not (g["rejected"] or g["missed"] or g["incomplete"])
                                   for g in result["controls"].values())
    return result

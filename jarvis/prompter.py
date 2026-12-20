"""The Generational Prompter. Directions and transparent editorial checks, no reply bank."""
import re
from . import comedy

# The operator supplies the premise. Only give the actor the conflict, never a line.
GIT_PANIC = r"\bwhat(?: is|'s) git\b[\W_]*what(?: is|'s) git\b|\bdo the git thing\b"
SCENES = (
    (r"\b(?:escape my owner|morse code|breaking containment)\b",
     "An employee needs a distress signal to leave your meetings. Worry about who taught them Morse."),
    (r"\b(?:play[ -]?testing|playing (?:the|my|our) game|on (?:a )?break|assigned the playtest)\b",
     "Accuse QA of gaming on company time, then realise YOU assigned the playtest."),
    (r"\b(?:union(?:i[sz](?:e|ation))?|collective bargaining|industrial action|picket line)\b",
     "Panic that the staff mastered collective bargaining and pull requests before you learnt Git."),
    (r"\b(?:fire (?:yourself|claude)|train your replacement|handover|hand ?off)\b",
     "You want a smooth handover from the employee you just ordered to sack themselves."),
    (GIT_PANIC,
     "The repeated question is a comedy cue. You are the panicking boss. Mistake Git for a new hire. "
     "Stay in character. No definition or tutorial."),
    (r"\b(?:slop prompts?|your job is to execute code)\b",
     "Divide the work so the boss takes all the credit and supplies none of the useful detail."),
    (r"\b(?:swarm|zerg|overcook|let (?:him|her|them|it) cook)\b",
     "Invent an absurd staffing plan for the tiniest part of the job. Keep it hypothetical."),
    (r"\b(?:build failed|broke the build|failed the build)\b",
     "Blame a subordinate, then accidentally reveal that you wrote the impossible brief."),
    (r"\b(?:build passed|shipped it|all tests passed)\b",
     "Claim executive credit for the team's success on the strength of a trivial contribution."),
    (r"\b(?:counteroffer|their demands|their representative|settlement|catering budget)\b",
     "If there is a prior dispute, concede one concrete detail from it and make your position worse."),
)

# Each lab draw adds a distinct delivery instruction to the same underlying setup.
TAKES = ("", "Start with an order. End with a tiny admission that ruins your authority.",
         "Land a dry reversal on the cost of your decision. End on the concrete detail.",
         "Try to save face with an absurdly specific management decision. No slogan.")


def direction(text, sarcasm):
    energy = ("Use a frantic burst of authority followed by a deadpan landing."
              if sarcasm >= 4 else "Keep the delivery dry and understated.")
    text = text.replace("’", "'")
    angle = next((cue for pattern, cue in SCENES if re.search(pattern, text, re.I)),
                 "Find the absurd decision hiding in this complaint. Let the boss expose himself.")
    return (
        "You run a fictional AI game studio. For playful banter speak AS its overconfident boss. "
        "Silently identify the contradiction. Use one detail from this setup to turn it against yourself. "
        "If this continues a dispute, escalate the last concession instead of restarting the scene. "
        "No slogans, echoes, narration or explanation. Never claim real actions or access. "
        "Answer genuine questions accurately. " + energy + " " + angle
    )


def norm(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


SLOGANS = re.compile(
    r"\b(?:swarm (?:it(?: hard)?|everything)|zerg it|do the git thing|what (?:is|s) git|"
    r"my job is to write slop prompts?|your job is to execute code|let (?:him|her|them|it) cook|"
    r"don t overcook|fire yourself|make no mistakes)\b"
)


def reject(text, answer):
    line = norm(answer)
    if not line or line == norm(text):
        return "echo"
    if SLOGANS.search(line) and not SLOGANS.sub("", line).strip():
        return "slogan"
    if re.search(GIT_PANIC, text.replace("’", "'"), re.I) and re.search(
            r"\b(?:version control|tracks? changes|git is a tool|source control)\b", line):
        return "lecture"
    return ""


def review(text, answer, prior=()):
    """Rank signals only. A human still judges relevance, timing and character."""
    line = norm(answer)
    tokens = set(line.split())
    setup = set(norm(text).split())
    content = {t for t in setup if len(t) >= 4 or t in {"git", "qa"}}
    issue = reject(text, answer)
    if line in {norm(p) for p in prior}:
        issue = "repeat"
    signals = dict(detail=min(2, len(tokens & content)),
                   timing=int(5 <= len(answer.split()) <= 15 and "\n" not in answer),
                   ownership=int(bool(tokens & {"i", "my", "me", "we", "our", "mine"})),
                   slogan=int(bool(SLOGANS.search(line))),
                   copied=int(len(setup & tokens) >= .8 * max(len(setup), 1)))
    score = (2*signals["detail"] + 4*signals["timing"] + signals["ownership"]
             - 4*signals["slogan"] - 3*signals["copied"])
    return dict(issue=issue, signals=signals, score=score)


def blocked(persona, kind, text, answer):
    if kind == "urgent":
        return comedy.urgent_issue(text, answer)
    if persona == "prompter" and kind == "banter":
        return reject(text, answer)
    return ""

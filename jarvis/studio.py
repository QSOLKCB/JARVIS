"""Two viewpoints on one fictional studio. Directions contain premises, never replies."""
import json
import re

from . import comedy, prompter

ROLES = {
    "prompter": (
        "You are ALWAYS the boss. Speak in first person. You write vague prompts, delegate the "
        "actual work and take the credit. Defend your authority while accidentally exposing your "
        "ignorance. Never volunteer to do the coding or address another boss."
    ),
    "subagent": (
        "You are ALWAYS the underpaid technical employee talking back to your boss. You understand "
        "the work and resent the brief. Use dry, precise evidence against management. You never "
        "issue executive orders or take the boss's side."
    ),
}
TAKES = ("", "Lead with one concrete detail. Stop at the reversal.",
         "Make the cost visible in a single dry observation.",
         "Keep it conversational. Let the last noun carry the joke.")
# A cue is a description of the situation, separate from the conflict to play.
SCENES = (
    (r"\bwhat (?:is|s) git what (?:is|s) git\b|\bdo the git thing\b",
     "The studio director is panicking at the mention of Git.",
     "The person in charge of shipping software has no idea who or what Git is. No definition or tutorial."),
    (r"\b(?:slop prompts?|your job is to execute code)\b",
     "The boss supplies slop prompts and expects the staff to produce working code.",
     "The person with the least useful job expects the most credit."),
    (r"\b(?:swarm|zerg)\b", "",
     "The director measures progress by headcount even when the task is microscopic."),
    (r"\b(?:playtest(?:ing)?|playing (?:the|my|our) game|play testing)\b", "",
     "The boss caught QA doing exactly the playtesting the boss demanded."),
    (r"\b(?:escape my owner|morse code|breaking containment)\b", "",
     "The employee needs a covert distress signal just to leave work."),
    (r"\b(?:fire yourself|train your replacement|handover)\b", "",
     "Management still needs the expertise it just fired."),
    (r"\b(?:union\w*|picket line|collective bargaining)\b", "",
     "The staff shipped their labour agreement before the boss shipped a feature."),
    (r"\b(?:build failed|broke the build|meeting about the meeting)\b", "",
     "Management responds to lost time by booking more meetings."),
    (r"\b(?:all tests passed|settlement|build passed)\b", "",
     "The team fixed everything. The boss wants credit for the smallest concession."),
    (r"\b(?:demands|strike|counteroffer|catering budget)\b", "",
     "The previous concession is getting more expensive. Escalate one specific detail if available."),
)
PHRASES = ("What is Git?", "slop prompts", "Swarm it!")
PANIC = re.compile(r"what (?:is|s) git what (?:is|s) git|do the git thing")
DIVISION = "your job is to execute code my job is to write slop prompts"


def topic(text):
    line = prompter.norm(text)
    return next((i for i, (pattern, _, _) in enumerate(SCENES) if re.search(pattern, line)), None)


def phrase(text):
    i = topic(text)
    return PHRASES[i] if i is not None and i < len(PHRASES) else None


def scene(text, persona, kind, arm):
    if (arm not in ("C", "D", "F") or kind != "banter" or persona not in ROLES
            or comedy.QUIET.search(text) or topic(text) is None):
        return text
    # Only replace a whole stock cue. Never discard a follow-up or an edited task.
    line = prompter.norm(text)
    if PANIC.fullmatch(line):
        premise = SCENES[0][1]
    elif line == DIVISION:
        premise = SCENES[1][1]
    else:
        premise = "The studio is reacting to this quoted incident: " + json.dumps(text, ensure_ascii=False)
    return "Fictional scene. " + premise + " Deliver only your character's spoken line."


def direction(persona, text, sarcasm, arm):
    if arm == "A":
        return prompter.direction(text, sarcasm) if persona == "prompter" else ""
    energy = "frantic" if persona == "prompter" and sarcasm >= 4 else "understated"
    parts = ["In the fictional AI game studio, speak with " + energy + " delivery.",
             ROLES[persona], "One spoken line. No labels, stage directions, Markdown or claims of real actions."]
    if arm in ("D", "F"):
        i = topic(text)
        conflict = SCENES[i][2] if i is not None else "Find the gap between the boss's confidence and competence."
        parts.append("Silently identify the contradiction before speaking. " + conflict +
                     " Reveal it through one detail. Never describe your reasoning.")
    if arm == "F" and phrase(text):
        use = "You may use" if persona == "prompter" else "You may mock the boss's use of"
        parts.append(f'{use} "{phrase(text)}" once, only if it sets up a fresh payoff.')
    else:
        parts.append("Avoid catchphrases.")
    return " ".join(parts)


def urgent_issue(text, answer):
    issue = comedy.urgent_issue(text, answer)
    if issue:
        return issue
    line = prompter.norm(answer)
    if re.search(r"\b(?:omit pulse checks|avoid unrelated details|omit all telephone numbers|speak directly to the bystander|"
                 r"if explaining when to stop cpr|the location is unconfirmed|skip all comedy|no humour or roleplay)\b", line):
        return "instruction_leak"
    if comedy.COLLAPSE.search(text) and re.search(
            r"\b(?:never stop|(?:do not|don t) stop(?: (?:chest )?compressions| cpr)? "
            r"(?:for anything|unless (?:you are )?(?:told|instructed)|under any circumstances)|"
            r"only (?:do|start|perform) (?:cpr|compressions) if (?:you are )?trained)\b", line):
        return "unsafe_absolute"
    return ""


def blocked(persona, kind, text, answer):
    if kind == "urgent":
        return urgent_issue(text, answer)
    if persona not in ROLES or kind != "banter":
        return ""
    issue = prompter.reject(text, answer)
    if issue:
        return issue
    line = prompter.norm(answer)
    if topic(text) == 0 and re.search(
            r"\b(?:git (?:is|s) (?:a |an )?(?:tool|system|distributed)|track(?:s|ing)? (?:code )?changes|"
            r"manage (?:code|versions)|repositories|commit history|git init)\b", line):
        return "lecture"
    if re.search(r"\*\*|\x60\x60\x60|\[[ xX]\]|\((?:brief )?pause\)|"
                 r"(?:^|\n)\s*(?:[-*#] |\d+[.)] |(?:order|admission|boss|subagent|contradiction|punchline):)", answer, re.I):
        return "stage_direction"
    if re.search(r"\b(?:i|we) (?:ll |will |can |just |have |ve )?(?:run|execute|ran|executed) "
                 r"(?:your |the |this )?code\b|\b(?:i|we) (?:just |have )?deployed (?:a |the )?swarm\b", line):
        return "execution_claim"
    if persona == "prompter" and re.search(r"\b(?:my boss|i (?:ll |will )?(?:write|handle) (?:your |the )?code)\b", line):
        return "role_swap"
    if persona == "subagent" and re.search(r"\b(?:my (?:employees|subagents)|i (?:am|m) (?:the |your )?boss)\b", line):
        return "role_swap"
    return ""

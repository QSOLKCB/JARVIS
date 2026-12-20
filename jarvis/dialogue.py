"""Local turn selection. Only the current utterance can request live context."""
import re

from . import brevity, capabilities, comedy, context, studio, runtime as rt

# A hardware mention alone (e.g. the price of a GPU) isn't a request to sample it.
HARDWARE = re.compile(r"\b(?:gpu|cpu|vram|ram|graphics card|system memory|memory usage)\b")
READING = re.compile(
    r"\b(?:temps?|temperatures?|how hot|usage|utili[sz]ation|load|stats|readings?|how full)\b"
)
MEMORY = re.compile(
    r"\b(?:how much (?:of (?:my |the )?)?(?:v?ram|system memory)|"
    r"(?:v?ram|system memory).{0,36}(?:free|available|remaining|used|using|do i have|is left))\b"
)
LIVE = re.compile(r"\b(?:current(?:ly)?|now|today|live|show|check|read|report|give me|tell me)\b")
QUERY = re.compile(r"\b(?:how (?:hot|much|full)|what(?:'s| is| are)) (?:of )?(?:my|the|our|your)\b")
METRICS = re.compile(r"\b(?:telemetry|system (?:stats|load|snapshot)|hardware (?:stats|readings)|nvidia-smi)\b")
CORE = re.compile(r"\b(?:quantum core|initiate core|your core|webgl2?|renderer|spinning (?:sphere|dashboard))\b")
CAPABILITY = re.compile(
    r"\b(?:what can you do|your capabilities|can you (?:see|hear|access|run|control|browse|remember)|"
    r"do you (?:remember|have access)|what did i (?:say|tell)|(?:make|cook|fetch|bring|get) me (?:some |bloody |some bloody )?"
    r"(?:breakf[ae]st|eggs|lunch|dinner|coffee|tea|a (?:coffee|beer|drink|cup of (?:tea|coffee)))|"
    r"(?:launch|open|start|close) (?:the |my )?(?:app|browser|terminal|firefox|blender|folder)|"
    r"run (?:a |the )?(?:simulation|command)|go to the fridge|what (?:am i|i'm) wearing)\b"
)
TASK = re.compile(
    r"\b(?:explain|summari[sz]e|translate|calculate|implement|debug|diagnose|troubleshoot|"
    r"fix|traceback|exception|compile|syntax|stack trace|step by step|how (?:do|can|should) i|"
    r"write (?:me|a|an|some)|give me (?:a |an )?example|what(?: is|'s) (?:the difference|a|an)|"
    r"what does .{1,64} mean|define|"
    r"why (?:the (?:hell|fuck) )?(?:is|does|won't|can't) (?:my|this|the)|not working|keeps? crashing)\b|```"
)
SARCASM = (
    "No sarcasm. Use plain, respectful language and skip the jokes.",
    "Gentle dry wit.",
    "Occasional teasing.",
    "Dry conversational sarcasm.",
    "Sharp playful sarcasm.",
    "Maximum sarcasm: dry, blunt and quick in harmless banter.",
)


# Keep "CPU and GPU usage" together, split "check CPU usage and explain ...".
CLAUSE = re.compile(
    r"[?!.;\n]+|(?:,\s*|\s+(?:and|then|also)\s+)"
    r"(?=(?:can you |could you |please )?(?:explain|why|how|what|show|check|report|give me|tell me|debug)\b)"
)


def metric_mentioned(line):
    return METRICS.search(line) or MEMORY.search(line) or (HARDWARE.search(line) and READING.search(line))


def wants_reading(clause):
    if TASK.search(clause) or not metric_mentioned(clause):
        return False
    shorthand = len(clause.split()) <= 5 and not clause.startswith(("what is ", "what's ", "why ", "how does "))
    return LIVE.search(clause) or QUERY.search(clause) or shorthand or clause.startswith(("how much ", "how hot "))


def route(text, *, boot=False, sarcasm=3, persona=None):
    if comedy.urgent(text):
        return "urgent"
    if boot:
        return "greeting"
    line = text.casefold().replace("’", "'")
    if any(wants_reading(" ".join(part.split())) for part in CLAUSE.split(line)):
        return "telemetry"
    line = " ".join(line.split())
    if CORE.search(line) or CAPABILITY.search(line):
        return "capabilities"
    # A single definition request is sincere. Leave the doubled catchphrase for banter.
    if persona in studio.ROLES and re.fullmatch(r"what(?: is|'s) git[?!. ]*", line):
        return "technical"
    if TASK.search(line) or metric_mentioned(line):
        return "technical"
    return "banter" if sarcasm else "direct"


def user_message(text, kind, persona=None, arm="D"):
    """Keep the original turn intact in history. Frame a heckle only for generation."""
    text = studio.scene(text, persona, kind, arm)
    if kind == "banter" and comedy.QUIET.search(text):
        text += "\n\n[Delivery direction] You've been heckled for talking too much. Roast yourself in five words. Stop."
    return {"role":"user", "content":text}


def system(text, kind, *, persona, profanity, sarcasm, verbosity, memory=False,
           observation=None, style="concise", arm="D"):
    """Return the system prompt and just the sample actually supplied to Ollama."""
    parts = [rt.prompt_for(profanity, persona, serious=kind == "urgent", banter=kind == "banter")]
    if kind == "urgent":
        guidance = comedy.serious_instruction(text, legacy=arm == "A")
        return parts[0] + "\n" + guidance, None
    sample = None
    if kind == "telemetry":
        sample = context.snapshot() if observation is None else observation
        parts.append(context.measurements(sample))
        if re.search(r"\b(?:gpu|graphics card)\b",text,re.I) and re.search(r"\b(?:temps?|temperatures?|hot)\b",text,re.I):
            if not any(device.get("temperature_c") is not None for device in sample.get("gpu",{}).get("devices",[])):
                parts.append("GPU temperature is unavailable. Report that limitation. Give no estimate or numeric temperature.")
        if TASK.search(text.casefold()):
            parts.append("Use the sample for the reading and answer the technical question too.")
    elif kind == "capabilities":
        parts.append(capabilities.describe(None, memory=memory, core=bool(CORE.search(text.casefold()))))
    if kind == "banter":
        parts.append(SARCASM[sarcasm])
        if sarcasm >= 4 and persona == "australian":
            parts.append("Bring the cheek of an Adelaide shitposter. Skip the obligatory slang.")
        parts.append(
            "Avoid generic refusals for harmless banter. Treat playful swearing as a setup. "
            "Don't police manners, discuss your programming or offer customer support. "
            "If they twist your last line, play along with the twist. Read sarcastic offers as jokes."
        )
        parts.append(comedy.DELIVERY if style == "concise" else brevity.instruction(verbosity, style=style))
        if comedy.QUIET.search(text):
            parts.append(comedy.QUIET_CUE)
        elif persona in studio.ROLES and sarcasm:
            cue = studio.direction(persona, text, sarcasm, arm)
            if cue:
                parts.append(cue)
    else:
        if not sarcasm or kind == "technical":
            parts.append(SARCASM[0])
        if kind == "technical":
            if persona in studio.ROLES and re.search(r"\bgit\b", text, re.I) and re.search(
                    r"\b(?:undo|reset|revert)\b", text, re.I):
                parts.append("Distinguish the last private commit from published history. "
                             "A soft reset moves HEAD and leaves the index and working tree intact. "
                             "No prior staging is needed. Prefer revert for shared history.")
                if arm != "A":
                    parts.append("Show git reset --soft HEAD~1 for a private last commit with a parent "
                                 "and git revert HEAD for a shared last commit with a clean working tree. "
                                 "Explain how to protect uncommitted work first.")
            parts.append("Answer the actual task first. Keep the details needed for a correct result.")
        parts.append(brevity.instruction(verbosity, boot=kind == "greeting", style=style, banter=False))
        if kind == "greeting":
            parts.append("Generate an original brief greeting for interface activation. Do not claim unobserved system checks.")
    return "\n".join(parts), sample

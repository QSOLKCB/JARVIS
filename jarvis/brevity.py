"""Soft conversational length targets; never cut a completed answer to fit."""
BASELINE = (
    "One brief sentence.",
    "Concise spoken answer.",
    "Moderately detailed spoken answer.",
)
TARGETS = (
    "Brief mode: for casual conversation aim for 5–15 words.",
    "Conversational mode: for ordinary conversation aim for 15–35 words.",
    "Detailed mode: aim for 50–150 words when an explanation is warranted.",
)
RULES = (
    "Brevity is the soul of wit. For greetings, playful insults and banter, "
    "deliver one sharp comeback and stop, even in detailed mode. "
    "Never explain your own jokes. Omit unnecessary introductions, closing "
    "remarks, repeated points and routine offers of further assistance. "
    "These word ranges are targets, not hard limits; respect explicit requests "
    "for more or less detail. For technical questions, give enough detail to be "
    "correct. For serious or urgent situations, put actionable guidance first "
    "and use as many words as necessary; safety and accuracy override brevity."
)

def validate(level,style):
    if type(level) is not int or not 0 <= level <= 2:
        raise ValueError("Invalid verbosity")
    if style not in ("concise","baseline"):
        raise ValueError("Invalid brevity profile")

def instruction(level,*,boot=False,style="concise"):
    validate(level,style)
    if style=="baseline":
        return BASELINE[level]
    text=TARGETS[level]+" "+RULES
    if boot:
        text+=" For an ordinary boot greeting, aim for one line of 5–15 words."
    return text

def budget(level,think,*,style="concise"):
    validate(level,style)
    if type(think) is not bool:
        raise ValueError("Invalid thinking setting")
    if think:
        return (512,768,1024)[level]
    # A short-answer preference is not a reason to cut off emergency advice.
    return ((96,240,480) if style=="baseline" else (240,240,480))[level]

def word_count(text):
    """Whitespace-delimited words, a descriptive metric, not a quality score."""
    return len(text.split())

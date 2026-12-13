"""Conservative conversational presentation, never a semantic rewrite."""
import re

# A bounded, chunk-independent filter. Preserve interior operators and standalone
# multiplication, identifiers, punctuation, and fenced/inline code verbatim.
CUE = re.compile(r"\*{1,2}(?:ahem|sighs?|snaps fingers|clears throat|chuckles|laughs|rolls eyes)[ \t]{0,4}[.!…]?\*{1,2}",re.I)
UNIT = re.compile(r"\s+|[^\s]+")
LEADING = re.compile(r"^\*{1,3}(?=[^\W\d_])")
TRAILING = re.compile(r"(?<=[^\W\d_]|[.,!?;:'’\"”])\*{1,3}(?=[.,!?;:'’\"”]*$)")

class PlainStream:
    def __init__(self):
        self.pending=""
        self.code=False

    def feed(self,text,final=False):
        self.pending+=text
        out=[]
        while self.pending:
            # Keep enough lookahead for the longest known marked cue, including
            # when the model divides it across tokens.
            if not final and self.pending.startswith("*") and len(self.pending)<40:
                break
            cue=CUE.match(self.pending) if not self.code else None
            if cue:
                self.pending=self.pending[cue.end():]
                continue
            m=UNIT.match(self.pending)
            if not final and m.end()==len(self.pending):
                # Whitespace at the end is safe to emit; a word may be incomplete.
                if not m.group().isspace():
                    break
            token=m.group()
            self.pending=self.pending[m.end():]
            # Any backticks conservatively preserve the entire token. Odd runs
            # toggle code mode; fenced triples and inline singles both work.
            if "\x60" in token:
                if len(re.findall(r"\x60+",token))%2:
                    self.code=not self.code
            elif not self.code:
                token=TRAILING.sub("",LEADING.sub("",token))
            out.append(token)
        return "".join(out)

def normalize(text):
    return PlainStream().feed(text,final=True)

"""Streaming presentation with opt-in suppression of labelled joke explanations."""
import re
from . import comedy

CUE = re.compile(r"\*{1,2}(?:ahem|sighs?|snaps fingers|clears throat|chuckles|laughs|rolls eyes)[ \t]{0,4}[.!…]?\*{1,2}",re.I)
UNIT = re.compile(r"\s+|[^\s]+")
LEADING = re.compile(r"^\*{1,3}(?=[^\W\d_])")
TRAILING = re.compile(r"(?<=[^\W\d_]|[.,!?;:'’\"”])\*{1,3}(?=[.,!?;:'’\"”]*$)")
FENCE = re.compile(r"^(`{3,}|~{3,})(.*)$")
CLOSING = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*\r?$")

class PlainStream:
    def __init__(self, *, banter=False):
        self.banter=banter
        self.has_text=False
        self.after_sentence=False
        self.suppress=False
        self.pending=""
        self.inline_ticks=0
        self.fence=None
        self.opening_line=False
        self.indent=0

    def _consume(self,count):
        token=self.pending[:count]
        self.pending=self.pending[count:]
        if "\n" in token:
            suffix=token.rsplit("\n",1)[1]
            self.indent=min(4,len(suffix)) if not suffix.strip(" ") else None
        elif self.indent is not None:
            self.indent=min(4,self.indent+len(token)) if not token.strip(" ") else None
        return token

    def feed(self,text,final=False):
        if self.suppress:
            return ""
        self.pending+=text
        out=[]
        while self.pending:
            if self.fence is not None:
                # Inside a fence, only an eligible closing line can change state.
                # Wait for its newline (or EOF) so trailing code cannot close it.
                end=self.pending.find("\n")
                if end<0 and not final:
                    break
                line=self._consume(len(self.pending) if end<0 else end+1)
                out.append(line)
                if self.opening_line:
                    self.opening_line=False
                    continue
                match=CLOSING.fullmatch(line.removesuffix("\n"))
                if match:
                    delimiter=match.group(1)
                    if delimiter[0]==self.fence[0] and len(delimiter)>=self.fence[1]:
                        self.fence=None
                continue
            if (self.banter and self.has_text and not self.inline_ticks
                    and (self.after_sentence or self.indent is not None)
                    and not self.pending[0].isspace()):
                label=comedy.addendum(self.pending,final)
                if label is None:
                    break
                if label:
                    self.pending=""
                    self.suppress=True
                    break
            # Keep lookahead for recognised marked cues across token boundaries.
            if not final and not self.inline_ticks and self.pending.startswith("*") and len(self.pending)<40:
                break
            cue=CUE.match(self.pending) if not self.inline_ticks else None
            if cue:
                self._consume(cue.end())
                continue
            m=UNIT.match(self.pending)
            if not final and m.end()==len(self.pending) and not m.group().isspace():
                break
            at_line_start=self.indent is not None and self.indent<=3
            token=self._consume(m.end())
            opener=FENCE.fullmatch(token) if at_line_start and not self.inline_ticks else None
            if opener and opener.group(1)[0] not in opener.group(2):
                delimiter=opener.group(1)
                self.fence=(delimiter[0],len(delimiter))
                self.opening_line=True
            elif "`" in token:
                # Inline spans close only on a run matching their opening length.
                # Other backtick runs are literal while the span remains open.
                for run in re.findall(r"`+",token):
                    if not self.inline_ticks:
                        self.inline_ticks=len(run)
                    elif len(run)==self.inline_ticks:
                        self.inline_ticks=0
            elif not self.inline_ticks:
                token=TRAILING.sub("",LEADING.sub("",token))
            if token.strip():
                self.has_text=True
                self.after_sentence=token.endswith((".", "?", "!", "…"))
            out.append(token)
        return "".join(out)

def normalize(text, *, banter=False):
    return PlainStream(banter=banter).feed(text,final=True)

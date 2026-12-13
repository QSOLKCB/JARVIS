// Incremental plain-text sentence boundaries, not canned dialogue.
export function takeSentences(buffer, final=false) {
  const parts=[];
  // Wait for whitespace after punctuation to avoid cutting a token mid-word.
  let match;
  while ((match=/[.!?](?:["”']?)(?=\s)/.exec(buffer))) {
    const end=match.index+match[0].length;
    const text=buffer.slice(0,end).trim();
    if(text)parts.push(text);
    buffer=buffer.slice(end).trimStart();
  }
  if(final&&buffer.trim()){parts.push(buffer.trim());buffer="";}
  return {parts,rest:buffer};
}
export function parseFrame(line) {
  const frame=JSON.parse(line);
  if(!["delta","done","cancelled","error"].includes(frame.type))throw Error("Unknown stream frame");
  if(frame.type==="delta"&&typeof frame.text!=="string")throw Error("Invalid token");
  return frame;
}

// Only the speech channel omits marked performance directions.
// Preserve the original visible response and all meaningful emphasis.
export function spokenSentence(text) {
  return text.replace(/\*{1,2}(?:ahem|sighs?|snaps fingers|clears throat|chuckles|laughs|rolls eyes)\s*[.!…]?\*{1,2}/gi,"").replace(/[*#_]+/g,"").trim();
}

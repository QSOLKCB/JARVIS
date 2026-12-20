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
  // Bound long unpunctuated utterances before passing them to the TTS endpoint.
  if(final&&buffer.trim()){parts.push(buffer.trim());buffer="";}
  const bounded=[];
  for(let part of parts){while(part.length>1000){let cut=part.lastIndexOf(" ",1000);if(cut<1)cut=1000;bounded.push(part.slice(0,cut).trim());part=part.slice(cut).trimStart();}if(part)bounded.push(part);}
  while(buffer.length>1000){let cut=buffer.lastIndexOf(" ",1000);if(cut<1)cut=1000;bounded.push(buffer.slice(0,cut).trim());buffer=buffer.slice(cut).trimStart();}
  return {parts:bounded,rest:buffer};
}
export function parseFrame(line) {
  const frame=JSON.parse(line);
  if(!["urgent","scene","delta","done","incomplete","cancelled","error"].includes(frame.type))throw Error("Unknown stream frame");
  if(frame.type==="scene"&&(!["incident","director","employee"].includes(frame.speaker)||
    !["stock","unhinged"].includes(frame.profile)||typeof frame.model_digest!=="string"||
    typeof frame.text!=="string"||!frame.text.trim()||frame.text.length>320))throw Error("Invalid studio line");
  if(frame.type==="delta"&&typeof frame.text!=="string")throw Error("Invalid token");
  if(frame.type==="incomplete"&&(!["token_budget","character_budget","raw_character_budget","emergency_review","repeated_line","studio_held"].includes(frame.reason)||frame.memory_saved!==false))throw Error("Invalid incomplete disposition");
  return frame;
}

// Additional speech-only cleanup for legacy cues and markup.
export function spokenSentence(text) {
  return text.replace(/\*{1,2}(?:ahem|sighs?|snaps fingers|clears throat|chuckles|laughs|rolls eyes)\s*[.!…]?\*{1,2}/gi,"").replace(/[*#_]+/g,"").trim();
}

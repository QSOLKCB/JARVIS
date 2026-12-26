import {core,bandsFromFFT} from "./core.js";
import {takeSentences,parseFrame,spokenSentence} from "./speech.js";
const $=id=>document.getElementById(id);
let render=()=>{},phase="IDLE",active=null,ctx,analyser,audioURL;
try{render=core($("core"),$("graphics"),{quality:"standard",reducedMotion:globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches===true});}catch(e){$("graphics").textContent="WebGL error: "+e.message;}
function state(v){phase=v;$("state").textContent=v;render(v);}
$("quality").onchange=()=>render.setQuality?.($("quality").value);
globalThis.addEventListener?.("pagehide",event=>{if(!event.persisted)render.dispose?.();});
function line(who,text){const p=document.createElement("p");p.textContent=who+": "+text;$("log").append(p);$("log").scrollTop=$("log").scrollHeight;return p;}
const names={
  british:["The Gentleman","The Disgruntled Butler"],
  scottish:["Edinburgh","Glasgow After Midnight"],
  australian:["Aussie Larrikin","Aussie Shitposter"],
  subagent:["The Disgruntled Subagent","The Disgruntled Subagent · Unhinged"],
  prompter:["The Generational Prompter","The Generational Prompter · Unhinged"]
};
const profiles=["stock","unhinged"];
// Keep only completed, visible exchanges. Never persist this tab's context.
const recent=[];
function excerpt(text){
  const chars=Array.from(text.trim());
  return chars.length>320?chars.slice(0,319).join("").trimEnd()+"…":chars.join("");
}
function callbackStatus(){
  $("callbackNote").textContent=staging()?"Scenes are isolated · no saved turns":comparing()?"Comparison uses fresh prompts":
    !$("callbacks").checked?"No callbacks to earlier replies":
    $("memory").checked?"Last 3 saved exchanges for this model and personality":
    recent.length+" / 3 exchanges in this tab";
}
let modelInfo,checkingProfiles=false;
const staging=()=>$("mode").value!=="chat";
const comparing=()=>!staging()&&$("profile").value==="compare";
const usesUnhinged=()=>staging()?
  $("director").value==="unhinged"||$("employee").value==="unhinged":
  $("profile").value!=="stock";
const unavailable=()=>usesUnhinged()&&modelInfo?.unhinged!==true;
$("mode").value="chat";
$("director").value=$("employee").value="stock";
$("profile").value="stock";
$("persona").value="australian";
$("callbacks").checked=true;
$("memory").checked=false;
// Only replace an untouched setup. A hand-edited draft belongs to the operator.
const studioRole=()=>["prompter","subagent"].includes($("persona").value);
let setupDraft="";
$("incidents").onclick=$("setups").onclick=event=>{
  const button=event.target,input=$("input");
  if(active||button.tagName!=="BUTTON"||button.id==="improvise")return;
  if(staging()?$("mode").value!=="incidents":!studioRole())return;
  if(input.value && input.value!==setupDraft){
    if(!confirm("Replace your unsent command with this setup?"))return;
  }
  input.value=setupDraft=button.value;
  input.focus();
};
$("input").oninput=()=>{setupDraft="";};
function showAvailability(){
  $("enableHelp").hidden=!modelInfo?.opt_in_required;
  if(!modelInfo){
    $("availability").textContent="Checking local models…";
    return;
  }
  const status=staging()?"Live improvisation · No actions · Serious requests go to Stock.":
    comparing()?modelInfo.stock+" vs Unhinged":usesUnhinged()?"Unhinged":modelInfo.stock;
  const detail=modelInfo.unhinged===true?
    (usesUnhinged()?modelInfo.optional_model+" · Experimental replies may be unsafe.":"Unhinged available locally."):
    modelInfo.reason;
  $("availability").textContent=status+" · "+detail+
    (unavailable()?" Recheck models or select Stock to continue.":"");
}
function showSelection(){
  const stage=staging();
  $("setups").hidden=stage||!studioRole();
  $("chatControls").hidden=stage;
  $("cast").hidden=!stage;
  $("incidents").hidden=$("mode").value!=="incidents";
  $("fresh").textContent=stage?"Clear stage":"New chat";
  $("promptLabel").textContent=stage?"Incident":"Command";
  $("input").placeholder=stage?"Describe the latest workplace disaster":"Ask JARVIS something ridiculous";
  const pair=names[$("persona").value];
  $("nickname").textContent=comparing()?"Compare both · replies below":pair[profiles.indexOf($("profile").value)];
  showAvailability();
  $("comparison").hidden=!comparing();
  $("audio").hidden=comparing();
  $("log").hidden=comparing();
  $("comparisonHint").hidden=!comparing();
  if(stage){
    $("nickname").textContent="Fictional studio";
    $("audio").hidden=$("mute").checked;
  }
  if(!stage)$("send").textContent=comparing()?"Compare":"Transmit";
  profiles.forEach((p,i)=>{
    $(p+"Title").textContent=(i?"Unhinged":"Stock Qwen3")+" · "+pair[i];
    $(p+"Answer").textContent=$(p+"Stats").textContent="";
  });
  $("comparePrompt").textContent="";
}
async function checkProfiles(){
  if(active||checkingProfiles)return;
  checkingProfiles=true;
  $("recheck").disabled=true;
  $("recheck").textContent="Checking…";
  try{
    const r=await fetch("/api/profiles",{cache:"no-store",signal:globalThis.AbortSignal?.timeout?.(10000)});
    if(!r.ok)throw Error();
    const info=await r.json();
    if(typeof info.stock!=="string"||typeof info.unhinged!=="boolean"||
       typeof (info.unhinged?info.optional_model:info.reason)!=="string")throw Error();
    modelInfo=info;
  }catch{
    modelInfo={stock:"Stock Qwen3",unhinged:false,reason:"Cannot check Unhinged. Start JARVIS and recheck models."};
  }
  checkingProfiles=false;
  $("recheck").textContent="Recheck models";
  for(const id of ["directorAlt","employeeAlt","alt","both"])$(id).disabled=!modelInfo.unhinged;
  // A refresh must preserve the draft, transcript, comparison results and explicit cast.
  showAvailability();
  controls();
}
$("recheck").onclick=checkProfiles;
function clearChannel(){
  recent.length=0;
  const audio=$("audio");
  audio.pause();
  audio.removeAttribute("src");
  audio.load();
  if(audioURL){URL.revokeObjectURL(audioURL);audioURL=null;}
  $("log").replaceChildren();
  $("note").textContent="";
  showSelection();
  state("IDLE");
  controls();
}
$("memory").onchange=$("callbacks").onchange=()=>{
  recent.length=0;
  callbackStatus();
};
$("director").onchange=$("employee").onchange=$("mute").onchange=()=>{
  if(active)return;
  $("audio").pause();
  showSelection();
  controls();
};
$("mode").onchange=$("fresh").onclick=$("profile").onchange=$("persona").onchange=()=>{
  if(active)return;
  if(setupDraft && $("input").value===setupDraft)$("input").value="";
  setupDraft="";
  $("memory").checked=false;
  clearChannel();
};
showSelection();
void checkProfiles();
function controls(){
  const busy=!!active,recording=active?.capture?.recorder?.state==="recording";
  const blocked=busy||unavailable();
  $("send").disabled=blocked;
  $("recheck").disabled=busy||checkingProfiles;
  $("profile").disabled=$("persona").disabled=busy;
  for(const id of ["mode","director","employee","delivery","cover","mute","incidents"])$(id).disabled=busy;
  $("boot").disabled=blocked||comparing()||staging();
  $("memory").disabled=$("callbacks").disabled=busy||comparing()||staging();
  $("think").disabled=$("verbosity").disabled=staging();
  const direct=Number($("sarcasm").value)===0;
  $("improvise").disabled=blocked||direct;
  if(staging())$("send").textContent=direct?"Ask Stock":"Play scene";
  $("fresh").disabled=$("setups").disabled=busy;
  callbackStatus();
  $("record").disabled=blocked&&!recording;$("record").textContent=recording?"Stop & send":"Record";$("clearMemory").disabled=busy;$("stopAudio").disabled=!busy&&($("audio").paused||$("audio").ended);}
function current(turn){return active===turn&&!turn.controller.signal.aborted;}
function start(){
  if(active||unavailable())return null;
  $("audio").pause();
  const stage=staging()?{director:$("director").value,employee:$("employee").value,
  style:$("delivery").value,cover:$("cover").checked}:null;
  const turn={stage,mute:stage&&$("mute").checked,id:crypto.randomUUID(),profile:stage?"stock":$("profile").value,persona:$("persona").value,controller:new AbortController(),queue:[],speaking:false,finished:false,streaming:false,speed:Number($("speed").value)};
  active=turn;
  controls();
  return turn;
}
function finish(turn){if(active!==turn)return;active=null;controls();if(phase!=="ERROR"&&phase!=="INTERRUPTED")state(turn.incomplete?"INCOMPLETE":"IDLE");}
function fail(turn,e){if(!current(turn))return;if(turn.streaming)void post("/api/cancel",{id:turn.id}).catch(()=>{});$("note").textContent=e.message;state("ERROR");turn.controller.abort();$("audio").pause();turn.queue.length=0;finish(turn);}
async function post(path,data,signal,json=true){const r=await fetch(path,{method:"POST",headers:{"X-Jarvis":"1","Content-Type":json?"application/json":"application/octet-stream"},body:json?JSON.stringify(data):data,signal});if(!r.ok){let m;try{m=(await r.json()).error;}catch{}throw Error(m||"Local request failed");}return r;}
function audioGraph(){if(!ctx){ctx=new AudioContext();analyser=ctx.createAnalyser();analyser.fftSize=1024;const source=ctx.createMediaElementSource($("audio"));source.connect(analyser);analyser.connect(ctx.destination);}return ctx.resume();}
const amp=new Uint8Array(1024),spectrum=new Uint8Array(512);
let nextHud=0;
function meter(id,value){
  const m=$(id);
  const present=Number.isFinite(value);
  m.hidden=!present;
  if(present)m.value=Math.max(0,Math.min(1,value));
}
function animate(ms=0){
  let energy=0,bands=[0,0,0];
  const source=phase==="LISTENING"?active?.capture?.analyser:
               !$("audio").paused&&!$("audio").ended?analyser:null;
  if(source&&ctx?.state==="running"){
    source.getByteTimeDomainData(amp);
    energy=Math.min(1,Math.sqrt(amp.reduce((s,x)=>s+((x-128)/128)**2,0)/amp.length)*4);
    if(typeof source.getByteFrequencyData==="function"){
      source.getByteFrequencyData(spectrum);
      bands=bandsFromFFT(spectrum,ctx.sampleRate,source.fftSize);
    }
  }
  render(phase,energy,bands);
  if(ms>=nextHud){
    nextHud=ms+100;
    meter("lowBand",bands[0]);meter("midBand",bands[1]);meter("highBand",bands[2]);
  }
  requestAnimationFrame(animate);
}animate();
function play(turn,url){return new Promise((resolve,reject)=>{const a=$("audio"),signal=turn.controller.signal;function clean(){a.removeEventListener("ended",end);a.removeEventListener("error",error);signal.removeEventListener("abort",abort);}function end(){clean();resolve();}function error(){clean();reject(Error("Audio playback failed"));}function abort(){a.pause();clean();reject(new DOMException("Stopped","AbortError"));}if(signal.aborted){abort();return;}a.addEventListener("ended",end,{once:true});a.addEventListener("error",error,{once:true});signal.addEventListener("abort",abort,{once:true});a.src=url;a.play().catch(e=>{if(!signal.aborted)$("note").textContent="Press play to hear this sentence";});});}
async function pump(turn){
  if(turn.speaking||!current(turn))return;
  turn.speaking=true;
  try{
    while(current(turn)&&turn.queue.length){
      const {text,row}=turn.queue.shift();
      state("SYNTHESIZING");
      const wav=await(await post("/api/voice",{text,speed:turn.speed},turn.controller.signal)).blob();
      if(!current(turn))return;
      if(audioURL)URL.revokeObjectURL(audioURL);
      audioURL=URL.createObjectURL(wav);
      state("SPEAKING");
      row?.classList.add("speaking");
      try{await play(turn,audioURL);}
      finally{row?.classList.remove("speaking");}
    }
    if(current(turn)){
      if(turn.finished)finish(turn);
      else state("THINKING");
    }
  }catch(e){fail(turn,e);}
  finally{turn.speaking=false;}
}
function enqueue(turn,text,final=false,row=null){
  if(turn.mute)return;
  // An accepted scene line fits in one utterance. Keep the speaker lit throughout.
  const result=row?{parts:[text],rest:""}:takeSentences((turn.rest||"")+text,final);
  turn.rest=result.rest;
  for(const part of result.parts){
    const spoken=spokenSentence(part);
    if(spoken)turn.queue.push({text:spoken,row});
  }
  void pump(turn);
}
function routeLabel(frame){
  const names={studio:"Studio",banter:"Banter",direct:"Direct",technical:"Technical",urgent:"Serious",
    capabilities:"Capabilities",telemetry:"Telemetry",greeting:"Greeting"};
  return Object.hasOwn(names,frame.route)?names[frame.route]+" · ":"";
}
async function compare(turn,request){
  showSelection();
  $("comparePrompt").textContent=request.text;
  $("note").textContent="Running Stock Qwen3 then Unhinged locally…";
  const result=await (await post("/api/compare",request,turn.controller.signal)).json();
  if(!current(turn))return;
  for(const f of result.results){
    const id=f.profile;
    const summary=f.type==="incomplete"?"Incomplete · "+f.reason:
      f.words+" words"+(Number.isFinite(f.tokens_per_second)?" · "+f.tokens_per_second.toFixed(1)+" tok/s":"");
    if(f.type==="incomplete")turn.incomplete=true;
    $(id+"Stats").textContent=routeLabel(f)+f.model+" · "+f.model_digest.slice(0,12)+" · "+summary;
    $(id+"Answer").textContent=f.answer;
  }
  $("note").textContent="Comparison below · seed "+result.seed+" · no memory or playback";
  $("comparison").scrollIntoView({block:"nearest"});
  finish(turn);
}
function sceneLine(frame){
  const p=document.createElement("p"), label=document.createElement("b");
  p.className="scene "+frame.speaker;
  label.textContent=frame.speaker.toUpperCase()+" / "+frame.profile+" · take "+frame.take;
  label.title=frame.model+" · "+frame.model_digest;
  p.append(label,frame.text);
  $("log").append(p);
  $("log").scrollTop=$("log").scrollHeight;
  return p;
}
async function send(turn,text,boot=false,fresh=false){
  if(!current(turn))return;
  state(boot?"BOOTING":"THINKING");
  if(!boot&&!fresh&&turn.profile!=="compare")line("YOU",text);
  if(turn.stage)$("note").textContent="Preparing response…";
  const request={id:turn.id,text,boot,persona:turn.persona,memory:!boot&&turn.profile!=="compare"&&$("memory").checked,
    profanity:Number($("profanity").value),sarcasm:Number($("sarcasm").value),verbosity:Number($("verbosity").value),think:$("think").checked};
  if(!turn.stage&&!boot&&turn.profile!=="compare"&&$("callbacks").checked){
    request.callbacks=true;
    if(!request.memory)request.recent=recent;
  }
  let full="",buffer="",done=false,incomplete=false;
  turn.streaming=true;
  try{
    if(turn.profile==="compare"){await compare(turn,request);return;}
    let output;
    const data=turn.stage?{...turn.stage,id:turn.id,text,fresh,profanity:request.profanity,sarcasm:request.sarcasm}:
      {...request,profile:turn.profile};
    const r=await post(turn.stage?"/api/studio":"/api/stream",data,turn.controller.signal);
    const reader=r.body.getReader(),decoder=new TextDecoder();
function consume(raw){if(!raw.trim()||!current(turn))return;const f=parseFrame(raw);if(done)throw Error("Data after completion");if(f.type==="urgent"){
  line("SAFETY","In immediate danger, contact local emergency services now. JARVIS cannot call for you.");
  return;
}
if(f.type==="scene"){
  if(!turn.stage)throw Error("Unexpected studio line");
  enqueue(turn,f.text,true,sceneLine(f));
}else if(f.type==="delta"){
  output??=line("JARVIS","");
  full+=f.text;
  output.textContent="JARVIS: "+full;
  $("log").scrollTop=$("log").scrollHeight;
  enqueue(turn,f.text);
}else if(f.type==="incomplete"){
  done=incomplete=turn.incomplete=true;
  $("note").textContent=f.reason==="studio_held"?
    "Withheld "+(f.speaker||"reply")+" after two takes. Try a different setup.":
    f.reason==="repeated_line"&&f.attempts===2?"Both replies repeated earlier lines. Nothing spoken or saved.":
    routeLabel(f)+"Incomplete response: "+f.reason+" // not saved to memory";
}else if(f.type==="done"){
  done=true;
  $("note").textContent=f.route==="studio"?
    f.lines+" lines · "+(f.held_cover?"Executive Cover-Up withheld · ":"")+
      f.draws+" local requests · "+(f.elapsed_ms/1000).toFixed(1)+" s · unsaved":
    routeLabel(f)+f.model+" // "+f.model_digest.slice(0,12)+(Number.isFinite(f.tokens_per_second)?" // "+f.tokens_per_second.toFixed(1)+" tok/s":"")+(Number.isInteger(f.words)?" // "+f.words+" words":"")+(f.attempts===2?" // two takes":"")+(f.memory_saved?" // memory saved":"");
}else throw Error(f.error||"Inference cancelled");}
try{while(current(turn)){const chunk=await reader.read();if(chunk.done)break;buffer+=decoder.decode(chunk.value,{stream:true});let nl;while((nl=buffer.indexOf("\n"))>=0){consume(buffer.slice(0,nl));buffer=buffer.slice(nl+1);}}buffer+=decoder.decode();if(buffer.trim())consume(buffer);}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
if(!current(turn))return;
if(!done)throw Error("Incomplete inference stream");
if(!incomplete&&request.callbacks&&!request.memory&&full.trim()){
  const pair={user:excerpt(text),assistant:excerpt(full)};
  if(pair.assistant!==full.trim()){
    // Distinguish long replies with the same opening without keeping more quoted text.
    const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(full.trim()));
    if(!current(turn))return;
    pair.assistant_sha256=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join("");
  }
  recent.push(pair);
  if(recent.length>3)recent.shift();
  callbackStatus();
}
turn.finished=true;
if(incomplete){turn.rest="";void pump(turn);}else enqueue(turn,"",true);if(!turn.speaking&&!turn.queue.length)finish(turn);
}catch(e){fail(turn,e);}finally{turn.streaming=false;}}
async function interrupt(){const turn=active;$("audio").pause();if(!turn){controls();$("note").textContent="Playback stopped.";return;}turn.controller.abort();turn.queue.length=0;disposeCapture(turn.capture,true);if(turn.streaming)void post("/api/cancel",{id:turn.id}).catch(()=>{});state("INTERRUPTED");$("note").textContent="Playback stopped. Active inference may take a moment to release.";finish(turn);}
$("stopAudio").onclick=interrupt;
// Native media controls can replay audio after the inference turn has finished.
for(const event of ["play","playing","pause","ended","emptied","error"]){$("audio").addEventListener(event,controls);}
$("form").addEventListener("submit",async e=>{e.preventDefault();const text=$("input").value.trim();if(!text)return;const turn=start();if(!turn)return;try{if(!turn.mute&&turn.profile!=="compare")await audioGraph();$("input").value="";await send(turn,text);}catch(e){fail(turn,e);}});
$("improvise").onclick=async()=>{
  if($("mode").value!=="incidents"||$("improvise").disabled)return;
  const turn=start();
  if(!turn)return;
  try{
    if(!turn.mute)await audioGraph();
    await send(turn,"",false,true);
  }catch(e){fail(turn,e);}
};
$("boot").onclick=async()=>{const turn=start();if(!turn)return;try{await audioGraph();await send(turn,"The operator has activated the local dashboard. Introduce yourself in one sentence using the selected tone.",true);}catch(e){fail(turn,e);}};
// Every asynchronous capture operation owns its stream, source, recorder and timer.
function disposeCapture(capture,stopRecorder=false){
  if(!capture)return;
  clearTimeout(capture.timer);
  capture.timer=undefined;
  const recorder=capture.recorder,source=capture.source,stream=capture.stream;
  capture.recorder=capture.source=capture.stream=capture.analyser=null;
  try{
    if(stopRecorder&&recorder?.state==="recording")recorder.stop();
  }finally{
    try{source?.disconnect();}
    finally{stream?.getTracks().forEach(track=>track.stop());}
  }
}
$("record").onclick=async()=>{
  const existing=active?.capture?.recorder;
  if(existing?.state==="recording"){existing.stop();return;}
  const turn=start();
  if(!turn)return;
  const capture={};
  turn.capture=capture;
  try{
    await audioGraph();
    if(!current(turn))return;
    capture.stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(!current(turn)){disposeCapture(capture);return;}
    capture.source=ctx.createMediaStreamSource(capture.stream);
    capture.analyser=ctx.createAnalyser();
    capture.analyser.fftSize=1024;
    capture.source.connect(capture.analyser);
    const recorder=new MediaRecorder(capture.stream);
    capture.recorder=recorder;
    const chunks=[];
    recorder.ondataavailable=e=>{if(current(turn)&&e.data.size)chunks.push(e.data);};
    recorder.onstop=async()=>{
      disposeCapture(capture);
      if(!current(turn))return;
      controls();
      try{
        state("TRANSCRIBING");
        const r=await(await post("/api/transcribe",new Blob(chunks,{type:recorder.mimeType}),turn.controller.signal,false)).json();
        await send(turn,r.text);
      }catch(e){fail(turn,e);}
    };
    recorder.onerror=e=>{
      disposeCapture(capture,true);
      fail(turn,e.error||Error("Microphone recording failed"));
    };
    recorder.start();
    controls();
    state("LISTENING");
    capture.timer=setTimeout(()=>{if(current(turn)&&recorder.state==="recording")recorder.stop();},29000);
  }catch(e){
    disposeCapture(capture,true);
    fail(turn,e);
  }
};
$("clearMemory").onclick=async()=>{if(active||!confirm("Delete saved local history for every personality and model?"))return;try{await post("/api/memory/clear",{});if(!active)clearChannel();$("note").textContent="Saved conversation history cleared.";}catch(e){$("note").textContent=e.message;}};
for(const id of ["profanity","sarcasm","verbosity","speed"]){$(id).oninput=()=>{if(id==="sarcasm")controls();$(id+"Value").value=id==="verbosity"?["0 — Brutal","1 — Conversational","2 — Detailed"][Number($(id).value)]:$(id).value;};}
async function telemetry(){try{const r=await fetch("/api/telemetry");if(!r.ok)throw Error();const v=await r.json();$("telemetry").textContent="RAM "+((v.ram_total_bytes-v.ram_available_bytes)/2**30).toFixed(2)+" / "+(v.ram_total_bytes/2**30).toFixed(2)+" GiB\nLoad (1m) "+v.load_1m.toFixed(2)+"\nLogical CPUs "+v.logical_cpus;meter("ramMeter",v.ram_total_bytes>0?1-v.ram_available_bytes/v.ram_total_bytes:null);const primary=v.gpu?.devices?.[0];meter("gpuMeter",Number.isFinite(primary?.util_percent)?primary.util_percent/100:null);meter("vramMeter",Number.isFinite(primary?.used_mib)&&primary.total_mib>0?primary.used_mib/primary.total_mib:null);const fmt=(x,u)=>x==null?"N/A":x+u;$("gpu").textContent=v.gpu?.available?v.gpu.devices.map(g=>g.name+"\n"+fmt(g.temperature_c," °C")+" | "+fmt(g.util_percent,"%")+" utilisation\nVRAM "+fmt(g.used_mib," MiB")+" / "+fmt(g.total_mib," MiB")).join("\n\n"):"NVIDIA telemetry unavailable";}catch{$("telemetry").textContent="Telemetry unavailable";$("gpu").textContent="GPU telemetry unavailable";for(const id of ["ramMeter","gpuMeter","vramMeter"])meter(id,null);}finally{setTimeout(telemetry,5000);}}telemetry();controls();

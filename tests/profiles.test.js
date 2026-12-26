import {test,expect} from "bun:test";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const source=readFileSync(new URL("../web/app.js",import.meta.url),"utf8").replace(/^import .*;\r?$/gm,"");
async function dashboard(available=true){
  const nodes=new Map(), calls=[];
  const node=id=>{
    if(!nodes.has(id))nodes.set(id,{value:"1",checked:false,paused:true,
      pause(){this.paused=true;},addEventListener(){},append(){},textContent:"",
      removeAttribute(key){delete this[key];},load(){},replaceChildren(){this.textContent="";},scrollIntoView(){}});
    return nodes.get(id);
  };
  const vm={document:{getElementById:node,createElement:()=>({append(){}})},core:()=>()=>{},
    TextEncoder,TextDecoder,parseFrame:JSON.parse,takeSentences:()=>({parts:[],rest:""}),spokenSentence:s=>s,
    crypto:{randomUUID:()=>"turn",subtle:crypto.subtle},AbortController,Uint8Array,requestAnimationFrame(){},setTimeout(){},
    fetch:async (path,options)=>{
      const result=json=>({ok:true,json:async()=>json});
      if(path==="/api/profiles")return result({stock:"stock",optional_model:"alt",unhinged:available,
        opt_in_required:!available,reason:"disabled"});
      if(path==="/api/telemetry")return result({ram_total_bytes:1,ram_available_bytes:1,load_1m:0,logical_cpus:1});
      calls.push([path,JSON.parse(options.body)]);
      if(path==="/api/compare")return result({seed:42,results:[
        {profile:"stock",model:"stock",model_digest:"123",type:"done",words:2,answer:"<test>"},
        {profile:"unhinged",model:"alt",model_digest:"456",type:"incomplete",reason:"token_budget",answer:"partial"}]});
      if(path==="/api/studio"){
        const frames=[{type:"scene",speaker:"director",profile:"stock",text:"A new brief."},
          {type:"scene",speaker:"employee",profile:"unhinged",text:"A new invoice."},
          {type:"done",route:"studio",draws:2,lines:2,elapsed_ms:500}];
        if(calls.at(-1)[1].cover){
          frames[2].draws=4;
          frames[2].held_cover={reason:"studio_held",speaker:"director",attempts:2};
        }
        return {ok:true,body:new Response(frames.map(f=>JSON.stringify(f)).join("\n")).body};
      }
      if(path==="/api/stream"){
        const terminal=calls.at(-1)[1].text==="partial"?
          {type:"incomplete",reason:"token_budget"}:{type:"done",route:"banter",model:"stock",model_digest:"digest"};
        const frames=[{type:"delta",text:"reply "+calls.length},terminal];
        return {ok:true,body:new Response(frames.map(f=>JSON.stringify(f)).join("\n")).body};
      }
      throw Error("Unexpected request");
    }};
  runInNewContext(source,vm);
  await Bun.sleep(0);
  return {node,calls,vm,setAvailable:value=>{available=value;}};
}

test("stock Adelaide default, optional choices unavailable without server opt-in",async()=>{
  const {node}=await dashboard(false);
  expect(node("profile").value).toBe("stock");
  expect(node("persona").value).toBe("australian");
  expect(node("nickname").textContent).toBe("Aussie Larrikin");
  expect(node("alt").disabled).toBe(true);
  expect(node("both").disabled).toBe(true);
  expect(node("availability").textContent).toContain("disabled");
});

test("recheck unlocks every channel after server opt-in without changing the draft or cast",async()=>{
  for(const mode of ["chat","scene","incidents"]){
    const {node,vm,calls,setAvailable}=await dashboard(false);
    const choices=["alt","both","directorAlt","employeeAlt"];
    node("mode").value=mode;
    node("mode").onchange();
    node("input").value="Unsent draft";
    expect(node("enableHelp").hidden).toBe(false);
    expect(node("availability").textContent).toContain("disabled");
    for(const id of choices)expect(node(id).disabled).toBe(true);
    setAvailable(true);
    await node("recheck").onclick();
    expect(node("enableHelp").hidden).toBe(true);
    expect(node("input").value).toBe("Unsent draft");
    for(const id of choices)expect(node(id).disabled).toBe(false);
    for(const id of ["profile","director","employee"])expect(node(id).value).toBe("stock");
    for(const id of mode==="chat"?["profile"]:["director","employee"]){
      node(id).value="unhinged";
      node(id).onchange();
    }
    node("mute").checked=true;
    const turn=vm.start();
    expect(node("recheck").disabled).toBe(true);
    await vm.send(turn,"An incident",false,false);
    expect(calls[0][0]).toBe(mode==="chat"?"/api/stream":"/api/studio");
    expect(calls[0][1]).toMatchObject(mode==="chat"?{profile:"unhinged"}:
      {director:"unhinged",employee:"unhinged"});
    expect(node("recheck").disabled).toBe(false);
  }
});

test("a failed recheck cannot send on Stock behind an explicit choice",async()=>{
  const {node,vm,calls}=await dashboard();
  node("profile").value="compare";
  node("profile").onchange();
  await vm.send(vm.start(),"Question");
  const fetch=vm.fetch;
  vm.fetch=async()=>{throw Error("offline");};
  await node("recheck").onclick();
  expect(node("profile").value).toBe("compare");
  expect(node("stockAnswer").textContent).toBe("<test>");
  expect(node("unhingedAnswer").textContent).toBe("partial");
  expect(node("enableHelp").hidden).toBe(true);
  expect(node("send").disabled).toBe(true);
  expect(node("record").disabled).toBe(true);
  expect(vm.start()).toBeNull();
  vm.fetch=fetch;
  await node("recheck").onclick();
  expect(node("send").disabled).toBe(false);
  expect(node("unhingedAnswer").textContent).toBe("partial");
  node("mode").value="incidents";
  node("mode").onchange();
  node("director").value="unhinged";
  node("director").onchange();
  vm.fetch=async()=>({ok:true,json:async()=>({stock:"stock",unhinged:false,reason:"Missing thinking toggle"})});
  await node("recheck").onclick();
  expect(node("availability").textContent).toContain("Missing thinking toggle");
  expect(node("enableHelp").hidden).toBe(true);
  expect(node("director").value).toBe("unhinged");
  expect(node("improvise").disabled).toBe(true);
  expect(vm.start()).toBeNull();
  node("director").value="stock";
  node("director").onchange();
  expect(node("improvise").disabled).toBe(false);
  expect(node("send").disabled).toBe(false);
  expect(calls).toHaveLength(1);
});

test("changing character clears the channel and resets memory consent",async()=>{
  const {node,vm}=await dashboard();
  expect(node("alt").disabled).toBe(false);
  node("profile").value="unhinged";
  node("profile").onchange();
  node("persona").value="scottish";
  node("persona").onchange();
  node("log").textContent="earlier turn";
  node("audio").src="prior";
  node("memory").checked=true;
  node("persona").value="australian";
  node("persona").onchange();
  expect(node("nickname").textContent).toBe("Aussie Shitposter");
  expect(node("log").textContent).toBe("");
  expect(node("audio").src).toBeUndefined();
  expect(node("memory").checked).toBe(false);
  const turn=vm.start();
  expect(turn.profile).toBe("unhinged");
  expect(turn.persona).toBe("australian");
  expect(node("profile").disabled).toBe(true);
  expect(node("persona").disabled).toBe(true);
  vm.finish(turn);
  expect(node("profile").disabled).toBe(false);
});

test("paired view submits one unsaved request, displays plain text and never queues audio",async()=>{
  const {node,vm,calls}=await dashboard();
  node("profile").value="compare";
  node("profile").onchange();
  expect(node("boot").disabled).toBe(true);
  expect(node("memory").disabled).toBe(true);
  await vm.send(vm.start(),"Question");
  expect(calls.length).toBe(1);
  expect(calls[0][0]).toBe("/api/compare");
  expect(calls[0][1]).toMatchObject({memory:false,persona:"australian",text:"Question"});
  expect(calls[0][1].callbacks).toBeUndefined();
  expect(node("stockAnswer").textContent).toBe("<test>");
  expect(node("unhingedStats").textContent).toContain("token_budget");
  expect(node("state").textContent).toBe("INCOMPLETE");
  node("profile").value="stock";
  node("profile").onchange();
  expect(node("comparison").hidden).toBe(true);
  expect(node("unhingedAnswer").textContent).toBe("");
});

test("tab callbacks keep three completed pairs and exclude partial responses and boot",async()=>{
  const {node,vm,calls}=await dashboard();
  const ask=(text,boot=false)=>vm.send(vm.start(),text,boot);
  await ask("one");
  expect(node("note").textContent).toStartWith("Banter · stock");
  await ask("partial");
  await ask("hello",true);
  await ask("two");
  await ask("three");
  await ask("😀".repeat(350));
  await ask("five");
  expect(calls[0][1]).toMatchObject({callbacks:true,memory:false,recent:[]});
  expect(calls[2][1].recent).toBeUndefined();
  expect(calls[3][1].recent).toEqual([{user:"one",assistant:"reply 1"}]);
  expect(calls[6][1].recent).toEqual([{user:"two",assistant:"reply 4"},
    {user:"three",assistant:"reply 5"},{user:"😀".repeat(319)+"…",assistant:"reply 6"}]);
  expect(node("callbackNote").textContent).toContain("3 / 3");
  node("fresh").onclick();
  await ask("first");
  expect(calls.at(-1)[1].recent).toEqual([]);
});

test("long replies keep only a bounded quote and full checksum, withheld takes never enter callbacks",async()=>{
  const {node,vm,calls}=await dashboard();
  const full="😀".repeat(340)+" final line";
  const fetch=vm.fetch;
  const respond=frames=>({ok:true,body:new Response(frames.map(f=>JSON.stringify(f)).join("\n")).body});
  vm.fetch=async()=>respond([{type:"delta",text:full},{type:"done",model:"stock",model_digest:"digest"}]);
  await vm.send(vm.start(),"first");
  vm.fetch=async()=>respond([{type:"incomplete",reason:"repeated_line",attempts:2,memory_saved:false}]);
  await vm.send(vm.start(),"duplicate");
  expect(node("note").textContent).toContain("Nothing spoken or saved");
  vm.fetch=fetch;
  await vm.send(vm.start(),"another");
  expect(calls[0][1].recent).toEqual([{user:"first",assistant:"😀".repeat(319)+"…",
    assistant_sha256:new Bun.CryptoHasher("sha256").update(full).digest("hex")}]);
});

test("callbacks never cross profiles or memory settings",async()=>{
  const {node,vm,calls}=await dashboard();
  const ask=()=>vm.send(vm.start(),"question");
  await ask();
  for(const [id,value] of [["persona","scottish"],["profile","unhinged"]]){
    node(id).value=value;
    node(id).onchange();
    await ask();
    expect(calls.at(-1)[1].recent).toEqual([]);
  }
  node("callbacks").checked=false;
  node("callbacks").onchange();
  await ask();
  expect(calls.at(-1)[1].recent).toBeUndefined();
  node("callbacks").checked=true;
  node("callbacks").onchange();
  await ask();
  expect(calls.at(-1)[1].recent).toEqual([]);
  node("memory").checked=true;
  node("memory").onchange();
  await ask();
  expect(calls.at(-1)[1]).toMatchObject({memory:true,callbacks:true});
  expect(calls.at(-1)[1].recent).toBeUndefined();
  node("fresh").onclick();
  await ask();
  expect(calls.at(-1)[1]).toMatchObject({memory:false,recent:[]});
});

test("studio setups edit the chat draft, never submit or launch operations",async()=>{
  const {node,vm,calls}=await dashboard();
  const pick=value=>node("setups").onclick({target:{tagName:"BUTTON",value}});
  const select=value=>{node("persona").value=value;node("persona").onchange();};
  const input=node("input");
  input.value="";
  input.focus=()=>{};
  expect(node("setups").hidden).toBe(true);
  select("prompter");
  expect(node("nickname").textContent).toBe("The Generational Prompter");
  expect(node("setups").hidden).toBe(false);
  pick("Swarm it!");
  expect(input.value).toBe("Swarm it!");
  pick("What is Git? What is Git?");
  expect(input.value).toStartWith("What is Git?");
  input.value="My draft";
  input.oninput();
  vm.confirm=()=>false;
  pick("Fire yourself");
  expect(input.value).toBe("My draft");
  expect(calls).toEqual([]);
  const turn=vm.start();
  expect(node("setups").disabled).toBe(true);
  await vm.send(turn,"Swarm it!");
  expect(node("setups").disabled).toBe(false);
  expect(calls.length).toBe(1);
  expect(calls[0][0]).toBe("/api/stream");
  expect(calls[0][1]).toMatchObject({text:"Swarm it!",persona:"prompter",memory:false});
  select("australian");
  expect(input.value).toBe("My draft");
  expect(node("setups").hidden).toBe(true);
  await vm.send(vm.start(),"Hi");
  expect(calls[1][1].recent).toEqual([]);
  select("prompter");
  vm.confirm=()=>true;
  pick("Swarm it!");
  node("profile").value="compare";
  node("profile").onchange();
  expect(input.value).toBe("");
  expect(node("unhingedTitle").textContent).toContain("Generational Prompter");
  await vm.send(vm.start(),"Swarm it!");
  expect(calls[2][0]).toBe("/api/compare");
  expect(calls[2][1]).toMatchObject({persona:"prompter",memory:false});
});

test("Disgruntled Subagent uses studio drafts and a fresh callback channel",async()=>{
  const {node,vm,calls}=await dashboard();
  node("persona").value="prompter";
  node("persona").onchange();
  await vm.send(vm.start(),"Swarm it!");
  node("persona").value="subagent";
  node("persona").onchange();
  expect(node("nickname").textContent).toBe("The Disgruntled Subagent");
  expect(node("setups").hidden).toBe(false);
  const input=node("input");
  input.value="";
  input.focus=()=>{};
  const text="What is Git? What is Git?";
  node("setups").onclick({target:{tagName:"BUTTON",value:text}});
  expect(input.value).toBe(text);
  expect(calls.length).toBe(1);
  await vm.send(vm.start(),input.value);
  expect(calls.at(-1)[1]).toMatchObject({text,persona:"subagent",profile:"stock",recent:[],memory:false});
  node("profile").value="compare";
  node("profile").onchange();
  expect(node("unhingedTitle").textContent).toContain("Disgruntled Subagent");
});

test("Studio keeps the cast separate from Compare, callbacks, desktop and memory",async()=>{
  const {node,calls,vm}=await dashboard();
  node("profile").value="compare";
  node("memory").checked=true;
  node("mode").value="scene";
  node("mode").onchange();
  expect(node("memory").checked).toBe(false);
  expect(node("callbacks").disabled).toBe(true);
  expect(node("comparison").hidden).toBe(true);
  expect(node("director").value).toBe("stock");
  node("employee").value="unhinged";
  node("delivery").value="literal";
  node("mute").checked=true;
  const turn=vm.start();
  expect(node("director").disabled).toBe(true);
  await vm.send(turn,"Paperless office");
  expect(calls).toEqual([["/api/studio",{id:"turn",text:"Paperless office",fresh:false,
    director:"stock",employee:"unhinged",style:"literal",cover:false,sarcasm:1,profanity:1}]]);
  expect(node("note").textContent).toContain("2 lines");
  expect(node("director").disabled).toBe(false);
  node("mode").value="chat";
  node("mode").onchange();
  expect(node("comparison").hidden).toBe(false);
});

test("Workplace presets only fill drafts and fresh generation preserves typed text",async()=>{
  const {node,calls}=await dashboard(false);
  node("mode").value="incidents";
  node("mode").onchange();
  expect(node("directorAlt").disabled).toBe(true);
  expect(node("employeeAlt").disabled).toBe(true);
  node("input").focus=()=>{};
  node("input").value="";
  node("incidents").onclick({target:{tagName:"BUTTON",value:"A new policy"}});
  expect(node("input").value).toBe("A new policy");
  expect(calls).toHaveLength(0);
  node("input").value="My next incident";
  node("mute").checked=true;
  await node("improvise").onclick();
  expect(calls).toHaveLength(1);
  expect(calls[0][1]).toMatchObject({fresh:true,text:""});
  expect(node("input").value).toBe("My next incident");
  node("sarcasm").value="0";
  node("sarcasm").oninput();
  expect(node("improvise").disabled).toBe(true);
  expect(node("send").textContent).toBe("Ask Stock");
});

test("A held Executive Cover-Up leaves a completed two-line scene",async()=>{
  const {node,vm}=await dashboard();
  node("mode").value="scene";
  node("mode").onchange();
  node("cover").checked=true;
  node("mute").checked=true;
  const turn=vm.start();
  await vm.send(turn,"Paperless office");
  expect(node("note").textContent).toContain("2 lines · Executive Cover-Up withheld · 4 local requests");
  expect(node("state").textContent).toBe("IDLE");
  expect(node("send").disabled).toBe(false);
});

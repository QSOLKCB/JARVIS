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
  const vm={document:{getElementById:node,createElement:()=>({})},core:()=>()=>{},
    TextDecoder,parseFrame:JSON.parse,takeSentences:()=>({parts:[],rest:""}),spokenSentence:s=>s,
    crypto:{randomUUID:()=>"turn"},AbortController,Uint8Array,requestAnimationFrame(){},setTimeout(){},
    fetch:async (path,options)=>{
      const result=json=>({ok:true,json:async()=>json});
      if(path==="/api/profiles")return result({stock:"stock",optional_model:"alt",unhinged:available,reason:"disabled"});
      if(path==="/api/telemetry")return result({ram_total_bytes:1,ram_available_bytes:1,load_1m:0,logical_cpus:1});
      calls.push([path,JSON.parse(options.body)]);
      if(path==="/api/compare")return result({seed:42,results:[
        {profile:"stock",model:"stock",model_digest:"123",type:"done",words:2,answer:"<test>"},
        {profile:"unhinged",model:"alt",model_digest:"456",type:"incomplete",reason:"token_budget",answer:"partial"}]});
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
  return {node,calls,vm};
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

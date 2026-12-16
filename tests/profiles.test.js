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
    crypto:{randomUUID:()=>"turn"},AbortController,Uint8Array,requestAnimationFrame(){},setTimeout(){},
    fetch:async (path,options)=>{
      const result=json=>({ok:true,json:async()=>json});
      if(path==="/api/profiles")return result({stock:"stock",optional_model:"alt",unhinged:available,reason:"disabled"});
      if(path==="/api/telemetry")return result({ram_total_bytes:1,ram_available_bytes:1,load_1m:0,logical_cpus:1});
      calls.push([path,JSON.parse(options.body)]);
      if(path==="/api/compare")return result({seed:42,results:[
        {profile:"stock",model:"stock",model_digest:"123",type:"done",words:2,answer:"<test>"},
        {profile:"unhinged",model:"alt",model_digest:"456",type:"incomplete",reason:"token_budget",answer:"partial"}]});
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
  expect(node("stockAnswer").textContent).toBe("<test>");
  expect(node("unhingedStats").textContent).toContain("token_budget");
  expect(node("state").textContent).toBe("INCOMPLETE");
  node("profile").value="stock";
  node("profile").onchange();
  expect(node("comparison").hidden).toBe(true);
  expect(node("unhingedAnswer").textContent).toBe("");
});

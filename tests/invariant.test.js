import {test,expect} from "bun:test";
import {parseFrame,takeSentences,spokenSentence} from "../web/speech.js";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

test("incomplete frames never claim saved memory",()=>{
  const frame={type:"incomplete",reason:"token_budget",memory_saved:false};
  expect(parseFrame(JSON.stringify(frame))).toEqual(frame);
  expect(()=>parseFrame(JSON.stringify({...frame,memory_saved:true}))).toThrow();
  expect(()=>parseFrame(JSON.stringify({...frame,reason:"unknown"}))).toThrow();
});
test("long speech chunks remain bounded",()=>{
  const text="word ".repeat(700);
  const {parts,rest}=takeSentences(text,true);
  expect(parts.every(x=>x.length<=1000)).toBe(true);
  expect(parts.join(" ")).toBe(text.trim());
  expect(rest).toBe("");
});
test("incomplete response is visible but its unfinished tail is not voiced",async()=>{
  const nodes=new Map(),calls=[];
  const node=id=>{
    if(!nodes.has(id))nodes.set(id,{value:"1",checked:false,paused:true,
      pause(){this.paused=true;},addEventListener(){},append(){},textContent:""});
    return nodes.get(id);
  };
  const frames=[{type:"delta",text:"This is an unfinished sentence"},
                {type:"incomplete",reason:"token_budget",memory_saved:false}];
  const data=new TextEncoder().encode(frames.map(x=>JSON.stringify(x)).join("\n")+"\n");
  let sent=false;
  const reader={read:async()=>sent?{done:true}:(sent=true,{done:false,value:data}),cancel:async()=>{},releaseLock(){}};
  const source=readFileSync(new URL("../web/app.js",import.meta.url),"utf8").replace(/^import .*;\r?$/gm,"");
  const vm={document:{getElementById:node,createElement:()=>({})},core:()=>()=>{},
    parseFrame,takeSentences,spokenSentence,crypto:{randomUUID:()=>"turn"},
    AbortController,TextDecoder,Uint8Array,requestAnimationFrame(){},setTimeout(){},
    fetch:async path=>{calls.push(path);if(path==="/api/stream")return {ok:true,body:{getReader:()=>reader}};
      if(path==="/api/telemetry")return {ok:true,json:async()=>({ram_total_bytes:1,ram_available_bytes:1,load_1m:0,logical_cpus:1})};
      throw Error("Unexpected request: "+path);}};
  runInNewContext(source,vm);
  const turn=vm.start();
  await vm.send(turn,"Hello");
  expect(node("state").textContent).toBe("INCOMPLETE");
  expect(node("note").textContent).toContain("not saved to memory");
  expect(calls).not.toContain("/api/voice");
  expect(node("send").disabled).toBe(false);
});

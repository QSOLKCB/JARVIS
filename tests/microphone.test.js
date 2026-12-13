import {test,expect} from "bun:test";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const source=readFileSync(new URL("../web/app.js",import.meta.url),"utf8").replace(/^import .*;\r?$/gm,"");
function deferred(){
  let resolve,reject;
  const promise=new Promise((a,b)=>{resolve=a;reject=b;});
  return {promise,resolve,reject};
}
async function flush(){for(let i=0;i<8;i++)await Promise.resolve();}

function harness(){
  const nodes=new Map(),requests=[],recorders=[],timers=new Map(),events=[];
  let nextTimer=0,nextId=0;
  function node(id){
    if(!nodes.has(id))nodes.set(id,{
      value:"1",checked:false,paused:true,pauseCount:0,
      pause(){this.paused=true;this.pauseCount++;events.push("pause");},
      addEventListener(){},append(){},textContent:""
    });
    return nodes.get(id);
  }
  function stream(){
    const track={stops:0,stop(){this.stops++;}};
    const source={disconnects:0,connect(){},disconnect(){this.disconnects++;}};
    return {track,source,getTracks:()=>[track]};
  }
  class AudioContext{
    createAnalyser(){return {connect(){},getByteTimeDomainData(){}};}
    createMediaElementSource(){return {connect(){}};}
    createMediaStreamSource(stream){return stream.source;}
    resume(){return Promise.resolve();}
  }
  class MediaRecorder{
    constructor(stream){this.stream=stream;this.state="inactive";this.mimeType="audio/webm";this.stops=0;recorders.push(this);}
    start(){this.state="recording";}
    stop(){this.stops++;this.state="inactive";}
  }
  runInNewContext(source,{
    document:{getElementById:node,createElement:()=>({})},
    core:()=>()=>{},takeSentences:()=>({parts:[],rest:""}),parseFrame:JSON.parse,
    crypto:{randomUUID:()=>String(++nextId)},AbortController,DOMException,Blob,
    AudioContext,MediaRecorder,Uint8Array,requestAnimationFrame(){},
    navigator:{mediaDevices:{getUserMedia(){events.push("getUserMedia");const d=deferred();requests.push(d);return d.promise;}}},
    fetch:async path=>{if(path!=="/api/telemetry")throw Error("Unexpected fetch: "+path);return {ok:true,json:async()=>({ram_total_bytes:1,ram_available_bytes:1,load_1m:0,logical_cpus:1})};},
    setTimeout(fn,ms){const id=++nextTimer;timers.set(id,{fn,ms});return id;},
    clearTimeout(id){timers.delete(id);}
  });
  return {node,stream,requests,recorders,timers,events,record:()=>node("record").onclick(),interrupt:()=>node("stopAudio").onclick()};
}

test("stale microphone rejection cannot stop the next recording",async()=>{
  const h=harness();
  const first=h.record();await flush();
  expect(h.requests.length).toBe(1);
  await h.interrupt();
  const second=h.record();await flush();
  const live=h.stream();h.requests[1].resolve(live);await second;
  h.requests[0].reject(Error("old permission denied"));await first;
  expect(live.track.stops).toBe(0);
  expect(live.source.disconnects).toBe(0);
  expect(h.recorders[0].state).toBe("recording");
  expect(h.node("state").textContent).toBe("LISTENING");
  expect(h.node("record").textContent).toBe("Stop & send");
  await h.interrupt();
  expect(live.track.stops).toBe(1);
  expect(live.source.disconnects).toBe(1);
});

test("previous native replay pauses before microphone acquisition",async()=>{
  const h=harness(),audio=h.node("audio");
  audio.paused=false;
  const pending=h.record();await flush();
  expect(audio.paused).toBe(true);
  expect(audio.pauseCount).toBe(1);
  expect(h.events.slice(0,2)).toEqual(["pause","getUserMedia"]);
  const live=h.stream();h.requests[0].resolve(live);await pending;
  expect(h.node("state").textContent).toBe("LISTENING");
  await h.interrupt();
});

test("late successful permission request disposes only its own stream",async()=>{
  const h=harness();
  const first=h.record();await flush();await h.interrupt();
  const second=h.record();await flush();
  const live=h.stream();h.requests[1].resolve(live);await second;
  const late=h.stream();h.requests[0].resolve(late);await first;
  expect(late.track.stops).toBe(1);
  expect(live.track.stops).toBe(0);
  expect(live.source.disconnects).toBe(0);
  expect(h.recorders.length).toBe(1);
  await h.interrupt();
});

test("stale stop callback cannot clear new recording timer or resources",async()=>{
  const h=harness(),old=h.stream();
  const first=h.record();await flush();h.requests[0].resolve(old);await first;
  const oldRecorder=h.recorders[0];
  await h.interrupt();
  const second=h.record();await flush();
  const live=h.stream();h.requests[1].resolve(live);await second;
  const newTimer=[...h.timers].find(([,t])=>t.ms===29000);
  expect(newTimer).toBeDefined();
  await oldRecorder.onstop();
  expect(h.timers.has(newTimer[0])).toBe(true);
  expect(old.track.stops).toBe(1);
  expect(old.source.disconnects).toBe(1);
  expect(live.track.stops).toBe(0);
  expect(h.node("record").textContent).toBe("Stop & send");
  await h.interrupt();
});

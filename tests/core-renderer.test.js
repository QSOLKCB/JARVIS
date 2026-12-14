import {test,expect} from "bun:test";
import {core,profiles,dimensions,bandsFromFFT,bootEnvelope} from "../web/core.js";

test("bounded backing buffers and explicit quality fallback",()=>{
  for(const [key,p] of Object.entries(profiles)){
    for(const [w,h,d] of [[1920,1080,2],[10000,10000,4],[1,1,1],[0,0,NaN],[320,10000,3]]){
      const [a,b]=dimensions(w,h,d,key,2048);
      expect(a>=1&&b>=1&&a*b<=p.pixels&&a<=2048&&b<=2048).toBe(true);
    }
  }
  expect(dimensions(500,300,1,"constructor")).toEqual(dimensions(500,300,1,"standard"));
});
test("measured FFT bands separate bass, mid and treble",()=>{
  const bins=new Uint8Array(512);
  expect(bandsFromFFT(bins,48000,1024)).toEqual([0,0,0]);
  bins[2]=255;
  const bass=bandsFromFFT(bins,48000,1024);
  expect(bass[0]).toBeGreaterThan(0);expect(bass.slice(1)).toEqual([0,0]);
  bins.fill(0);bins[20]=255;
  const mid=bandsFromFFT(bins,48000,1024);
  expect(mid[1]).toBeGreaterThan(0);expect(mid[0]).toBe(0);expect(mid[2]).toBe(0);
  bins.fill(0);bins[80]=255;
  const high=bandsFromFFT(bins,48000,1024);
  expect(high[2]).toBeGreaterThan(0);expect(high.slice(0,2)).toEqual([0,0]);
  expect(bandsFromFFT(bins,0,1024)).toEqual([0,0,0]);
});
test("boot visual envelope is bounded",()=>{
  expect(bootEnvelope(-1)).toBe(0);expect(bootEnvelope(.8)).toBe(.5);expect(bootEnvelope(99)).toBe(1);
});
test("unavailable WebGL is truthful and controls remain callable",()=>{
  const status={};
  const r=core({getContext:()=>null},status);
  expect(status.textContent).toContain("unavailable");expect(r.inspect()).toBe(null);
  r("BOOTING");r.setQuality("ultra");r.dispose();
});
test("mocked renderer lifecycle: one RAF, bounded allocations, context restoration and disposal",()=>{
  let id=0,raf=new Map(),events=new Map(),docEvents=new Map(),live=new Set(),draws=0;
  const originals=Object.fromEntries(["requestAnimationFrame","cancelAnimationFrame","document"].map(k=>[k,Object.getOwnPropertyDescriptor(globalThis,k)]));
  const assign=(k,v)=>Object.defineProperty(globalThis,k,{configurable:true,writable:true,value:v});
  const doc={hidden:false,addEventListener:(n,f)=>docEvents.set(n,f),removeEventListener:n=>docEvents.delete(n)};
  assign("requestAnimationFrame",fn=>{raf.set(++id,fn);return id;});
  assign("cancelAnimationFrame",i=>raf.delete(i));
  assign("document",doc);
  let r;
  try{
    const resource=()=>{const v={id:++id};live.add(v);return v;},del=v=>live.delete(v);
    const enums={MAX_TEXTURE_SIZE:1,COMPILE_STATUS:2,LINK_STATUS:3,FRAMEBUFFER_COMPLETE:4,NO_ERROR:0};
    const gl=new Proxy({...enums,getParameter:()=>4096,getShaderParameter:()=>true,
      getProgramParameter:()=>true,checkFramebufferStatus:()=>4,getError:()=>0,isContextLost:()=>false,
      getUniformLocation:()=>null,readPixels:(...args)=>args.at(-1).set([3,7,12,255]),drawArrays:()=>draws++},
      {get:(t,k)=>k in t?t[k]:k.startsWith("create")?resource:k.startsWith("delete")?del:()=>{}});
    const canvas={clientWidth:700,clientHeight:500,getContext:()=>gl,
      addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
    const status={textContent:""};
    r=core(canvas,status);
    const step=ms=>{expect(raf.size).toBe(1);const [[i,f]]=raf;raf.delete(i);f(ms);};
    step(16);expect(status.textContent).toContain("36,000 particles");expect(draws).toBe(9);
    const allocated=live.size;
    r.setQuality("ultra");step(32);expect(status.textContent).toContain("72,000 particles");expect(live.size).toBe(allocated);
    r.setQuality("constructor");expect(r.inspect().quality).toBe("ultra");
    canvas.clientWidth=320;step(48);expect(live.size).toBe(allocated);
    expect(r.inspect().frames).toBe(3);
    doc.hidden=true;docEvents.get("visibilitychange")();expect(raf.size).toBe(0);
    doc.hidden=false;docEvents.get("visibilitychange")();step(64);
    let prevented=false;events.get("webglcontextlost")({preventDefault(){prevented=true;}});
    expect(prevented).toBe(true);expect(raf.size).toBe(0);expect(r.inspect().lost).toBe(true);
    live.clear(); // A real context loss invalidates all GL allocations.
    events.get("webglcontextrestored")();step(80);expect(r.inspect().lost).toBe(false);
    r.dispose();expect(raf.size).toBe(0);expect(live.size).toBe(0);expect(events.size).toBe(0);expect(docEvents.size).toBe(0);
    r.dispose();expect(r.inspect().disposed).toBe(true);
  }finally{
    r?.dispose();
    for(const [k,v] of Object.entries(originals)){if(v)Object.defineProperty(globalThis,k,v);else delete globalThis[k];}
  }
});

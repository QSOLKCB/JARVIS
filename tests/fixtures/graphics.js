// Only served by scripts/browser-smoke.sh, never by the production server.
import {core,profiles} from "/core.js";
const canvas=document.querySelector("#core"),status=document.querySelector("#graphics");
const result=document.querySelector("#result"),observations=[];
const assert=(v,msg)=>{if(!v)throw Error(msg);};
async function waitFor(predicate){
  for(let i=0;i<180;i++){
    if(predicate())return;
    if(status.textContent.includes("WebGL error")||status.textContent.includes("unavailable")||status.textContent.includes("restore error"))throw Error(status.textContent);
    await new Promise(resolve=>requestAnimationFrame(resolve));
  }
  throw Error("Renderer wait exceeded frame budget: "+status.textContent);
}
let r;
try{
  r=core(canvas,status,{quality:"standard",reducedMotion:true});
  assert(r.inspect()!==null,"WebGL2 not available");
  const gl=canvas.getContext("webgl2");
  for(const key of ["standard","economy","ultra"]){
    const before=r.inspect().frames;
    r.setQuality(key);
    await waitFor(()=>r.inspect().frames>before&&status.textContent.includes(key.toUpperCase()));
    const evidence=r.inspect(),[w,h]=evidence.dimensions;
    assert(w*h<=profiles[key].pixels,"Exceeded pixel budget");
    assert(status.textContent.includes(profiles[key].particles.toLocaleString("en-US")+" particles"),"Incorrect draw count");
    const {center,corner}=evidence.pixelProbe;
    assert(center[3]===255&&corner[3]===255,"Invalid framebuffer alpha");
    assert(center.slice(0,3).reduce((a,b)=>a+b,0)>corner.slice(0,3).reduce((a,b)=>a+b,0)+8,"Core has no measured central contrast");
    assert(gl.getError()===gl.NO_ERROR,"WebGL2 error");
    observations.push({case:"quality",...evidence,status:status.textContent});
  }
  const before=r.inspect().frames;
  r("LISTENING",.8,[.8,.3,.1]);
  await waitFor(()=>r.inspect().frames>before);
  assert(gl.getError()===gl.NO_ERROR,"Audio-reactive draw error");
  observations.push({case:"audio_reactive_draw",frames:r.inspect().frames});
  const ext=gl.getExtension("WEBGL_lose_context");
  assert(ext,"Context-loss extension unavailable");
  ext.loseContext();
  await waitFor(()=>r.inspect().lost);
  observations.push({case:"context_lost",status:status.textContent});
  // Restore only after the lost event has been delivered and preventDefault called.
  await new Promise(resolve=>setTimeout(resolve,100));
  ext.restoreContext();
  const lostFrame=r.inspect().frames;
  await waitFor(()=>!r.inspect().lost&&r.inspect().frames>lostFrame&&status.textContent.includes("ULTRA"));
  observations.push({case:"context_restored",...r.inspect()});
  r.dispose();
  const stopped=r.inspect().frames;
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  assert(r.inspect().frames===stopped&&r.inspect().disposed,"Renderer ran after disposal");
  observations.push({case:"disposed",frames:stopped});
  result.textContent=JSON.stringify({status:"PASS",scope:"actual software WebGL2, reduced-motion fixed pose",observations});
}catch(e){
  result.textContent=JSON.stringify({status:"FAIL",error:String(e),observations});
}finally{r?.dispose();}
// Signal completion after all asynchronous checks have settled. The smoke
// runner waits for this terminal envelope, never for an arbitrary DOM dump.
const response=await fetch("/graphics-complete",{
  method:"POST",headers:{"Content-Type":"application/json","X-Jarvis":"1"},
  body:JSON.stringify({receipt:JSON.parse(result.textContent),html:document.documentElement.outerHTML})
});
if(!response.ok)throw Error("Graphics completion rejected: HTTP "+response.status);


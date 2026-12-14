export const states=Object.freeze({IDLE:0,LISTENING:1,TRANSCRIBING:2,THINKING:3,SPEAKING:4,ERROR:5,SYNTHESIZING:6,BOOTING:7,INTERRUPTED:8,INCOMPLETE:9});
export const profiles=Object.freeze({
  economy:Object.freeze({particles:12000,pixels:360000,dpr:1,trail:.86,bloom:.48}),
  standard:Object.freeze({particles:36000,pixels:900000,dpr:1.5,trail:.91,bloom:.75}),
  ultra:Object.freeze({particles:72000,pixels:1600000,dpr:2,trail:.94,bloom:1.05})
});
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,Number.isFinite(x)?x:lo));
export function dimensions(width,height,dpr,profile,maxTexture=4096){
  const p=Object.hasOwn(profiles,profile)?profiles[profile]:profiles.standard;
  const w=Math.max(1,Number.isFinite(width)?width:1),h=Math.max(1,Number.isFinite(height)?height:1);
  const scale=Math.min(clamp(dpr,1,p.dpr),Math.sqrt(p.pixels/(w*h)),maxTexture/w,maxTexture/h);
  return [Math.max(1,Math.floor(w*scale)),Math.max(1,Math.floor(h*scale))];
}
export function bandsFromFFT(data,sampleRate,fftSize){
  if(!data?.length||!(sampleRate>0)||!(fftSize>0))return [0,0,0];
  const hz=sampleRate/fftSize;
  return [[40,250],[250,2200],[2200,8000]].map(([lo,hi])=>{
    const first=Math.max(1,Math.ceil(lo/hz)),last=Math.min(data.length,Math.ceil(hi/hz));
    let sum=0;for(let i=first;i<last;i++)sum+=data[i]/255;
    return last>first?clamp(sum/(last-first),0,1):0;
  });
}
export function bootEnvelope(seconds){return clamp(seconds/1.6,0,1);}
// Fullscreen triangle spans the viewport (vertices at -1,-1; 3,-1; -1,3).
const FULL=`#version 300 es
precision highp float;
out vec2 uv;
void main(){vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}
`;
const PARTICLES=`#version 300 es
precision highp float;
uniform float t,mode,energy,aspect,pixel,count,boot;
uniform vec3 bands;
out vec3 color;
mat2 rot(float a){return mat2(cos(a),-sin(a),sin(a),cos(a));}
void main(){
 float i=float(gl_VertexID),q=(i+.5)/count;
 float z=1.-2.*q,r=sqrt(max(0.,1.-z*z));
 float a=i*2.39996323+t*(.38+.36*energy);
 float wave=sin(7.*a+z*15.-t*2.4)*sin(z*11.+t*1.1);
 float shell=.65+.19*sin(i*.007)+.075*wave+.13*bands.x;
 vec3 p=vec3(r*cos(a),z,r*sin(a))*shell;
 p.xz=rot(t*.28)*p.xz;p.yz=rot(.45+sin(t*.24)*.27)*p.yz;
 p*=mix(.17,1.,boot);float depth=2.55+p.z;
 vec2 pos=p.xy*2.05/depth;pos.x/=aspect;
 gl_Position=vec4(pos,0.,1.);
 gl_PointSize=clamp((.8+2.2/depth+energy*1.8+bands.z)*pixel,1.,8.);
 vec3 cold=vec3(.015,.26,.57),hot=vec3(.23,.92,1.);
 color=mix(cold,hot,clamp(.38+.46*wave+.34*bands.y,0.,1.));
 if(mode==5.||mode==8.)color=mix(color,vec3(1.,.09,.045),.78);
 else if(mode==3.||mode==7.||mode==9.)color=mix(color,vec3(1.,.50,.07),.58);
 color*=.45+.55*boot;
}`;
const POINT=`#version 300 es
precision highp float;
in vec3 color;out vec4 frag;
void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;frag=vec4(color,exp(-4.5*d*d)*.55);}
`;
const RINGS=`#version 300 es
precision highp float;
uniform float t,aspect,energy,boot,mode;
uniform int ring;
out vec3 color;
mat2 rot(float a){return mat2(cos(a),-sin(a),sin(a),cos(a));}
void main(){float k=float(ring),a=float(gl_VertexID)*6.2831853/192.;float r=.92+k*.085;
 vec3 p=vec3(cos(a)*r,sin(a)*r,0.);p.yz=rot(.48+k*.48)*p.yz;p.xz=rot(t*(.12+k*.035)+k*1.7)*p.xz;p.xy=rot(k*.67-t*.05)*p.xy;
 vec2 v=p.xy*2.05/(2.55+p.z);v.x/=aspect;gl_Position=vec4(v*mix(.25,1.,boot),0.,1.);
 color=mix(vec3(.015,.38,.65),vec3(.28,.95,1.),.25+.35*sin(a*5.-t*1.8)+energy*.3);
 if(mode==5.||mode==8.)color=vec3(.9,.16,.065);else if(mode==3.||mode==7.||mode==9.)color=mix(color,vec3(1.,.52,.1),.55);
}`;
const LINE=`#version 300 es
precision highp float;
in vec3 color;out vec4 frag;void main(){frag=vec4(color,.72);}
`;
const SCENE=`#version 300 es
precision highp float;
in vec2 uv;out vec4 frag;
uniform sampler2D history;
uniform float t,aspect,energy,decay,boot,mode;
uniform vec3 bands;
void main(){vec2 p=(uv-.5)*2.;p.x*=aspect;float r=length(p),a=atan(p.y,p.x);
 float ribbon=sin(14.*r-4.*a-t*1.7)+sin(11.*r+5.*a+t*1.3);
 float halo=exp(-18.*abs(r-.54))*.11;
 float nucleus=exp(-8.*r*r)*(.09+.09*bands.x);
 float filaments=pow(max(0.,.5+.25*ribbon),5.)*exp(-5.*r*r)*.23;
 vec3 tint=vec3(.025,.34,.60);
 if(mode==5.||mode==8.)tint=vec3(.72,.08,.035);else if(mode==3.||mode==7.||mode==9.)tint=vec3(.64,.30,.045);
 vec3 last=max(texture(history,uv).rgb*decay-vec3(.003),vec3(0.));
 vec3 plasma=tint*(halo+nucleus+filaments)*boot*(1.+energy*.5+bands.y*.35);
 frag=vec4(max(last,plasma),1.);
}`;
const BLUR=`#version 300 es
precision highp float;
in vec2 uv;out vec4 frag;uniform sampler2D sourceTex;uniform vec2 stepUV;uniform int extract;
vec3 sampleAt(vec2 p){vec3 c=texture(sourceTex,p).rgb;return extract==1?max(c-vec3(.12),vec3(0.)):c;}
void main(){vec3 c=sampleAt(uv)*.227027;c+=(sampleAt(uv+stepUV*1.384615)+sampleAt(uv-stepUV*1.384615))*.316216;c+=(sampleAt(uv+stepUV*3.230769)+sampleAt(uv-stepUV*3.230769))*.070270;frag=vec4(c,1.);}
`;
const COMPOSITE=`#version 300 es
precision highp float;
in vec2 uv;out vec4 frag;uniform sampler2D sourceTex,glow;uniform float strength,aspect,t,boot,energy;
void main(){vec2 p=(uv-.5)*2.;p.x*=aspect;float r=length(p),a=atan(p.y,p.x);
 vec3 c=texture(sourceTex,uv).rgb+texture(glow,uv).rgb*strength;
 float ticks=step(.91,cos(a*96.))*smoothstep(.87,.885,r)*(1.-smoothstep(.91,.925,r));
 float circle=1.-smoothstep(.001,.006,abs(r-.94));
 float scan=pow(max(0.,cos(a-t*.55)),70.)*exp(-36.*abs(r-.94));
 c+=vec3(.025,.24,.39)*(ticks*.56+circle*.25+scan*.85)*boot;
 c+=vec3(.003,.009,.015);c=1.-exp(-c*1.45);frag=vec4(c,1.);
}`;
export function core(canvas,status,{quality="standard",reducedMotion=false}={}){
  const gl=canvas.getContext("webgl2",{alpha:false,antialias:false});
  if(!gl){status.textContent="WebGL2 unavailable — no simulated fallback";return Object.assign(()=>{},{setQuality(){},dispose(){},inspect(){return null;}});}
  let name=Object.hasOwn(profiles,quality)?quality:"standard",mode=0,energy=0,bands=[0,0,0],lost=false,disposed=false,raf=0,resources=null,targets=null,first=true,bootAt=null,bootPending=false,last=null,elapsed=0,textureLimit=4096,frames=0,pixelProbe=null;

  function compile(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)){const msg=gl.getShaderInfoLog(s);gl.deleteShader(s);throw Error(msg);}return s;}
  function program(vertex,fragment){let v,f,p;try{v=compile(gl.VERTEX_SHADER,vertex);f=compile(gl.FRAGMENT_SHADER,fragment);p=gl.createProgram();gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return {p,uniforms:new Map()};}catch(e){if(p)gl.deleteProgram(p);throw e;}finally{if(v)gl.deleteShader(v);if(f)gl.deleteShader(f);}}
  function destroyTargets(){if(!targets)return;for(const t of [...targets.scene,...targets.blur]){gl.deleteFramebuffer(t.fbo);gl.deleteTexture(t.tex);}targets=null;}
  function destroy(){destroyTargets();if(resources){for(const p of resources.programs)gl.deleteProgram(p.p);gl.deleteVertexArray(resources.vao);resources=null;}}
  function init(){textureLimit=Math.min(4096,gl.getParameter(gl.MAX_TEXTURE_SIZE));resources={programs:[],vao:gl.createVertexArray()};try{for(const pair of [[FULL,SCENE],[PARTICLES,POINT],[RINGS,LINE],[FULL,BLUR],[FULL,COMPOSITE]])resources.programs.push(program(...pair));gl.bindVertexArray(resources.vao);gl.disable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);first=true;status.textContent="WebGL2 initializing";}catch(e){destroy();throw e;}}
  function target(w,h){const tex=gl.createTexture(),fbo=gl.createFramebuffer();try{gl.bindTexture(gl.TEXTURE_2D,tex);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("Framebuffer incomplete");gl.viewport(0,0,w,h);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);return {tex,fbo,w,h};}catch(e){gl.deleteFramebuffer(fbo);gl.deleteTexture(tex);throw e;}}
  function resize(){const [w,h]=dimensions(canvas.clientWidth,canvas.clientHeight,globalThis.devicePixelRatio||1,name,textureLimit);if(targets&&targets.w===w&&targets.h===h)return;destroyTargets();canvas.width=w;canvas.height=h;targets={w,h,scene:[],blur:[],front:0};try{for(let i=0;i<2;i++){targets.scene.push(target(w,h));targets.blur.push(target(Math.max(1,w>>1),Math.max(1,h>>1)));}}catch(e){destroyTargets();throw e;}first=true;}
  function use(index){const p=resources.programs[index];gl.useProgram(p.p);return p;}
  function loc(p,key){if(!p.uniforms.has(key))p.uniforms.set(key,gl.getUniformLocation(p.p,key));return p.uniforms.get(key);}
  const f=(p,k,v)=>gl.uniform1f(loc(p,k),v),i=(p,k,v)=>gl.uniform1i(loc(p,k),v),v2=(p,k,x,y)=>gl.uniform2f(loc(p,k),x,y),v3=(p,k,v)=>gl.uniform3f(loc(p,k),...v);
  function bind(t){gl.bindFramebuffer(gl.FRAMEBUFFER,t?.fbo||null);gl.viewport(0,0,t?.w||targets.w,t?.h||targets.h);}
  function tex(p,key,t,unit){gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,t.tex);i(p,key,unit);}
  const quad=()=>gl.drawArrays(gl.TRIANGLES,0,3);
  function common(p,t,aspect,boot){f(p,"t",t);f(p,"aspect",aspect);f(p,"energy",energy);f(p,"mode",mode);f(p,"boot",boot);v3(p,"bands",bands);}
  function schedule(){if(!disposed&&!lost&&resources&&!raf&&!globalThis.document?.hidden)raf=requestAnimationFrame(frame);}
  function frame(ms){raf=0;if(disposed||lost)return;try{
    resize();const p=profiles[name],aspect=targets.w/targets.h,dt=last===null?1/60:clamp((ms-last)/1000,0,.1);last=ms;if(!reducedMotion)elapsed+=dt;
    if(bootPending){bootAt=ms;bootPending=false;}
    const boot=reducedMotion||bootAt===null?1:bootEnvelope((ms-bootAt)/1000),t=elapsed;
    const back=targets.scene[1-targets.front],front=targets.scene[targets.front],blur0=targets.blur[0],blur1=targets.blur[1];
    gl.disable(gl.BLEND);bind(back);let s=use(0);common(s,t,aspect,boot);f(s,"decay",reducedMotion?0:Math.pow(p.trail,dt*60));tex(s,"history",front,0);quad();
    gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE);s=use(1);common(s,t,aspect,boot);f(s,"count",p.particles);f(s,"pixel",clamp(targets.w/Math.max(1,canvas.clientWidth),.5,2));gl.drawArrays(gl.POINTS,0,p.particles);
    s=use(2);common(s,t,aspect,boot);for(let r=0;r<4;r++){i(s,"ring",r);gl.drawArrays(gl.LINE_LOOP,0,192);}gl.disable(gl.BLEND);
    s=use(3);bind(blur0);tex(s,"sourceTex",back,0);v2(s,"stepUV",2/targets.w,0);i(s,"extract",1);quad();bind(blur1);tex(s,"sourceTex",blur0,0);v2(s,"stepUV",0,1/blur0.h);i(s,"extract",0);quad();
    bind(null);s=use(4);common(s,t,aspect,boot);tex(s,"sourceTex",back,0);tex(s,"glow",blur1,1);f(s,"strength",p.bloom);quad();targets.front=1-targets.front;frames++;
    if(first){first=false;const err=gl.getError();if(err!==gl.NO_ERROR)throw Error("WebGL draw error "+err);const px=new Uint8Array(4);gl.readPixels(targets.w>>1,targets.h>>1,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);const edge=new Uint8Array(4);gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,edge);if(gl.getError()!==gl.NO_ERROR||px[0]+px[1]+px[2]===0)throw Error("WebGL pixel check failed");pixelProbe={center:Array.from(px),corner:Array.from(edge)};status.textContent="WebGL2 // "+p.particles.toLocaleString("en-US")+" particles // "+name.toUpperCase()+" // bloom + trails";}
    schedule();
  }catch(e){if(gl.isContextLost()){onLost({preventDefault(){}});return;}status.textContent="WebGL error: "+e.message;destroy();}}
  function onLost(e){e.preventDefault();lost=true;if(raf)cancelAnimationFrame(raf);raf=0;resources=null;targets=null;pixelProbe=null;last=null;status.textContent="WebGL2 context lost";}
  function onRestore(){if(disposed)return;lost=false;try{init();schedule();}catch(e){status.textContent="WebGL restore error: "+e.message;}}
  function visibility(){if(globalThis.document?.hidden){if(raf)cancelAnimationFrame(raf);raf=0;last=null;}else schedule();}
  canvas.addEventListener("webglcontextlost",onLost);canvas.addEventListener("webglcontextrestored",onRestore);globalThis.document?.addEventListener("visibilitychange",visibility);
  const update=(state,amplitude=0,spectrum=[0,0,0])=>{const next=states[state]??0;if(next===states.BOOTING&&mode!==next)bootPending=true;mode=next;energy=clamp(amplitude,0,1);bands=[0,1,2].map(k=>clamp(spectrum?.[k],0,1));};
  update.setQuality=value=>{if(!Object.hasOwn(profiles,value)||value===name||disposed)return;name=value;if(!lost&&!disposed){destroyTargets();if(resources)schedule();}};
  update.inspect=()=>({quality:name,frames,lost,disposed,dimensions:targets?[targets.w,targets.h]:null,pixelProbe:pixelProbe?{center:[...pixelProbe.center],corner:[...pixelProbe.corner]}:null});
  update.dispose=()=>{if(disposed)return;disposed=true;if(raf)cancelAnimationFrame(raf);raf=0;if(!lost)destroy();canvas.removeEventListener("webglcontextlost",onLost);canvas.removeEventListener("webglcontextrestored",onRestore);globalThis.document?.removeEventListener("visibilitychange",visibility);};
  try{init();schedule();}catch(e){update.dispose();throw e;}
  return update;
}

export const states = Object.freeze({IDLE:0, LISTENING:1, TRANSCRIBING:2, THINKING:3, SPEAKING:4, ERROR:5, SYNTHESIZING:6, BOOTING:7, INTERRUPTED:8, INCOMPLETE:9});
export function core(canvas, status) {
  const gl = canvas.getContext("webgl2", {alpha:false, antialias:false});
  if (!gl) { status.textContent = "WebGL2 unavailable — no simulated fallback"; return ()=>{}; }
  const vertex = "#version 300 es\nprecision highp float;\nuniform float t, energy, mode, aspect, pixel;\nout vec3 color;\nvoid main(){float i=float(gl_VertexID);float z=1.0-2.0*(i+.5)/24000.0;float a=i*2.399963+t*(.24+mode*.065);float r=sqrt(1.0-z*z);vec3 p=vec3(r*cos(a),z,r*sin(a));float w=sin(i*.013+t*2.0)*.055; float band=sin(a*5.0+z*10.0-t*1.7);p*=.78+w+energy*.18+band*.045;float b=t*.20+sin(t*.4)*.3; p.xz=mat2(cos(b),-sin(b),sin(b),cos(b))*p.xz; float depth=2.4+p.z;gl_Position=vec4(p.x*2.2/aspect/depth,p.y*2.2/depth,0.,1.);gl_PointSize=(1.8+2.8/depth+energy*3.)*pixel;vec3 c=mix(vec3(.02,.36,.58),vec3(.35,1.,1.),(p.z+.8)/1.6);if(mode==5.||mode==8.)c=vec3(1.,.18,.08);else if(mode==3.||mode==7.||mode==9.)c=mix(c,vec3(1.,.65,.18),.5);color=c;}";
  const fragment = "#version 300 es\nprecision mediump float;in vec3 color;out vec4 frag;void main(){float d=length(gl_PointCoord-.5);if(d>.5)discard;frag=vec4(color,exp(-d*d*24.)*.85);}";
  function shader(type, src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
  const program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,vertex));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);
  const uniforms=Object.fromEntries(["t","energy","mode","aspect","pixel"].map(n=>[n,gl.getUniformLocation(program,n)]));
  gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE);gl.clearColor(.005,.025,.045,1);
  let mode=0,energy=0,lost=false;
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();lost=true;status.textContent="GPU context lost; reload to restore";});
  status.textContent="WebGL2 initializing";
  let first=true;
  function frame(ms){if(lost)return;const ratio=Math.min(devicePixelRatio||1,2);const w=Math.max(1,Math.round(canvas.clientWidth*ratio)),h=Math.max(1,Math.round(canvas.clientHeight*ratio));if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT);gl.uniform1f(uniforms.t,ms/1000);gl.uniform1f(uniforms.mode,mode);gl.uniform1f(uniforms.energy,energy);gl.uniform1f(uniforms.aspect,w/h);gl.uniform1f(uniforms.pixel,ratio);gl.drawArrays(gl.POINTS,0,24000);if(first){first=false;status.textContent=gl.getError()===gl.NO_ERROR?"WebGL2 // 24,000 particles":"WebGL draw failed";}requestAnimationFrame(frame);}
  requestAnimationFrame(frame);
  return (state, amplitude=0)=>{mode=states[state]??0;energy=Math.min(1,Math.max(0,amplitude));};
}

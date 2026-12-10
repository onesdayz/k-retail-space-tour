// All geometry, lights, collision maps and camera coordinates use metres, Z up.
// Textures are embedded as base64 scripts in assets/embed so the tour also works from file://,
// where WebGL refuses image files as cross-origin. Falls back to the plain file over http(s).
window.embeddedImages=window.embeddedImages||{};
function embeddedImage(url){
  if(url.startsWith('data:'))return Promise.resolve(url);
  const path=url.split('?')[0],name=path.replace(/^assets\//,'').replace(/\.webp$/,'');
  return new Promise(resolve=>{
    const done=()=>{const data=window.embeddedImages[path];delete window.embeddedImages[path];resolve(data||url);};
    const js=document.createElement('script');js.src='assets/embed/'+name+'.js?v=50'+(location.search.includes('dev')?'&t='+Date.now():'');
    js.onload=()=>{js.remove();done();};js.onerror=()=>{js.remove();done();};document.head.append(js);
  });
}
function createProgram(gl, vertex, fragment) {
  const program=gl.createProgram();
  for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const shader=gl.createShader(type);
    gl.shaderSource(shader,source);gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program,shader);gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  return program;
}
function uniforms(gl,program,names){
  return Object.fromEntries(names.split(' ').map(name=>[name,gl.getUniformLocation(program,name)]));
}
const projection= `
uniform vec3 eye,right,up,forward;
uniform vec2 focal;
vec4 project(vec3 p){
  vec3 d=p-eye;float z=dot(d,forward);
  return vec4(dot(d,right)*focal.x,dot(d,up)*focal.y,1.001*z-.056,z);
}`;
const reflection= `
uniform sampler2D environment;uniform vec3 eye;uniform vec2 room;
vec3 reflected(vec3 p,vec3 n,float roughness){
  vec3 ray=reflect(normalize(p-eye),n);
  vec3 edge=mix(vec3(0),vec3(room,3.1),step(vec3(0),ray));
  vec3 dist=(edge-clamp(p,vec3(.001),vec3(room,3.1)-.001))/(ray+vec3(.00001));
  float t=max(.01,min(dist.x,min(dist.y,dist.z)));
  vec3 probe=vec3(room*.5,1.5);
  vec3 envDir=normalize(p+ray*t-probe);
  vec2 uv=vec2(.5+atan(envDir.x,envDir.y)*.15915494,.5-asin(clamp(envDir.z,-1.,1.))*.31830989);
  return textureLod(environment,uv,roughness*7.).rgb;
}
float fresnel(vec3 view,vec3 n,float f0){
  return f0+(1.-f0)*pow(1.-clamp(abs(dot(view,n)),0.,1.),5.);
}
// Window and ceiling reflections on polished dielectric surfaces.
vec3 glassSpec(vec3 p,vec3 N,vec3 V){
  vec3 ray=reflect(-V,N);
  float ribbons=0.;
  for(int i=0;i<2;i++){
    vec3 toPanel=normalize(vec3(i==0?-.80:.62,i==0?-.48:.75,.39));
    vec3 across=normalize(cross(toPanel,vec3(0.,0.,1.)));
    float width=dot(ray,across),height=dot(ray,cross(across,toPanel));
    ribbons+=max(dot(ray,toPanel),0.)*exp(-width*width*850.-height*height*6.);
  }
  return reflected(p,N,.075)*(.19+.65*fresnel(V,N,.04))+vec3(.92,.89,.80)*ribbons*.66;
}
float noise2(vec2 p){
  vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  vec3 p3=fract(vec3(i.xyx)*.1031);p3+=dot(p3,p3.yzx+33.33);
  float a=fract((p3.x+p3.y)*p3.z);
  return .56*a+.44*sin(dot(p,vec2(.43,.67))+sin(p.y*.94));
}`;
// Recessed downlights on a regular ceiling grid (the store builder places the fittings on the
// same grid). Each fragment sums the nine nearest lamps: a cone-shaped diffuse term plus a
// glossy highlight, over a soft ambient fill.
const ceilingIllumination = `
uniform sampler2D lightField,displayField;
// Lighting response copied from ver01 (its baked light field replaced by the procedural lamp grid):
// warm pendant colour, ver01's diffuse/specular weights, then ver01's display bounce that lifts the midtones.
vec3 ceilingLight(vec3 c,vec3 p,vec3 N,vec3 V,float gloss){
  vec2 count=max(vec2(1.),floor(room/2.4+.5)),pitch=room/count;
  vec2 cell=floor(clamp(p.xy,vec2(0.),room-.001)/pitch);
  float sum=0.;vec3 moment=vec3(0.);
  for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){
    vec2 k=cell+vec2(float(i),float(j));
    if(any(lessThan(k,vec2(0.)))||any(greaterThanEqual(k,count)))continue;
    vec3 d=vec3((k+.5)*pitch,3.09)-p;
    float r2=dot(d,d);vec3 L=d*inversesqrt(r2);
    float w=(.45*smoothstep(.22,.8,L.z)+1.9*smoothstep(.84,.985,L.z))/(r2+1.);   // softer near-lamp falloff
    sum+=w;moment+=L*w;
  }
  moment=sum>0.?normalize(moment):vec3(0.,0.,1.);
  float light=1.-exp(-sum*.75);                 // smooth compression: no clipped hot zones
  float energy=1.75*light;                        // even falloff top to bottom (was 3*light^2)
  vec3 color=mix(vec3(.95,.985,1.),vec3(1.,.81,.57),.34);   // clean 3500-4000K retail white
  float diffuse=energy*(.42+.58*max(dot(N,moment),0.));    // wrapped: sides facing away from a lamp no longer drop to grey
  float spec=pow(max(dot(N,normalize(moment+V+.0001)),0.),mix(22.,72.,gloss));
  // ver01 albedos came from baked lightmaps (mid-tones); scale ours to the same exposure.
  c*=.84;
  return c*(.86+color*.46*diffuse)+color*(.041*diffuse+gloss*.21*spec*energy);
}
vec3 displayLight(vec3 c,vec3 p,vec3 N,vec3 V,float gloss){
  vec2 xy=clamp(p.xy/room,0.,1.);
  vec3 L=normalize(vec3(-.25,.18,.95));
  vec3 tint=mix(vec3(.98,.99,1.),vec3(1.,.936,.836),smoothstep(.46,.77,xy.x));
  float illuminance=.38+.2*clamp(p.z/3.1,0.,1.);
  float diffuse=.4+.6*max(dot(N,L),0.);
  float specular=pow(max(dot(N,normalize(V+L+.0001)),0.),32.)*gloss;
  vec3 headroom=max(vec3(0.),1.-clamp(c,0.,1.));
  vec3 fill=(.057+.026*max(N.z,0.))*vec3(1.,.979,.942);
  return c+headroom*((.09+c)*fill+tint*illuminance*((.105+.78*c)*diffuse+.085*specular));
}`;
function cameraUniforms(gl,u,camera,room,w,h){
  const rad=Math.PI/180,a=camera.yaw*rad,b=camera.pitch*rad;
  const c=Math.cos(a),s=Math.sin(a),cp=Math.cos(b),sp=Math.sin(b);
  gl.uniform3f(u.eye,camera.x,camera.y,camera.z??1.58);
  gl.uniform3f(u.right,c,-s,0);gl.uniform3f(u.up,-s*sp,-c*sp,cp);gl.uniform3f(u.forward,s*cp,c*cp,sp);
  const fy=(camera.zoom||1)/Math.tan(63*rad/2);gl.uniform2f(u.focal,fy*h/w,fy);gl.uniform2f(u.room,room.W,room.D);
}
// Lens response for the visible ceiling emitters. The visibility tiles are baked
// at the tour's eye height and use the same order as scene.ceilingLights.
class CeilingGlow {
  constructor(gl){
    this.gl=gl;
    const vertex=`#version 300 es
      layout(location=0) in vec4 emitter;
      uniform sampler2D lampVisibility;
      uniform ivec2 tileLayout;uniform vec2 room;
      uniform highp int lensPass;uniform vec3 ghost;   // ghost: position along the axis, size, gain
      out vec2 uv;out vec3 tint;out float strength,defocus,globe;
      ${projection}
      void main(){
        vec2 tiles=vec2(tileLayout),cells=vec2(textureSize(lampVisibility,0))/tiles;
        vec2 tile=vec2(gl_InstanceID%tileLayout.x,gl_InstanceID/tileLayout.x);
        vec2 sampleUV=(tile+(clamp(eye.xy/room,0.,1.)*(cells-1.)+.5)/cells)/tiles;
        float visible=textureLod(lampVisibility,sampleUV,0.).r;
        vec3 toward=normalize(eye-emitter.xyz);
        globe=step(.08,emitter.w);
        vec4 center=project(emitter.xyz+toward*emitter.w*1.01);
        vec2 ndc=center.xy/max(.01,center.w);
        float edge=max(abs(ndc.x),abs(ndc.y));
        if(center.w<.12||visible<.003||edge>(lensPass==0?1.3:1.0)){
          gl_Position=vec4(2.,2.,2.,1.);return;
        }
        uv=vec2((gl_VertexID==1||gl_VertexID==3)?1.:-1.,gl_VertexID>=2?1.:-1.);
        float angle=clamp(dot(forward,-toward),0.,1.);
        float facing=mix(smoothstep(.035,.45,-toward.z),1.,globe);
        strength=visible*facing*(.44+.56*angle);
        defocus=smoothstep(3.6,12.,center.w);
        tint=mix(emitter.w<.04?vec3(1.,.87,.69):vec3(.88,.95,1.),vec3(1.,.83,.60),globe);
        if(lensPass==0){
          float radius=emitter.w*mix(8.5,4.2,globe)+center.w*.012*defocus;
          gl_Position=center+vec4(uv*focal*radius,0.,0.);
        }else{
          // A faint internal reflection falls across the optical axis from the source.
          // only a few lamps flare: roughly one in five, and only when looked at almost straight on
          if(fract(sin(float(gl_InstanceID)*12.9898)*43758.5453)>.2){gl_Position=vec4(2.,2.,2.,1.);return;}
          strength*=smoothstep(.86,.995,angle)*(1.-smoothstep(.7,.95,edge))*ghost.z;
          float radius=(.016+.026*globe+.010*defocus)*ghost.y;
          gl_Position=vec4(ghost.x*ndc+uv*focal*radius,0.,1.);
        }
      }`;
    const fragment=`#version 300 es
      precision highp float;
      in vec2 uv;in vec3 tint;in float strength,defocus,globe;
      uniform highp int lensPass;uniform vec3 ghostTint;out vec4 pixel;
      float aperture(vec2 p){
        vec2 q=abs(p);
        return mix(length(p),max(q.y,.866025*q.x+.5*q.y),.62);
      }
      float ray(vec2 axis){
        float along=abs(dot(uv,axis));
        float across=abs(dot(uv,vec2(-axis.y,axis.x)));
        return exp(-across/(.009+.015*along)-3.1*along);
      }
      void main(){
        float r=length(uv),a=aperture(uv);
        if(lensPass!=0){
          float disc=1.-smoothstep(.67,.95,a);
          float rim=exp(-38.*abs(a-.75));
          pixel=vec4(mix(tint,ghostTint,.55),strength*(.11*disc+.08*rim));
          return;
        }
        float halo=.28*exp(-6.4*r*r)+.19*exp(-2.2*r*r);                   // warm core plus a wider soft bloom
        float flare=(ray(vec2(.99255,.12187))+.52*ray(vec2(.39073,.92050))
                    +.44*ray(vec2(-.60182,.79864)))*mix(.4,.2,globe);   // starburst streaks
        float blade=.28+.22*defocus;
        float bokeh=defocus*(.19*(1.-smoothstep(blade-.13,blade+.05,a))+
                             .095*exp(-25.*abs(a-blade)));
        pixel=vec4(tint,strength*(halo+flare+bokeh)*(1.-smoothstep(.76,1.,r)));
      }`;
    this.program=createProgram(gl,vertex,fragment);
    this.u=uniforms(gl,this.program,'eye right up forward focal room lampVisibility tileLayout lensPass ghost ghostTint');
    gl.useProgram(this.program);gl.uniform1i(this.u.lampVisibility,10);
  }
  prepare(lights){
    const gl=this.gl,vao=gl.createVertexArray();gl.bindVertexArray(vao);
    const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    const data=lights.flatMap(light=>light.slice(0,4));
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,4,gl.FLOAT,false,16,0);gl.vertexAttribDivisor(0,1);
    const columns=Math.ceil(Math.sqrt(lights.length));
    return {vao,buffer,count:lights.length,columns,rows:Math.ceil(lights.length/columns)};
  }
  draw(s,glow,cam,w,h){
    const gl=this.gl;gl.useProgram(this.program);gl.bindVertexArray(glow.vao);
    cameraUniforms(gl,this.u,cam,s,w,h);
    gl.uniform2i(this.u.tileLayout,glow.columns,glow.rows);
    gl.blendFunc(gl.SRC_ALPHA,gl.ONE);
    gl.uniform1i(this.u.lensPass,0);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,glow.count);
    gl.disable(gl.DEPTH_TEST);gl.uniform1i(this.u.lensPass,1);
    // lens flare: a chain of soft aperture ghosts along the line through the image centre
    for(const [pos,size,gain,r,g,b] of [[-.4,1.8,1,1,.86,.68],[-.95,3.2,.55,.7,.86,1],[.35,1.1,.6,.9,.78,1]]){
      gl.uniform3f(this.u.ghost,pos,size,gain);gl.uniform3f(this.u.ghostTint,r,g,b);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,glow.count);
    }
    gl.enable(gl.DEPTH_TEST);
  }
}
// Post-processing (after Filament / pmndrs practice): the scene renders into a 4x MSAA target, is
// resolved to colour + depth textures, then (1) scalable ambient occlusion from the depth buffer at
// half resolution, (2) a depth-aware blur of that AO, (3) a composite with soft bloom from the colour
// mip chain, gentle filmic shoulder and a light vignette.
class PostFX {
  constructor(gl){
    this.gl=gl;this.w=0;this.h=0;this.useAO=/[?&]ao/.test(location.search)||(!/[?&]noao/.test(location.search)&&!matchMedia('(pointer: coarse)').matches);   // phones: off by default (mobile depth resolves are too coarse for SSAO and drew stripes); ?ao forces it on
    this.samples=Math.min(4,gl.getParameter(gl.MAX_SAMPLES)||0);
    this.vao=gl.createVertexArray();
    const vs=`#version 300 es
      out vec2 uv;
      void main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);uv=p*.5+.5;gl_Position=vec4(p,0.,1.);}`;
    const depthFns=`
      uniform sampler2D depthTex;uniform vec2 focal;
      float viewZ(vec2 q){float d=texture(depthTex,q).r*2.-1.;return .056/max(1e-4,1.001-d);}
      vec3 viewPos(vec2 q){float z=viewZ(q);vec2 n=q*2.-1.;return vec3(n.x*z/focal.x,n.y*z/focal.y,z);}`;
    this.ao=createProgram(gl,vs,`#version 300 es
      precision highp float;in vec2 uv;out vec4 o;
      ${depthFns}
      uniform vec2 texel;uniform float radius;uniform int count;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
      void main(){
        vec3 P=viewPos(uv);
        if(P.z>40.){o=vec4(1.);return;}
        // Normal from the neighbour with the smaller depth step (no halos at silhouettes).
        vec3 l=viewPos(uv-vec2(texel.x,0.)),r=viewPos(uv+vec2(texel.x,0.));
        vec3 d=viewPos(uv-vec2(0.,texel.y)),u=viewPos(uv+vec2(0.,texel.y));
        vec3 dx=abs(r.z-P.z)<abs(P.z-l.z)?r-P:P-l,dy=abs(u.z-P.z)<abs(P.z-d.z)?u-P:P-d;
        vec3 N=normalize(cross(dx,dy));if(N.z>0.)N=-N;
        ivec2 ip=ivec2(gl_FragCoord.xy)&3;float a0=(float(ip.x*4+ip.y)*.0625+.03125)*6.2831853,occ=0.;   // fixed 4x4 pattern: no crawling noise, the blur removes it
        float R=radius*clamp(P.z*.18+.55,.6,1.6);
        for(int i=0;i<16;i++){
          if(i>=count)break;
          float fi=float(i)+.5,ang=a0+fi*2.39996,rr=sqrt(fi/float(count));
          vec3 t=normalize(abs(N.y)<.95?cross(N,vec3(0,1,0)):cross(N,vec3(1,0,0))),b=cross(N,t);
          vec3 dir=normalize(t*cos(ang)*rr+b*sin(ang)*rr+N*(.25+.75*sqrt(max(0.,1.-rr*rr))));
          vec3 S=P+dir*R*(.25+.75*fract(fi*.618+a0));
          vec2 q=vec2(S.x*focal.x/S.z,S.y*focal.y/S.z)*.5+.5;
          if(any(lessThan(q,vec2(0.)))||any(greaterThan(q,vec2(1.))))continue;
          float sz=viewZ(q);
          float range=smoothstep(0.,1.,R/max(1e-3,abs(P.z-sz)));
          occ+=step(sz,S.z-.02)*range;
        }
        o=vec4(vec3(1.-occ/float(count)),1.);
      }`);
    this.blur=createProgram(gl,vs,`#version 300 es
      precision highp float;in vec2 uv;out vec4 o;
      ${depthFns}
      uniform sampler2D aoTex;uniform vec2 texel;
      void main(){
        float z=viewZ(uv),sum=0.,wsum=0.;
        for(int y=-2;y<=2;y++)for(int x=-2;x<=2;x++){
          vec2 q=uv+vec2(x,y)*texel;
          float w=max(.08,exp(-abs(viewZ(q)-z)*6./max(.4,z*.15)));   // floor on the weight: the 4x4 pattern always gets blurred out
          sum+=texture(aoTex,q).r*w;wsum+=w;
        }
        o=vec4(vec3(sum/wsum),1.);
      }`);
    this.comp=createProgram(gl,vs,`#version 300 es
      precision highp float;in vec2 uv;out vec4 o;
      uniform sampler2D colorTex,aoTex,depthTex;uniform float aoStrength,bloomStrength,flareStrength,aa;uniform vec3 grade;
      float luma(vec3 c){return dot(c,vec3(.299,.587,.114));}
      // FXAA (3.11-style, quality preset ~12): finds the local edge from luma, blends along it.
      // Smooths the stair-steps MSAA cannot reach: texture lines, printed edges, thin rails.
      vec3 fxaa(vec2 p){   // explicit LOD 0: implicit derivatives are undefined inside the early-out branch (gave white speckles)
        vec2 px=1./vec2(textureSize(colorTex,0));
        vec3 cM=textureLod(colorTex,p,0.).rgb;
        float lM=luma(cM),lN=luma(textureLod(colorTex,p+vec2(0.,px.y),0.).rgb),lS=luma(textureLod(colorTex,p-vec2(0.,px.y),0.).rgb);
        float lE=luma(textureLod(colorTex,p+vec2(px.x,0.),0.).rgb),lW=luma(textureLod(colorTex,p-vec2(px.x,0.),0.).rgb);
        float lo=min(lM,min(min(lN,lS),min(lE,lW))),hi=max(lM,max(max(lN,lS),max(lE,lW))),range=hi-lo;
        if(range<max(.0312,hi*.125))return cM;
        float lNW=luma(textureLod(colorTex,p+vec2(-px.x,px.y),0.).rgb),lNE=luma(textureLod(colorTex,p+px,0.).rgb);
        float lSW=luma(textureLod(colorTex,p-px,0.).rgb),lSE=luma(textureLod(colorTex,p+vec2(px.x,-px.y),0.).rgb);
        vec2 dir=vec2(-((lNW+lNE)-(lSW+lSE)),(lNW+lSW)-(lNE+lSE));
        float reduce=max((lNW+lNE+lSW+lSE)*.03125,1./128.);
        dir=clamp(dir/(min(abs(dir.x),abs(dir.y))+reduce),vec2(-8.),vec2(8.))*px;
        vec3 a=.5*(textureLod(colorTex,p+dir*(1./3.-.5),0.).rgb+textureLod(colorTex,p+dir*(2./3.-.5),0.).rgb);
        vec3 b=a*.5+.25*(textureLod(colorTex,p-dir*.5,0.).rgb+textureLod(colorTex,p+dir*.5,0.).rgb);
        float lb=luma(b);
        return (lb<min(lo,min(min(lNW,lNE),min(lSW,lSE)))||lb>max(hi,max(max(lNW,lNE),max(lSW,lSE))))?a:b;
      }
      void main(){
        vec3 c=aa>.5?fxaa(uv):textureLod(colorTex,uv,0.).rgb;
        float ao=texture(aoTex,uv).r;
        c*=mix(1.,ao,aoStrength);
        // gentle clarity: unsharp mask against the half-res mip, so prints and edges read crisply
        vec3 soft=textureLod(colorTex,uv,1.).rgb;c=max(c+(c-soft)*.12,0.);   // light clarity only: stronger sharpening re-drew the stair-steps
        // Soft bloom: bright parts of the colour mip chain, warm tinted.
        vec3 bl=vec3(0.);
        for(int i=1;i<=6;i++){vec3 m=textureLod(colorTex,uv,float(i)).rgb;float l=dot(m,vec3(.2126,.7152,.0722));
          float k=clamp((l-.68)/.32,0.,1.);bl+=m*k*k*(.55+.15*float(i));}   // real bloom: soft knee from 0.68, wider mips weigh more
        bl*=vec3(1.,.97,.92)/3.6;
        c+=bl*bloomStrength;
        // Pseudo lens flare (Chapman): ghosts of the lamps mirrored through the image centre plus a soft halo
        // ring, sampled from a blurred mip so they stay soft; tinted for a light chromatic touch.
        vec2 tc=vec2(1.)-uv,gv=(vec2(.5)-tc)*.34;vec3 fl=vec3(0.);
        for(int i=1;i<=5;i++){
          vec2 q=tc+gv*float(i);
          if(any(lessThan(q,vec2(0.)))||any(greaterThan(q,vec2(1.))))continue;
          float wgt=pow(max(0.,1.-length(vec2(.5)-q)/.7071),9.);
          vec3 tint=i==1?vec3(1.,.82,.6):i==2?vec3(.62,.86,1.):i==3?vec3(.9,.7,1.):i==4?vec3(.7,1.,.85):vec3(1.,.9,.75);
          fl+=max(textureLod(colorTex,q,4.).rgb-.96,0.)*wgt*tint;
        }
        vec2 hq=tc+normalize(gv+1e-5)*.42;
        if(all(greaterThanEqual(hq,vec2(0.)))&&all(lessThanEqual(hq,vec2(1.)))){
          float hw=pow(max(0.,1.-length(vec2(.5)-hq)/.7071),5.);
          fl+=max(textureLod(colorTex,hq,5.).rgb-.96,0.)*hw*vec3(.85,.93,1.)*.5;
        }
        c+=min(fl*flareStrength,vec3(.12));   // capped: a soft accent, never a wash
        // depth cue: aerial perspective (far fixtures soften, lift and lose a little saturation) plus a faint
        // edge falloff, so near shelves stand forward and the store recedes
        float dz=texture(depthTex,uv).r*2.-1.;float vz=.056/max(1e-4,1.001-dz);
        float haze=smoothstep(3.5,24.,vz)*.2;
        float lum=dot(c,vec3(.2126,.7152,.0722));
        c=mix(c,mix(vec3(lum),c,.8)*.9+vec3(.095,.093,.09),haze);
        vec2 ec=uv-.5;c*=1.-.11*smoothstep(.18,.62,dot(ec,ec)*1.6);
        // Gentle filmic shoulder (keeps whites from clipping hard) and a light vignette.
        c=c/(1.+max(c-.85,0.)*.6);
        c=mix(c,c*c*(3.-2.*c),.22);   // firmer mid-tone contrast: walls, fixtures and shelves separate
        // store lighting at 75% (in linear light) and a slightly lower colour temperature
        c=pow(pow(max(c,0.),vec3(2.2))*.86*grade,vec3(1./2.2));           // slight contrast S-curve, no vignette
        o=vec4(c,1.);
      }`);
    this.uAO=uniforms(gl,this.ao,'depthTex focal texel radius count');
    this.uBlur=uniforms(gl,this.blur,'depthTex focal aoTex texel');
    this.uComp=uniforms(gl,this.comp,'colorTex aoTex depthTex aoStrength bloomStrength flareStrength grade aa');
    this.msFBO=gl.createFramebuffer();this.resFBO=gl.createFramebuffer();
    this.aoFBO=gl.createFramebuffer();this.blurFBO=gl.createFramebuffer();
  }
  tex(internal,format,type,w,h,filter,mips){
    const gl=this.gl,t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texImage2D(gl.TEXTURE_2D,0,internal,w,h,0,format,type,null);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,mips?gl.LINEAR_MIPMAP_LINEAR:filter);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,filter);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    return t;
  }
  resize(w,h){
    if(w===this.w&&h===this.h)return;
    const gl=this.gl;this.w=w;this.h=h;
    for(const k of ['msColor','msDepth'])if(this[k])gl.deleteRenderbuffer(this[k]);
    for(const k of ['color','depth','aoA','aoB'])if(this[k])gl.deleteTexture(this[k]);
    this.msColor=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,this.msColor);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER,this.samples,gl.RGBA8,w,h);
    this.msDepth=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,this.msDepth);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER,this.samples,gl.DEPTH_COMPONENT24,w,h);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.msFBO);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.RENDERBUFFER,this.msColor);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,this.msDepth);
    this.color=this.tex(gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,w,h,gl.LINEAR,true);
    this.depth=this.tex(gl.DEPTH_COMPONENT24,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,w,h,gl.NEAREST,false);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.resFBO);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,this.color,0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,this.depth,0);
    this.hw=Math.max(1,w>>1);this.hh=Math.max(1,h>>1);
    this.aoA=this.tex(gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,this.hw,this.hh,gl.LINEAR,false);
    this.aoB=this.tex(gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,this.hw,this.hh,gl.LINEAR,false);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.aoFBO);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,this.aoA,0);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.blurFBO);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,this.aoB,0);
    this.ok=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.msFBO);
    this.ok=this.ok&&gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  }
  begin(w,h){
    this.resize(w,h);
    this.gl.bindFramebuffer(this.gl.FRAMEBUFFER,this.ok?this.msFBO:null);
    return this.ok;
  }
  // Resolve the MSAA colour so the glass pass can sample what is behind it.
  resolveColorTo(target,w,h){
    const gl=this.gl;
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER,this.msFBO);gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,this.resFBO);
    gl.blitFramebuffer(0,0,w,h,0,0,w,h,gl.COLOR_BUFFER_BIT,gl.NEAREST);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER,this.resFBO);
    gl.bindTexture(gl.TEXTURE_2D,target);gl.copyTexSubImage2D(gl.TEXTURE_2D,0,0,0,0,0,w,h);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.msFBO);
  }
  finish(cam,s,w,h,light){
    const gl=this.gl;
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER,this.msFBO);gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,this.resFBO);
    gl.blitFramebuffer(0,0,w,h,0,0,w,h,gl.COLOR_BUFFER_BIT,gl.NEAREST);
    gl.blitFramebuffer(0,0,w,h,0,0,w,h,gl.DEPTH_BUFFER_BIT,gl.NEAREST);
    gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.depthMask(false);
    gl.bindVertexArray(this.vao);
    gl.activeTexture(gl.TEXTURE12);gl.bindTexture(gl.TEXTURE_2D,this.depth);
    gl.activeTexture(gl.TEXTURE13);gl.bindTexture(gl.TEXTURE_2D,this.color);gl.generateMipmap(gl.TEXTURE_2D);
    // AO at half resolution (off: screen-space AO shifted dark patches as the camera moved)
    if(this.useAO){
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.aoFBO);gl.viewport(0,0,this.hw,this.hh);
    gl.useProgram(this.ao);cameraUniforms(gl,this.uAO,cam,s,w,h);
    gl.uniform1i(this.uAO.depthTex,12);gl.uniform2f(this.uAO.texel,1/w,1/h);
    gl.uniform1f(this.uAO.radius,.16);gl.uniform1i(this.uAO.count,light?8:16);
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.blurFBO);
    gl.useProgram(this.blur);cameraUniforms(gl,this.uBlur,cam,s,w,h);
    gl.activeTexture(gl.TEXTURE14);gl.bindTexture(gl.TEXTURE_2D,this.aoA);
    gl.uniform1i(this.uBlur.depthTex,12);gl.uniform1i(this.uBlur.aoTex,14);gl.uniform2f(this.uBlur.texel,1/this.hw,1/this.hh);
    gl.drawArrays(gl.TRIANGLES,0,3);
    }
    // composite to the canvas
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,w,h);
    gl.useProgram(this.comp);
    gl.activeTexture(gl.TEXTURE14);gl.bindTexture(gl.TEXTURE_2D,this.aoB);
    gl.uniform1i(this.uComp.colorTex,13);gl.uniform1i(this.uComp.aoTex,14);gl.uniform1i(this.uComp.depthTex,12);gl.uniform1f(this.uComp.aa,/[?&]nofxaa/.test(location.search)?0:1);
    gl.uniform1f(this.uComp.aoStrength,this.useAO?(light?.26:.34):0.);gl.uniform1f(this.uComp.bloomStrength,.3);gl.uniform1f(this.uComp.flareStrength,0.);
    gl.uniform3fv(this.uComp.grade,light?[1.,.982,.945]:[1.,.965,.905]);   // phones: portrait frames are mostly wood and floor, so a near-neutral white balance   // flare comes from the per-lamp lens pass instead
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.enable(gl.DEPTH_TEST);gl.depthMask(true);
  }
}
// Partition large material batches into consecutive triangle ranges. A range outside
// any camera plane can be skipped without changing the order of the visible triangles.
function meshRanges(bytes,groups,origin,extent){
  const data=new Uint16Array(bytes),stride=7,passes=[[],[],[]];
  let first=0;
  for(const group of groups){
    const ranges=[];
    for(let start=first;start<first+group.n;start+=3072){
      const count=Math.min(3072,first+group.n-start),lo=[65535,65535,65535],hi=[0,0,0];
      for(let end=(start+count)*stride,i=start*stride;i<end;i+=stride){
        for(let k=0;k<3;k++){const q=data[i+k];if(q<lo[k])lo[k]=q;if(q>hi[k])hi[k]=q;}
      }
      const half=hi.map((v,k)=>(v-lo[k])*extent[k]/131070);
      const center=lo.map((v,k)=>origin[k]+v*extent[k]/65535+half[k]);
      ranges.push({start,count,center,half});
    }
    const pass=group.m===9?2:group.m===36?1:0;
    passes[pass].push({group,ranges});first+=group.n;
  }
  return passes;
}
function cameraPlanes(cam,w,h){
  const yaw=cam.yaw*Math.PI/180,pitch=cam.pitch*Math.PI/180;
  const sy=Math.sin(yaw),cy=Math.cos(yaw),sp=Math.sin(pitch),cp=Math.cos(pitch);
  const f=[sy*cp,cy*cp,sp],right=[cy,-sy,0],up=[-sy*sp,-cy*sp,cp];
  const ty=Math.tan(63*Math.PI/360)/(cam.zoom||1),tx=ty*w/h;
  return [f,...[[right,tx,1],[right,tx,-1],[up,ty,1],[up,ty,-1]].map(([axis,t,sign])=>
    f.map((v,k)=>t*v+axis[k]*sign))].map(([x,y,z])=>
      [x,y,z,Math.abs(x),Math.abs(y),Math.abs(z),-x*cam.x-y*cam.y-z*(cam.z??1.58)]);
}
function visibleBox(planes,x,y,z,hx,hy,hz){
  for(const p of planes){
    if(p[0]*x+p[1]*y+p[2]*z+p[6]+p[3]*hx+p[4]*hy+p[5]*hz<-.005)return false;
  }
  return true;
}
class StoreRenderer {
  constructor(canvas,onDetailReady=()=>{}) {
    const gl=this.gl=canvas.getContext('webgl2',{alpha:false,antialias:true,powerPreference:'high-performance'});
    if(!gl)throw Error('WebGL 2를 지원하는 Chrome 또는 Safari에서 열어주세요.');
    const vertex=`#version 300 es
    layout(location=0) in vec3 pos;layout(location=1) in vec3 normal;layout(location=2) in vec2 uv;layout(location=3) in float ambient;
    uniform vec3 extent,origin;
    out vec3 wp,n;out vec2 st;out float ao;
    ${projection}
    void main(){wp=pos*extent+origin;n=normal;st=uv;ao=ambient;gl_Position=project(wp);}`;
    const fragment=`#version 300 es
    precision highp float;in vec3 wp,n;in vec2 st;in float ao;out vec4 pixel;
    uniform vec3 base;uniform vec4 rect;uniform int mode,finish;uniform float emission;
    uniform sampler2D atlas,floorTex,ceilTex,lightmap,atelier,consultation,backdrop;
    uniform highp vec3 right,up;
    uniform vec4 clip;
    ${reflection}
    ${ceilingIllumination}
    void main(){
      if(dot(wp,clip.xyz)>clip.w)discard;
      vec3 N=normalize(n),V=normalize(eye-wp);float alpha=1.;
      vec3 c=base*(.83+.07*N.z+.012*N.y-.008*N.x)*(.84+.18*sqrt(ao))*vec3(1.03,1.01,.98);   // even: faces no longer darken by compass direction
      vec2 plan=wp.xy/room;
      float floorOcc=abs(N.z)<.5 && mode!=9 && emission<1.?.8+.2*smoothstep(0.,.55,wp.z)*(.6+.4*smoothstep(.0,.12,wp.z)):1.;
      c*=floorOcc;   // vertical faces darken toward the floor: grounded walls and fixtures
      if(mode==1 || mode==23 || mode==34){
        vec2 printUV=rect.xy+vec2(st.x,1.-st.y)*rect.zw;
        vec3 ink=mode==34?texture(consultation,printUV).rgb:
                 mode==23?texture(atelier,printUV).rgb:texture(atlas,printUV).rgb;
        c=ink*(.90+.105*ao)*vec3(1.014,1.004,.985);
        if(finish==7){   // lettering painted on a wall: shaded exactly as the wall; gold ink becomes polished gold leaf
          c=ink*(.83+.07*N.z+.012*N.y-.008*N.x)*(.84+.18*sqrt(ao))*vec3(1.03,1.01,.98)*floorOcc;   // same floor falloff as the body around it
          float goldInk=smoothstep(.16,.3,ink.r-ink.b)*smoothstep(.25,.45,ink.r);
          vec3 leaf=mix(ink*.7,reflected(wp,N,.18)*vec3(1.,.86,.58),.55+.3*fresnel(V,N,.1))+.4*glassSpec(wp,N,V)*vec3(1.,.9,.7);
          c=mix(c,leaf,goldInk);
        }
        c=mix(c,reflected(wp,N,.36),.025*fresnel(V,N,.28));
        if(finish==6){c=mix(c,reflected(wp,N,.12),.08+.22*fresnel(V,N,.04));c=c*.97+.24*glassSpec(wp,N,V);}
        else if(finish==2){   // metal sign plate (as the gold rims): the print tints the reflection, brushed-free
          vec3 env=reflected(wp,N,.2);float lum=dot(env,vec3(.24,.67,.09));
          vec3 tinted=c*(.55+.9*mix(vec3(lum),env,.35));
          c=mix(c*.86,tinted,.55+.25*fresnel(V,N,.06))+c*.35*glassSpec(wp,N,V)+.06*glassSpec(wp,N,V);
        }
      }else if(mode==2){
        c=texture(floorTex,vec2(plan.x,1.-plan.y)).rgb;
        vec3 r=reflected(wp,N,.31);
        c=mix(c,r,.22*fresnel(V,N,.055));
        // Porcelain under the beauty fixtures retains the baked shadows at the base of each shelf.
        if(finish==5){
          vec2 uv=vec2(plan.x,1.-plan.y);
          float illumination=dot(textureLod(floorTex,uv,2.6).rgb,vec3(.24,.67,.09));
          vec2 tile=wp.xy/vec2(.66,1.08);
          tile.y+=.5*mod(floor(tile.x),2.);
          vec2 line=min(fract(tile),1.-fract(tile));
          vec2 aa=max(fwidth(tile),vec2(.0004));
          vec2 seal=smoothstep(vec2(.001),vec2(.002)+aa,line);
          float grain=noise2(wp.xy*160.)*.012+.014*sin(dot(floor(tile),vec2(7.67,13.2)));
          c=vec3(.76,.77,.76)*(.55+.61*illumination+grain-.073*(1.-min(seal.x,seal.y)));
          c=mix(c,r,.13*fresnel(V,N,.085));
        }
      }else if(mode==3){
        c=texture(ceilTex,plan).rgb;
      }else if(mode==4){
        // Cycles-baked diffuse irradiance and albedo. Cap the mip level at the UV gutter.
        vec2 uv=vec2(st.x,1.-st.y);
        vec2 texels=vec2(textureSize(lightmap,0));
        float lod=clamp(log2(max(length(dFdx(uv)*texels),length(dFdy(uv)*texels))),0.,1.65);
        vec3 b=textureLod(lightmap,uv,lod).rgb;
        c=mix(b,base*.78,.115);
        if(finish==1){
          vec2 grain=vec2((wp.x+wp.y)*22.+wp.z*.86,wp.z*390.+(wp.x-wp.y)*48.);
          c*=1.+.023*(noise2(grain)-.3);
        }
        float rough=finish==2?.25:finish==3?.28:.51;
        vec3 r=reflected(wp,N,rough);
        if(finish==2)c=mix(base*.58,r*mix(vec3(1),base,.45),.61+.26*fresnel(V,N,.25));
        else c=mix(c,r,(finish==3?.28:.15)*fresnel(V,N,.06));
      }else if(mode==5){
        // natural blade: widest about a third from the stalk, a drawn-out tip, a soft rounded base
        vec2 q=st*2.-1.;float t=st.x;
        float wdt=pow(sin(3.14159*pow(clamp(t,0.,1.),.72)),.85)*(1.-.12*t);
        if(abs(q.y)>wdt||t<.015)discard;
        float side=abs(q.y)/max(wdt,.001);
        float rib=exp(-abs(q.y)*34.);                                         // midrib
        float veins=exp(-14.*abs(fract(t*7.-abs(q.y)*1.6)-.5))*(1.-side)*.5;  // paired side veins
        float hue=fract(sin(dot(floor(wp.xy*9.+wp.z*3.),vec2(17.1,92.4)))*758.4);
        vec3 leafc=base*(.72+.26*t)*(1.-.16*smoothstep(.65,1.,side));          // lighter toward the tip, darker margin
        leafc+=base*(.22*rib+.10*veins);
        leafc*= .9+.18*hue;
        leafc+=vec3(.10,.13,.02)*max(-N.z,0.);                                // light glowing through from above
        c=leafc*(.66+.30*ao+.12*N.z);
      }else if(mode==6){
        vec2 uv=abs(N.z)>.5?wp.xy:vec2(wp.x+wp.y,wp.z);
        vec2 tile=abs(fract(uv/vec2(1.20,.62))-.5);
        float grout=smoothstep(.492,.5,max(tile.x,tile.y));
        c=base*(.97+.025*sin(uv.x*13.+sin(uv.y*13.))+.018*noise2(uv*24.)-.10*grout);
      }else if(mode==7){c=mix(base*.64,reflected(wp,N,.24)*vec3(.99,.93,.78),.53);}
      else if(mode==38){   // anodised metal trim in its own colour: the room reflection tinted by the base, a sharp lamp glint
        vec3 env=reflected(wp,N,.16);float lum=dot(env,vec3(.24,.67,.09));
        c=mix(base*.8,base*(.4+1.2*lum),.66+.25*fresnel(V,N,.08))+.34*glassSpec(wp,N,V);
      }
      else if(mode==10||mode==14){
        // Brushed stainless and polished soffits pick up the colours of the surrounding aisles.
        float polish=mode==14?.09:.34;
        vec3 env=reflected(wp,N,polish);
        float luminance=dot(env,vec3(.24,.67,.09));
        vec2 grain=abs(N.z)>.6?wp.xy:vec2(wp.x+wp.y,wp.z);
        float brushed=noise2(grain*vec2(4.,670.))*.023;
        vec3 silver=mode==14?vec3(.67,.70,.69):vec3(.69,.705,.70);
        vec3 sky=mix(vec3(luminance),env,.31);
        c=mix(silver,sky,(mode==14?.72:.31)+.13*fresnel(V,N,.14))*(.75+.23*sqrt(ao)+.07*N.z)+brushed;
      }else if(mode==11){
        c=vec3(.95,.965,.951)*(.78+.20*sqrt(ao)+.035*N.z)+.015*reflected(wp,N,.44);
      }else if(mode==12){
        c=vec3(.096,.117,.112)*(.80+.26*ao+.12*N.z)+.16*reflected(wp,N,.46);
      }else if(mode==13){c=vec3(.977,1.,.991);}
      else if(mode==15){c=vec3(.67451,.56863,.85490)*(.82+.17*ao);}
      else if(mode==17){c=vec3(1.,.94,.79);}
      else if(mode==18){
        c=mix(vec3(.51,.32,.18)*(.72+.24*ao),reflected(wp,N,.30)*vec3(1.,.81,.61),.26);
      }else if(mode==36){
        // Refract the opaque shelf, labels, wax and reeds already drawn behind the vessel.
        if(dot(N,V)<=0.)discard;
        vec2 screen=vec2(textureSize(backdrop,0));
        float angle=abs(dot(N,V));
        vec2 bend=vec2(dot(N,right),dot(N,up));
        float thickness=.012/max(.30,distance(wp,eye));
        vec2 uv=gl_FragCoord.xy/screen-bend*thickness*vec2(screen.y/screen.x,1.);
        vec3 through=texture(backdrop,clamp(uv,.001,.999)).rgb;
        vec3 absorption=mix(base*.45,base+.12,.32+.68*angle);
        c=through*absorption*(.59+.18*angle)+base*.21+glassSpec(wp,N,V);
      }else if(mode==24 || mode==25 || mode==26){
        float diffuse=.78+.14*max(N.z,0.)+.105*max(dot(N,normalize(vec3(-.4,.26,.83))),0.);
        float roughness=mode==25?.62:mode==26?.24:.19;
        vec3 env=reflected(wp,N,roughness);
        float reflectivity=mode==25?.034:mode==26?.35:.14;
        c=mix(base*diffuse,env*(mode==26?mix(vec3(1),base,.55):vec3(1)),reflectivity+.12*fresnel(V,N,.04));
        if(mode==24)c+=vec3(.062)*pow(max(dot(N,normalize(V+vec3(-.4,.33,.84))),0.),38.);
      }else if(mode==27){
        // Veins follow the folded blade from petiole to tip. Fade fine detail at distance.
        vec2 leaf=vec2(st.x,st.y*2.-1.);
        float aa=max(fwidth(leaf.y),.009);
        float thin=(1.-smoothstep(.02,.07,aa));
        float midrib=1.-smoothstep(.014,.020+aa,abs(leaf.y));
        float veins=abs(fract(leaf.x*7.4-abs(leaf.y)*1.14)-.5);
        float ribs=(1.-smoothstep(.015,.078+fwidth(veins),veins))*(1.-abs(leaf.y))*thin;
        vec3 blade=mix(vec3(.094,.213,.115),vec3(.32,.45,.206),ao);
        float facing=gl_FrontFacing?1.:.84;
        c=blade*(.66+.32*abs(N.z)+.16*max(dot(N,normalize(vec3(-.4,.4,.82))),0.))*facing;
        c+=vec3(.084,.094,.039)*(midrib*.80+ribs*.42);
        c+=vec3(.060,.066,.046)*pow(max(dot(faceforward(N,-V,N),normalize(V+vec3(-.38,.28,.88))),0.),22.);
      }else if(mode==28){
        float flute=cos(st.x*6.283185*48.);
        // Fade the flutes (and the fine grain) well before they fall under two pixels, so they do not crawl while walking.
        float fade=1.-smoothstep(.0025,.007,fwidth(st.x));
        float gfade=1.-smoothstep(.0008,.003,length(fwidth(wp.xy)));
        c=base*(.72+.22*ao+.09*N.z+.038*flute*fade+.015*noise2(wp.xy*510.)*gfade);
        c=mix(c,reflected(wp,N,.31),.13*fresnel(V,N,.11));
      }else if(mode==29||mode==31||mode==30){
        float speck=noise2(wp.xy*450.+wp.z*190.);
        c=base*(.68+.15*N.z+.12*speck+.14*ao);
      }else if(mode==35){
        float nap=noise2(wp.xy*470.+wp.z*318.);
        float diffuse=.68+.18*max(N.z,0.)+.10*max(dot(N,normalize(vec3(-.42,.28,.86))),0.);
        c=base*(diffuse+.027*nap)+vec3(.028,.021,.017)*pow(1.-abs(dot(N,V)),3.);
      }else if(mode==32){
        vec2 grain=vec2((wp.x+wp.y)*47.,wp.z*2.1);
        c=base*(.67+.14*N.z+.075*noise2(grain));
      }else if(mode==37){
        // The opal shell scatters the lamp across its face, with a warmer rim.
        float core=smoothstep(0.,.92,abs(dot(N,V)));
        c=mix(vec3(.94,.832,.65),vec3(1.,.976,.876),core);
      }else if(mode==19){
        float rim=pow(1.-abs(dot(V,N)),2.);
        c=mix(vec3(1.,.974,.866),vec3(.96,.827,.635),.57*rim+.12*(1.+N.z))+.11*glassSpec(wp,N,V);
        c*=pow(emission,1./2.2);
      }else if(mode==8||emission>2.){c=emission<2.08?vec3(.93,.875,.79):emission<2.5?vec3(1.,.99,.965):vec3(1.,.965,.854);}   // 2.05: ceiling diffuser panels, dimmer and warmer
      else if(mode==9){
        c=mix(vec3(.72,.82,.80),reflected(wp,N,.06),.5)+.14*glassSpec(wp,N,V);   // less white-out on the storefront
        alpha=.12+.54*fresnel(V,N,.04);
      }
      if(finish==4 && mode!=37){
        vec3 irradiance=texture(lightmap,vec2(st.x,1.-st.y)).rgb;
        float light=dot(irradiance,vec3(.22,.70,.08))/max(.24,dot(base,vec3(.22,.70,.08)));
        c*=clamp(.43+.56*light,.51,1.03);
      }
      if(mode==3){float y=dot(c,vec3(.3,.59,.11));c=mix(vec3(y),c,.95)*.96;}   // ceiling texture carries its own baked light (ver01 wood + coves)
      if(mode!=3 && mode!=37 && mode!=19 && mode!=13 && mode!=17 && mode!=8 && mode!=9 && emission<2.){
        float gloss=(mode==36?.89:mode==14?.8:mode==10?.52:mode==2?.24:.12);
        if((mode==1||mode==23||mode==34)&&finish!=7){
          vec3 lit=ceilingLight(c,wp,N,V,.09);
          c=mix(c,displayLight(lit,wp,N,V,.09),.22);
          if(finish!=2&&finish!=6)c=c/(1.+max(c-.9,0.)*.8)*.995;   // white printed faces read as print, not as light boxes (metal signs keep their shine)
        }else c=displayLight(ceilingLight(c,wp,N,V,gloss),wp,N,V,gloss);
      }
      pixel=vec4(c,alpha);
    }`;
    this.program=createProgram(gl,vertex,fragment);
    this.u=uniforms(gl,this.program,'extent origin eye right up forward focal room base rect mode finish emission atlas floorTex ceilTex lightmap environment lightField displayField atelier consultation');
    this.u.backdrop=gl.getUniformLocation(this.program,'backdrop');
    this.u.clip=gl.getUniformLocation(this.program,'clip');
    this.clip=[0,0,0,1];this.hidden=new Set();this.cutaway=false;
    gl.useProgram(this.program);
    ['atlas','floorTex','ceilTex','lightmap','environment'].forEach((key,i)=>gl.uniform1i(this.u[key],i));
    gl.uniform1i(this.u.backdrop,11);
    this.post=new PostFX(gl);this.usePost=!/[?&]nopost/.test(location.search);
    this.backdrop=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,this.backdrop);
    for(const option of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,option,gl.LINEAR);
    for(const option of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,option,gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB8,1,1,0,gl.RGB,gl.UNSIGNED_BYTE,null);
    gl.uniform1i(this.u.lightField,6);gl.uniform1i(this.u.atelier,7);gl.uniform1i(this.u.consultation,8);gl.uniform1i(this.u.displayField,9);
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.clearColor(.85,.85,.80,1);
    this.aniso=gl.getExtension('EXT_texture_filter_anisotropic');
    this.walkScale=1.6;this.slowTime=0;this.fastTime=0;
    this.touchDisplay=matchMedia('(pointer: coarse)');
    this.merch=new ShelfProducts(gl);
    this.glow=new CeilingGlow(gl);
    this.shoppers=new ShopperLayer(gl,onDetailReady,this.touchDisplay.matches?3:5);
    this.showShoppers=true;
  }
  async prepare(s){
    const gl=this.gl,packed=Uint8Array.from(atob(s.geo),c=>c.charCodeAt(0));
    const binary=new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    const urls=s.images.map((url,i)=>this.touchDisplay.matches?(s.mobileImages?.[i]||url):url);
    const shopReady=this.shoppers.load();
    const imagesReady=Promise.all(urls.map(url=>embeddedImage(url).then(src=>new Promise((resolve,reject)=>{
      const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>reject(new Error('매장 재질을 불러오지 못했습니다. 새로고침해 주세요.'));img.src=src;
    }))));
    const [imgs,bytes]=await Promise.all([imagesReady,binary,shopReady]);
    const vao=gl.createVertexArray();gl.bindVertexArray(vao);
    const vbo=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bufferData(gl.ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
    for(const [idx,count,type,offset] of [[0,3,gl.UNSIGNED_SHORT,0],[1,3,gl.BYTE,6],[2,2,gl.UNSIGNED_SHORT,10],[3,1,gl.UNSIGNED_BYTE,9]]){
      gl.enableVertexAttribArray(idx);gl.vertexAttribPointer(idx,count,type,true,14,offset);
    }
    const textures=imgs.map((img,i)=>{
      const tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
      const mipmapped=i!==6&&i!==9&&i!==10;
      if(mipmapped)gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,mipmapped?gl.LINEAR_MIPMAP_LINEAR:gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,i===4?gl.REPEAT:gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      if(this.aniso&&mipmapped)gl.texParameterf(gl.TEXTURE_2D,this.aniso.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(this.touchDisplay.matches?4:16,gl.getParameter(this.aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
      return tex;
    });
    const finishes=['matte','wood','metal','satin','baked','porcelain','screen','wall'];
    for(const g of s.groups){
      g.rgb=g.c.map(c=>Math.max(0,Math.min(1,1.055*Math.pow(c,1/2.4)-.055)));
      g.finishId=finishes.indexOf(g.finish);g.rect??=[0,0,1,1];
    }
    const contacts=new Float32Array((s.floorContacts||[]).flat());
    return {vao,vbo,textures,contacts,passes:meshRanges(bytes,s.groups,s.origin,s.extent),merch:this.merch.prepare(s),glow:this.glow.prepare(s.ceilingLights)};
  }
  release(gpu){
    const gl=this.gl;
    for(const texture of gpu.textures)gl.deleteTexture(texture);
    gl.deleteBuffer(gpu.vbo);gl.deleteVertexArray(gpu.vao);
    gl.deleteBuffer(gpu.glow.buffer);gl.deleteVertexArray(gpu.glow.vao);
  }
  motionScale(dt){
    // Change resolution only after sustained load, with slower recovery to avoid churn.
    this.slowTime=dt>.034?this.slowTime+dt:Math.max(0,this.slowTime-dt);
    this.fastTime=dt>0&&dt<.020?this.fastTime+dt:0;
    if(this.slowTime>.9){this.walkScale=Math.max(.72,this.walkScale-.14);this.slowTime=0;}
    if(this.fastTime>4){this.walkScale=Math.min(2,this.walkScale+.14);this.fastTime=0;}
    return this.walkScale;
  }
  draw(s,gpu,cam,moving=false,dt=0,shopperTime=0){
    const gl=this.gl,cv=gl.canvas,touch=this.touchDisplay.matches;
    const scale=Math.min(devicePixelRatio||1,2,touch&&moving?this.motionScale(dt):2,(touch?2000:3200)/Math.max(cv.clientWidth,cv.clientHeight,1));   // pixel ratio up to 2 (crisp straight lines); walking on phones adapts
    const w=Math.max(1,Math.round(cv.clientWidth*scale)),h=Math.max(1,Math.round(cv.clientHeight*scale));
    if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;}
    const post=this.usePost&&this.post.begin(w,h);
    gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gpu.textures.forEach((tex,i)=>{gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,tex);});
    const u=this.u;
    gl.activeTexture(gl.TEXTURE11);gl.bindTexture(gl.TEXTURE_2D,this.backdrop);
    const planes=cameraPlanes(cam,w,h);
    function visible(range){
      const c=range.center,b=range.half;
      return visibleBox(planes,c[0],c[1],c[2],b[0],b[1],b[2]);
    }
    const architecture=pass=>{
      gl.useProgram(this.program);gl.bindVertexArray(gpu.vao);
      cameraUniforms(gl,u,cam,s,w,h);gl.uniform3fv(u.origin,s.origin);gl.uniform3fv(u.extent,s.extent);
      gl.uniform4fv(u.clip,this.clip);
      for(const {group:g,ranges} of gpu.passes[pass]){
        if(this.hidden.has(g.feature))continue;
        let bound=false,first=0,count=0;
        for(const range of ranges){
          if(visible(range)){
            if(!bound){
              gl.uniform3fv(u.base,g.rgb);gl.uniform4fv(u.rect,g.rect);
              gl.uniform1i(u.mode,g.m);gl.uniform1i(u.finish,g.finishId);gl.uniform1f(u.emission,g.e);
              bound=true;
            }
            if(count===0)first=range.start;
            count+=range.count;
          }else if(count){gl.drawArrays(gl.TRIANGLES,first,count);count=0;}
        }
        if(count)gl.drawArrays(gl.TRIANGLES,first,count);
      }
    };
    architecture(0);
    this.merch.draw(s,gpu.merch,cam,w,h,planes,touch&&moving,this.clip);
    if(this.showShoppers)this.shoppers.draw(s,cam,w,h,shopperTime);
    if(gpu.passes[1].some(batch=>batch.ranges.some(visible))){
      gl.activeTexture(gl.TEXTURE11);gl.bindTexture(gl.TEXTURE_2D,this.backdrop);
      if(this.backdropWidth!==w || this.backdropHeight!==h){
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB8,w,h,0,gl.RGB,gl.UNSIGNED_BYTE,null);
        this.backdropWidth=w;this.backdropHeight=h;
      }
      if(post)this.post.resolveColorTo(this.backdrop,w,h);
      else gl.copyTexSubImage2D(gl.TEXTURE_2D,0,0,0,0,0,w,h);
      architecture(1);
    }
    gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
    architecture(2);if(!this.cutaway)this.glow.draw(s,gpu.glow,cam,w,h);gl.depthMask(true);gl.disable(gl.BLEND);
    if(post)this.post.finish(cam,s,w,h,touch);
  }
}

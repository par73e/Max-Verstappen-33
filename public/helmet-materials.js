/* Authored hardware UVs stay intact; painted shell uses full 360° 4K reconstructed livery + PBR maps. */
/* Homepage shell recipe (docs/MV33首页真实感二期深度升级执行文档.md, WS-A3): dielectric car paint under a real clear
   coat. The home PBR channels (scripts/build_home_shell_pbr.py) carry the physical values themselves, used at full
   strength: paint metalness .031 / roughness .16, gold of the emblem .84 / .15, the suns of the sides .055 / .19 (yellow
   paint), rubber and vents .02 / .51 (no clear coat there). The homepage light is the studio with black flags
   (public/max/hdri/studio_small_08_1k--studio.hdr), so env is .88, not the 1.75 the white box needed.
   env, exposure and curve finish the offscreen pass. curve 'neutral' = Khronos PBR Neutral (default, no hue shift on
   the white paint), 'linear' = clamp only, 'aces' = ACES filmic. Only the homepage passes options.homeShell; the scene
   pages and the helmet pages keep their own lighting and .92 + ACES. */
window.MV33_HOME_SHELL={metalness:.03,roughness:.16,clearcoat:1,clearcoatRoughness:.032,specularIntensity:1,ior:1.54,env:.72,normalScale:.88,exposure:.94,curve:'neutral'};
/* The homepage GLB only declares pbrMetallicRoughness, so GLTFLoader builds a MeshStandardMaterial and every clearcoat,
   iridescence and specular setting below was skipped. The engine exports its own class as window.MV33_THREE
   (scripts/build.py); the helmet pages register theirs before calling in (public/helmet-page.js). */
const mv33ToPhysicalMaterial=(src,options={})=>{
 if(!src||typeof src.clone!=='function')return src;
 if(src.isMeshPhysicalMaterial)return src.clone();
 const Phys=options.PhysicalMaterial||window.MV33_THREE?.MeshPhysicalMaterial;
 if(!Phys)return src.clone();
 const material=new Phys();
 material.name=src.name;
 material.color?.copy(src.color);material.emissive?.copy(src.emissive);
 for(const key of ['map','normalMap','roughnessMap','metalnessMap','aoMap','emissiveMap'])material[key]=src[key]??null;
 if(material.normalScale&&src.normalScale)material.normalScale.copy(src.normalScale);
 // metalness and roughness travel too: without them every standard material that is upgraded falls back to 0 / 1.
 for(const key of ['metalness','roughness','aoMapIntensity','emissiveIntensity','side','alphaTest','vertexColors','normalMapType','flatShading','fog','toneMapped'])
  if(src[key]!==undefined)material[key]=src[key];
 return material;
};
/* Visor-only environment copy derived from the loaded studio HDRI (leaving the original HDRI untouched for shell and
   hardware). We keep the dark center flag (walls/floor crushed to 2%) so the obsidian core stays deep black, then
   convolve the existing softbox energy horizontally in equirectangular space (two circular box-blur scales) to add
   directional studio falloff wings around each softbox, turning hard binary streaks into smooth mid-grey gradients. */
const mv33VisorEnvironments=new Map();
const mv33VisorEnvironment=environment=>{
 const {data,width,height}=environment?.image||{};
 if(!(data instanceof Uint16Array)||!environment.isDataTexture||!width||!height)return environment;
 if(mv33VisorEnvironments.has(environment))return mv33VisorEnvironments.get(environment);
 const out=new Uint16Array(data.length),lo=1.0,hi=4.0,floor=.02,loFloat=1/16777216;
 const word=new Uint32Array(1),float=new Float32Array(word.buffer);
 const read=u=>{const s=(u&0x8000)?-1:1,e=(u>>10)&31,m=u&1023;return e===31?0:e?s*Math.pow(2,e-15)*(1+m/1024):s*loFloat*m;};
 const write=v=>{
  if(!(v>0))return 0;
  float[0]=v;const e=((word[0]>>23)&255)-127;
  if(e<-14)return Math.min(1023,Math.round(v*16777216));
  if(e>15)return 0x7bff;
  float[0]=v/Math.pow(2,e)-1;
  return ((e+15)<<10)+Math.min(1023,Math.round(float[0]*1024));
 };
 const blurRow=(src,dst,rad)=>{
  const span=2*rad+1;
  let sum=0;
  for(let k=-rad;k<=rad;k++)sum+=src[(k+width)%width];
  for(let x=0;x<width;x++){
   dst[x]=sum/span;
   sum+=src[(x+rad+1)%width]-src[(x-rad+width)%width];
  }
 };
 const r1=Math.max(2,Math.round(width*0.015)),r2=Math.max(5,Math.round(width*0.036));
 const rowR=new Float32Array(width),rowG=new Float32Array(width),rowB=new Float32Array(width);
 const sb=new Float32Array(width),tmp=new Float32Array(width),b1=new Float32Array(width),b2=new Float32Array(width);
 for(let y=0;y<height;y++){
  const rowOff=y*width*4;
  const v=(y+0.5)/height,pole=Math.sin(Math.PI*v);
  for(let x=0;x<width;x++){
   const i=rowOff+x*4;
   const r=read(data[i]),g=read(data[i+1]),b=read(data[i+2]);
   rowR[x]=r;rowG[x]=g;rowB[x]=b;
   const lum=0.2126*r+0.7152*g+0.0722*b;
   sb[x]=Math.min(12.0,Math.max(0,lum-1.2));
  }
  blurRow(sb,tmp,r1);blurRow(tmp,b1,r1);
  blurRow(sb,tmp,r2);blurRow(tmp,b2,r2);
  for(let x=0;x<width;x++){
   const i=rowOff+x*4;
   const r=rowR[x],g=rowG[x],b=rowB[x];
   const lum=0.2126*r+0.7152*g+0.0722*b;
   const t=Math.min(1,Math.max(0,(lum-lo)/(hi-lo))),k=floor+(1-floor)*t*t*(3-2*t);
   const wing=(b1[x]*0.20+b2[x]*0.10)*pole*(1-t*0.78);
   out[i]=write(r*k+wing*0.97);
   out[i+1]=write(g*k+wing*0.99);
   out[i+2]=write(b*k+wing*1.03);
   out[i+3]=data[i+3];
  }
 }
 const tex=new environment.constructor(out,width,height);
 for(const key of ['format','type','mapping','wrapS','wrapT','magFilter','minFilter','flipY','unpackAlignment','colorSpace','generateMipmaps','anisotropy'])tex[key]=environment[key];
 tex.name='visor';tex.needsUpdate=true;
 mv33VisorEnvironments.set(environment,tex);
 return tex;
};
window.mv33ApplyHelmetMaterial = (mesh, environment, edition='season-2023', options={}) => {
 const material=mv33ToPhysicalMaterial(mesh.material,options);
 if(options.baseMap)material.map=options.baseMap;
 if(options.normalMap)material.normalMap=options.normalMap;
 if(options.roughnessMap)material.roughnessMap=options.roughnessMap;
 if(options.metalnessMap)material.metalnessMap=options.metalnessMap;
 material.envMap=environment;material.transparent=false;material.opacity=1;material.depthWrite=true;
 if('transmission' in material)material.transmission=0;
 if(mesh.name==='glass'){
  // The ORACLE strip belongs to the separate visor top band. On the homepage the visor keeps the reference visor
  // roughness (lens, tear-off strips, rubber seal, pivots). Its reference normals are never used: they carry a
  // "BELL HELMETS" stamp.
  material.metalnessMap=null;material.roughnessMap=options.homeShell===true&&options.roughnessMap?options.roughnessMap:null;
  if(!mesh.userData.sourceFit)material.map=null;
  material.color.setHex(edition==='zandvoort-2024'?0x795d70:0x9f7a46);
  material.metalness=1;material.roughness=material.roughnessMap?1.0:.085;material.envMapIntensity=1.15;
  if('clearcoat' in material){material.clearcoat=.65;material.clearcoatRoughness=.055;}
  material.normalScale?.set(.35,.35);
  material.envMapRotation?.set(0,0,0);
  if('iridescence' in material){material.iridescence=edition==='zandvoort-2024'?.5:.12;material.iridescenceIOR=1.35;material.iridescenceThicknessRange=[180,300];}
 }else if(mesh.name==='helmet'){
  const cfg=options.homeShell===true?window.MV33_HOME_SHELL:null;
  material.color.setHex(0xffffff);
  // The home channels carry the physical values themselves: metalness 1 and roughness (recipe / 0.20) use them unscaled, so
  // the gold sun keeps .90 and the paint .03. Every other map (scene pages) is used at full strength.
  const home=Boolean(cfg&&(options.metalnessMap||options.roughnessMap));
  material.metalness=options.metalnessMap?1.0:(cfg?cfg.metalness:.04);
  material.roughness=options.roughnessMap?(home?cfg.roughness/.2:1.0):(cfg?cfg.roughness:(edition==='season-2023'?.24:.26));
  material.envMapIntensity=cfg?cfg.env:(edition==='season-2023'?1.05:1.0);
  const ns=cfg?cfg.normalScale:.45;
  material.normalScale?.set(ns,ns);
  if('specularIntensity' in material)material.specularIntensity=cfg?cfg.specularIntensity:.72;
  if('clearcoat' in material){material.clearcoat=cfg?cfg.clearcoat:.68;material.clearcoatRoughness=cfg?cfg.clearcoatRoughness:.075;}
  if(cfg&&'ior' in material)material.ior=cfg.ior;
  if(cfg)material.envMapRotation?.set(0,18*Math.PI/180,0);
 }else{
  // Source normals, roughness and decals use the artist's matching UV layout.
  material.metalness=.16;material.roughness=.24;material.envMapIntensity=1.05;
  material.normalScale?.set(.5,.5);
 }
 if(mesh.userData.sourceFit&&mesh.name==='glass'&&options.bannerTexture){
  // Homepage: dark smoked visor under clearcoat reflecting directional softbox wings from mv33VisorEnvironment.
  const home=options.homeShell===true;
  const tint=material.color.clone().setHex(home?0x04060b:0x0d111a);material.color.setHex(0xffffff);material.map=null;
  if(home)material.envMap=mv33VisorEnvironment(environment);
  // Aligned with frontal lens so visor curvature and obsidian core stay balanced without overly wide side streaks.
  material.envMapRotation?.set(home?2.5*Math.PI/180:7.5*Math.PI/180,home?0:-12.5*Math.PI/180,0);
  material.envMapIntensity=home?1.38:1.45;material.roughness=material.roughnessMap?1.0:.065;material.metalness=home?.14:.15;
  if('clearcoat' in material){material.clearcoat=home?1.0:.8;material.clearcoatRoughness=home?.032:.045;}
  if(home&&'specularIntensity' in material)material.specularIntensity=.90;
  if('iridescence' in material){material.iridescence=home?.22:.14;if(home){material.iridescenceIOR=1.38;material.iridescenceThicknessRange=[220,380];}}
  // Homepage maps reference visor roughness to 0.028-0.22 so softbox shoulders blur smoothly; ORACLE strip stays matte (0.34).
  const visRoughness=material.roughnessMap?(home?'clamp(0.028+roughnessFactor*0.26,0.028,0.22)':'clamp(0.045+roughnessFactor*0.22,0.045,0.24)'):'0.07';
  const image=options.bannerTexture;
  image.colorSpace='srgb';image.flipY=true;
  material.onBeforeCompile=shader=>{
   shader.uniforms.mvTint={value:tint};shader.uniforms.mvBanner={value:image};
   shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 mvPos;').replace('#include <begin_vertex>','#include <begin_vertex>\nmvPos=position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\nvarying vec3 mvPos;uniform vec3 mvTint;uniform sampler2D mvBanner;').replace('#include <map_fragment>',`#include <map_fragment>
    // The band is mapped by the azimuth around the helmet, not by x: on a plane projection the strip is squeezed at the
    // temples (ORACLE too wide, the Mobil 1 patches cut in half), on the cylinder every degree of the visor gets the same
    // share of the strip. The band rises a little towards its ends.
    float mvAz=atan(mvPos.x,max(mvPos.z,0.001));
    float mvBottom=0.0114-0.0018*pow(clamp(abs(mvAz)/0.95,0.0,1.0),2.0);
    float mvTop=0.0167-0.0022*pow(clamp(abs(mvAz)/0.95,0.0,1.0),2.0);
    float mvBand=smoothstep(mvBottom,mvBottom+0.0004,mvPos.y)*(1.0-smoothstep(mvTop-0.0004,mvTop,mvPos.y))*smoothstep(0.005,0.02,mvPos.z);
    // public/max/materials/season-2023-visor-banner.webp (scripts/build_home_shell_pbr.py) is the strip straightened:
    // its navy band and Mobil 1 patches fill rows BANNER_ROWS = 40..211 of the 2250x280 image, and the mirrored lens
    // below the strip is gone. v = 1 - row / 280, so those rows map exactly onto the band; nothing red is ever sampled.
    vec2 bannerUv=vec2(0.5+mvAz*0.44,mix(0.24643,0.85714,clamp((mvPos.y-mvBottom)/(mvTop-mvBottom),0.0,1.0)));
    vec3 banner=texture2D(mvBanner,bannerUv).rgb;
    float mvPivot=smoothstep(0.92,1.04,abs(mvAz))*smoothstep(-0.008,-0.002,mvPos.y)*(1.0-smoothstep(0.011,0.016,mvPos.y));
    vec3 goldHinge=vec3(0.76,0.58,0.22);
    diffuseColor.rgb=mix(mix(mvTint,banner,mvBand),goldHinge,mvPivot*0.85);
   `).replace('#include <metalnessmap_fragment>','#include <metalnessmap_fragment>\nfloat mvAzM=atan(mvPos.x,max(mvPos.z,0.001));float mvPivotM=smoothstep(0.92,1.04,abs(mvAzM))*smoothstep(-0.008,-0.002,mvPos.y)*(1.0-smoothstep(0.011,0.016,mvPos.y));metalnessFactor=mix(mix('+(home?'0.14':'0.15')+',0.02,mvBand),0.84,mvPivotM);')
     .replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nfloat mvAzR=atan(mvPos.x,max(mvPos.z,0.001));float mvPivotR=smoothstep(0.92,1.04,abs(mvAzR))*smoothstep(-0.008,-0.002,mvPos.y)*(1.0-smoothstep(0.011,0.016,mvPos.y));roughnessFactor=mix(mix('+visRoughness+',0.34,mvBand),0.22,mvPivotR);')
     // The printed strip is matte: no clear coat and no coating sheen on it, and its own clear coat is blurred so the studio
     // soft boxes do not draw hard streaks across the print. The clearcoat and iridescence factors live in the physical
     // material struct, which this three.js release fills in lights_physical_fragment.
     .replace('#include <lights_physical_fragment>','#include <lights_physical_fragment>\n#ifdef USE_CLEARCOAT\nmaterial.clearcoat*=1.0-mvBand*0.85;material.clearcoatRoughness=max(material.clearcoatRoughness,mvBand*0.45);\n#endif\n#ifdef USE_IRIDESCENCE\nmaterial.iridescence*=1.0-mvBand;\n#endif');
  };
  material.customProgramCacheKey=()=> 'mv-source-fit-visor-black-10'+(home?'-home':'')+(material.roughnessMap?'-pbr':'');
 }
 // Retain full 360° 4K UV shell map + ultra-sharp vector front registration & chin vents.
 if(mesh.userData.sourceFit&&mesh.name==='helmet'){
  const art=options.frontArtwork;if(art){art.colorSpace='srgb';art.flipY=true;}
  // The homepage shell reads its PBR channels at the paint values of the home recipe; the scene pages use their own maps.
  const home=options.homeShell===true&&Boolean(options.metalnessMap||options.roughnessMap);
  // The covered panel sits after roughnessmap_fragment, so it takes the physical paint roughness (0.16) directly,
  // keeping clearcoat active across the chin rather than clamping to 0.80 and turning clearcoat off.
  const homeRough=options.homeShell===true?window.MV33_HOME_SHELL.roughness:0;
  const prepare=material.onBeforeCompile;
  material.onBeforeCompile=shader=>{
   if(prepare)prepare.call(material,shader);
   shader.uniforms.mvFrontArt={value:art};shader.uniforms.mvFrontArtReady=options.frontArtworkReady||{value:0};
   shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 mvShellPos;').replace('#include <begin_vertex>','#include <begin_vertex>\nmvShellPos=position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\nvarying vec3 mvShellPos;uniform sampler2D mvFrontArt;uniform float mvFrontArtReady;').replace('#include <map_fragment>',`#include <map_fragment>
    float crownMask=(1.0-smoothstep(0.0154,0.0185,abs(mvShellPos.x)))*smoothstep(0.0162,0.0180,mvShellPos.y)*(1.0-smoothstep(0.0308,0.0325,mvShellPos.y))*smoothstep(0.015,0.022,mvShellPos.z);
    // Same orthographic front box mapping as the bake (scripts/bake_source_fit_helmet.py): u=.50036+10.49823x, v=.46151+8.75640y,
    // so the sharp copy sits exactly on the baked art underneath it (no doubled letters, no visible mask edge).
    vec2 crownUv=vec2(0.50036+mvShellPos.x*10.49823,0.46151+mvShellPos.y*8.75640);
    vec3 crown=texture2D(mvFrontArt,crownUv).rgb;
    diffuseColor.rgb=mix(diffuseColor.rgb,crown,crownMask*mvFrontArtReady);
    float chinMask=(1.0-smoothstep(0.0088,0.0128,abs(mvShellPos.x)))*smoothstep(-0.034,-0.0325,mvShellPos.y)*(1.0-smoothstep(-0.016,-0.014,mvShellPos.y))*smoothstep(0.035,0.042,mvShellPos.z);
    vec2 chinUv=vec2(0.5+mvShellPos.x*10.7,1.0-(2405.0-(mvShellPos.y+0.0283)*(300.0/0.0115))/3000.0);
    vec3 chin=texture2D(mvFrontArt,chinUv).rgb;
    diffuseColor.rgb=mix(diffuseColor.rgb,chin,chinMask*mvFrontArtReady);
    // Chin clean-up, calibrated on the real render with screen-to-helmet ray grids: c = (|x|, -y) of the shell in thousandths
    // of a helmet unit. The white panel covers what the photograph baked below the visor: its seal, the "JUMBO.com" strip, the
    // strap buckle, the chrome clip and the specks around them. Its outline: a wing under each visor end (|x| < 18.6, y > -8.2)
    // that holds the intake, straight sides at |x| = 12.8 down to y = -11.4, then the inner edge of each orange sweep (45
    // degrees; the right sweep runs 0.35 nearer the centre). The sweeps and the top of EA SPORTS (y = -18.2) stay as painted.
    // The colour is the porcelain white as it is baked around the panel: the median of the white texels next to the panel in
    // the re-baked map (sRGB 244, 245, 249, of the separation's #f3f5f8), linear 0.905, 0.913, 0.947.
    float front=smoothstep(0.025,0.04,mvShellPos.z);
    vec2 c=vec2(abs(mvShellPos.x),-mvShellPos.y)*1000.0;
    float sweep=c.y+1.325-0.175*sign(mvShellPos.x);
    float lower=max(1.0-smoothstep(12.65,12.95,c.x),1.0-smoothstep(sweep-0.15,sweep+0.15,c.x));
    float wing=(1.0-smoothstep(18.1,19.0,c.x))*(1.0-smoothstep(8.05,8.35,c.y));
    float cover=front*max(lower,wing)*smoothstep(-0.4,-0.1,c.y)*(1.0-smoothstep(17.45,17.65,c.y));
    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(0.905,0.913,0.947),cover);
    // Chin intakes: the shell has a shallow intake recess under each visor end (ray-cast: a rounded slot at |x| = 11.8,
    // y = -5.6, about 9 x 2 thousandths, plus its rim). It is painted as a dark grille that covers the recess and its rim: the
    // same rounded slot (fourth-power superellipse), a bevelled edge and a fine mesh whose contrast fades before its cells
    // get smaller than a pixel (no checkerboard, no aliasing). The roughness and metalness includes below make it matte, so
    // the clear coat of the shell is off there as well.
    vec2 vent=vec2((c.x-11.9)/5.5,(c.y-5.5)/1.85);
    float ventR=pow(pow(abs(vent.x),4.0)+pow(abs(vent.y),4.0),0.25);
    float ventShape=(1.0-smoothstep(0.90,1.0,ventR))*front;
    float ventCore=1.0-smoothstep(0.0,0.85,ventR);
    vec2 grille=c*2.2;
    vec2 cell=abs(fract(grille)-0.5);
    float cellWidth=max(fwidth(grille.x),fwidth(grille.y));
    float open=(1.0-smoothstep(0.30-cellWidth,0.30+cellWidth,max(cell.x,cell.y)))*(1.0-smoothstep(0.10,0.32,cellWidth));
    vec3 ventColor=mix(mix(vec3(0.085,0.092,0.105),vec3(0.034,0.037,0.043),ventCore),vec3(0.005,0.006,0.008),open);
    float bevel=smoothstep(0.74,0.86,ventR)*(1.0-smoothstep(0.86,1.0,ventR));
    vec3 wall=mix(vec3(0.010,0.011,0.013),vec3(0.36,0.375,0.40),smoothstep(-0.30,0.50,vent.y));
    diffuseColor.rgb=mix(diffuseColor.rgb,mix(ventColor,wall,bevel),ventShape);
   `)
     // The panel gets the paint values of the PBR channels that surround it (homepage .20 / .031, scene pages .227 / .027):
     // the baked "JUMBO.com" letters are gold in those maps and the seal rubber, and would otherwise stay visible as shiny
     // or matte marks under the white. Rubber seals and vents (roughness above 0.38) keep no clear coat.
     .replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,'+(home?homeRough:'.227')+',cover);roughnessFactor=mix(roughnessFactor,0.75,ventShape);')
     .replace('#include <metalnessmap_fragment>','#include <metalnessmap_fragment>\nmetalnessFactor=mix(metalnessFactor,'+(home?'.031':'.027')+',cover);metalnessFactor=mix(metalnessFactor,0.0,ventShape);')
     .replace('#include <lights_physical_fragment>','#include <lights_physical_fragment>\n#ifdef USE_CLEARCOAT\nmaterial.clearcoat*=1.0-smoothstep(0.38,0.50,roughnessFactor);\n#endif');
  };
  material.customProgramCacheKey=()=> 'mv-source-fit-shell-360-v6'+(home?'-home':'');
 }
 if(options.offscreen){
  const prepare=material.onBeforeCompile;
  const programKey=material.customProgramCacheKey.bind(material);
  const previousKey=programKey();
  // The homepage meshes read exposure and curve from the shell recipe; every other mesh keeps .92 + ACES.
  const cfg=options.homeShell===true?window.MV33_HOME_SHELL:null;
  const exposure=cfg?cfg.exposure:.92, curve=cfg?cfg.curve:'aces';
  const finish={
   // Khronos PBR Neutral tone mapping: highlights compress towards white without a hue shift, so the white paint stays white.
   neutral:'outgoingLight=mvPbrNeutral(mvExposed);',
   linear:'outgoingLight=clamp(mvExposed,vec3(0.0),vec3(1.0));',
   aces:'outgoingLight=clamp((mvExposed*(2.51*mvExposed+0.03))/(mvExposed*(2.43*mvExposed+0.59)+0.14),0.0,1.0);'
  }[curve]||'outgoingLight=mvPbrNeutral(mvExposed);';
  // The target is half float and the compositor encodes sRGB: the curve works in linear light and returns linear [0, 1].
  const neutral='vec3 mvPbrNeutral(vec3 color){const float startCompression=0.8-0.04;const float desaturation=0.15;float x=min(color.r,min(color.g,color.b));'
   +'float offset=x<0.08?x-6.25*x*x:0.04;color-=offset;float peak=max(color.r,max(color.g,color.b));if(peak<startCompression)return color;'
   +'const float d=1.0-startCompression;float newPeak=1.0-d*d/(peak+d-startCompression);color*=newPeak/peak;'
   +'float g=1.0-1.0/(desaturation*(peak-newPeak)+1.0);return mix(color,vec3(newPeak),g);}';
  material.onBeforeCompile=shader=>{
   if(prepare)prepare.call(material,shader);
   if(curve==='neutral')shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\n'+neutral);
   shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`
    ${mesh.name==='helmet'&&!mesh.userData.sourceFit ? 'float mvFacing=abs(dot(normalize(normal),normalize(vViewPosition))); float mvRim=pow(1.0-clamp(mvFacing,0.0,1.0),3.0); outgoingLight*=1.0-0.12*mvRim;' : ''}
    vec3 mvExposed=max(outgoingLight*${exposure.toFixed(2)},vec3(0.0));
    ${finish}
    #include <opaque_fragment>
   `);
  };
  material.customProgramCacheKey=()=>previousKey+'-mv-offscreen-finish-4-'+exposure.toFixed(2)+'-'+curve;
 }
 if(edition==='season-2023' && mesh.name==='helmet' && !mesh.userData.sourceFit ){
  const prepare=material.onBeforeCompile;
  const previousKey=material.customProgramCacheKey.bind(material)();
  material.onBeforeCompile=shader=>{
   if(prepare)prepare.call(material,shader);
   shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 mvVentPos;').replace('#include <begin_vertex>','#include <begin_vertex>\nmvVentPos = position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\nvarying vec3 mvVentPos;').replace('#include <map_fragment>',`#include <map_fragment>
    vec2 mvVent=vec2(abs(mvVentPos.x)-0.0105,mvVentPos.y+0.0205);
    float mvVentHeight=0.0017;
    float mvVentWidth=0.0028*clamp((mvVentHeight-mvVent.y)/(2.0*mvVentHeight),0.0,1.0);
    float mvVentDistance=max(abs(mvVent.x)-mvVentWidth,max(mvVent.y-mvVentHeight,-mvVent.y-mvVentHeight));
    float mvVentMask=(1.0-smoothstep(-0.00022,0.00022,mvVentDistance))*smoothstep(0.025,0.038,mvVentPos.z);
    float mvDots=step(0.45,fract((mvVentPos.x+mvVentPos.y)*1500.0))*step(0.45,fract((mvVentPos.x-mvVentPos.y)*1500.0));
    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(0.30+0.22*mvDots),mvVentMask*0.5);
   `);
  };
  material.customProgramCacheKey=()=>previousKey+'-mv-2023-chin-vents-1';
 }
 material.needsUpdate=true;mesh.material=material;return material;
};

/* Materials of the scroll scenes (On Track y9, 404 x9): full 360° 4K Max Verstappen PBR shell + visor + smoked spoiler on the
   reconstructed shell, the model the homepage shows too. A visit opened with ?helmet=artist hands these scenes the artist's
   mesh instead: it is dressed as it is, in its own maps. */
const mv33SceneHelmetParts=/^(helmet|glass|plastic)$/;
const mv33SceneHelmet=(ctrl,model)=>{
 const modelRoot=model?.scene;
 const origHelmetMesh=modelRoot?.getObjectByName('helmet');
 const origGlassMesh=modelRoot?.getObjectByName('glass');
 const sourceFit=Boolean(origHelmetMesh?.userData?.sourceFit || ctrl.helmet.children.some(o=>o.userData?.sourceFit));
 const loader=ctrl.gl.assets.textureLoader;
 const cache=window._mv33SceneHelmetTextures||(window._mv33SceneHelmetTextures={});
 if(sourceFit&&!cache.ready){
  cache.frontArtworkLoaded=false;
  cache.frontArtworkWaiters=[];
  cache.bannerTexture=loader.load('/max/materials/season-2023-visor-banner.webp');
  cache.frontArtwork=loader.load('/max/materials/season-2023-front-flat.png',()=>{
   cache.frontArtworkLoaded=true;
   for(const u of cache.frontArtworkWaiters)if(u._mvActive!==false)u.value=1;
   cache.frontArtworkWaiters.length=0;
  });
  cache.roughnessMap=loader.load('/max/materials/source-fit/season-2023-roughness.webp',t=>{t.flipY=false;t.needsUpdate=true;});
  cache.metalnessMap=loader.load('/max/materials/source-fit/season-2023-metallic.webp',t=>{t.flipY=false;t.needsUpdate=true;});
  cache.zandvoortMap=loader.load('/max/materials/source-fit/zandvoort-2024-helmet.webp',t=>{t.colorSpace='srgb';t.flipY=false;t.needsUpdate=true;});
  cache.ready=true;
 }
 const sceneFrontReady={value:cache.frontArtworkLoaded?1:0,_mvActive:true};
 if(sourceFit&&!cache.frontArtworkLoaded&&cache.frontArtworkWaiters)cache.frontArtworkWaiters.push(sceneFrontReady);
 ctrl._mv33FrontArtworkReady=sceneFrontReady;
 const baseHelmetMap=origHelmetMesh?.material?.map||null;
 const baseHelmetNormal=ctrl.gl.assets.textures?.helmet?.normal||origHelmetMesh?.material?.normalMap||null;
 const baseGlassNormal=ctrl.gl.assets.textures?.glass?.normal||origGlassMesh?.material?.normalMap||null;
 const maxAniso=Math.min(8,ctrl.gl.renderer?.instance?.capabilities?.getMaxAnisotropy?.()||4);

 // Calibrate translucent top/rear aero spoiler so it reads as sleek smoked polycarbonate against dark #080e19.
 if(ctrl.plasticMaterial){
  ctrl.plasticMaterial.opacity=0.11;
  ctrl.plasticMaterial.depthWrite=false;
  if(ctrl.plasticMaterial.color)ctrl.plasticMaterial.color.setHex(0x8fa2bd);
  ctrl.plasticMaterial.needsUpdate=true;
 }

 // The three meshes of the model only: the scene hangs its render plane and its disco effect under the same object, and those keep their materials.
 ctrl.helmet.traverse(mesh=>{
  if(!mesh.isMesh||!mv33SceneHelmetParts.test(mesh.name))return;
  if(origHelmetMesh?.userData?.sourceFit)mesh.userData.sourceFit=true;
  if(mesh.name==='plastic'){
   if(ctrl.plasticMaterial){mesh.renderOrder=1;mesh.material=ctrl.plasticMaterial;}
   return;
  }
  const isShell=mesh.name==='helmet';
  const mat=window.mv33ApplyHelmetMaterial(mesh,ctrl.gl.assets.hdri.light,'season-2023',{
    offscreen:false,
    baseMap:isShell?baseHelmetMap:(origGlassMesh?.material?.map||null),
    normalMap:isShell?baseHelmetNormal:baseGlassNormal,
    roughnessMap:(isShell&&sourceFit)?cache.roughnessMap:null,
    metalnessMap:(isShell&&sourceFit)?cache.metalnessMap:null,
    bannerTexture:sourceFit?cache.bannerTexture:null,
    frontArtwork:sourceFit?cache.frontArtwork:null,
    frontArtworkReady:sourceFit?sceneFrontReady:null
   });
  // Anisotropy on every map. A map that is still loading (the edition PBR channels) is marked by its own loader when
  // the image arrives: marking it now drew an empty texture and logged a warning per map.
  for(const key of ['map','normalMap','roughnessMap','metalnessMap']){
   if(mat[key]){mat[key].anisotropy=maxAniso;if(mat[key].image)mat[key].needsUpdate=true;}
  }
  if(isShell){
   ctrl.helmetMaterial=mat;
   if(ctrl.uniforms?.tCurrentTexture)ctrl.uniforms.tCurrentTexture.value=baseHelmetMap;
   if(ctrl.uniforms?.tNextTexture)ctrl.uniforms.tNextTexture.value=cache.zandvoortMap||baseHelmetMap;
  }else if(mesh.name==='glass'){
   ctrl.glassMaterial=mat;
  }
 });

 // Support 404 scene variant switcher ([data-gl-switcher]) swapping between 2023 Champion & 2024 Zandvoort Tribute liveries.
 if(ctrl.id==='not-found'&&typeof ctrl.translate==='function'&&!ctrl._mv33VariantBound){
  ctrl._mv33VariantBound=true;
  ctrl._mv33VariantSeq=0;
  ctrl._mv33VariantTimer=null;
  const origTranslate=ctrl.translate.bind(ctrl);
  ctrl.translate=function(variant){
   if(this.helmetMaterial&&baseHelmetMap){
    if(this._mv33VariantTimer){clearTimeout(this._mv33VariantTimer);this._mv33VariantTimer=null;}
    const seq=++this._mv33VariantSeq;
    const useZandvoort=(variant==='Dark'||variant==='Google')&&cache.zandvoortMap;
    this._mv33VariantTimer=setTimeout(()=>{
     if(seq!==this._mv33VariantSeq)return;
     this._mv33VariantTimer=null;
     this.helmetMaterial.map=useZandvoort?cache.zandvoortMap:baseHelmetMap;
     if(this._mv33FrontArtworkReady){
      this._mv33FrontArtworkReady._mvActive=!useZandvoort;
      this._mv33FrontArtworkReady.value=useZandvoort?0:(cache.frontArtworkLoaded?1:0);
     }
     this.helmetMaterial.needsUpdate=true;
    },850);
   }
   return origTranslate(variant);
  };
 }
};
window.mv33ApplySceneHelmet = (ctrl) => {
 if(!ctrl||!ctrl.helmet||!ctrl.gl?.assets)return;
 mv33SceneHelmet(ctrl,ctrl.gl.assets.models?.helmet);
};

/* Authored hardware UVs stay intact; painted shell uses full 360° 4K reconstructed livery + PBR maps. */
window.mv33ApplyHelmetMaterial = (mesh, environment, edition='season-2023', options={}) => {
 const material=mesh.material.clone();
 if(options.baseMap)material.map=options.baseMap;
 if(options.normalMap)material.normalMap=options.normalMap;
 if(options.roughnessMap)material.roughnessMap=options.roughnessMap;
 if(options.metalnessMap)material.metalnessMap=options.metalnessMap;
 material.envMap=environment;material.transparent=false;material.opacity=1;material.depthWrite=true;
 if('transmission' in material)material.transmission=0;
 if(mesh.name==='glass'){
  // The ORACLE strip belongs to the separate visor top band.
  material.metalnessMap=null;material.roughnessMap=null;
  if(!mesh.userData.sourceFit)material.map=null;
  material.color.setHex(edition==='zandvoort-2024'?0x795d70:0x9f7a46);
  material.metalness=1;material.roughness=.085;material.envMapIntensity=1.15;
  if('clearcoat' in material){material.clearcoat=.65;material.clearcoatRoughness=.055;}
  material.normalScale?.set(.35,.35);
  material.envMapRotation?.set(0,0,0);
  if('iridescence' in material){material.iridescence=edition==='zandvoort-2024'?.5:.12;material.iridescenceIOR=1.35;material.iridescenceThicknessRange=[180,300];}
 }else if(mesh.name==='helmet'){
  material.color.setHex(0xffffff);
  material.metalness=options.metalnessMap?1.0:.04;
  material.roughness=options.roughnessMap?1.0:(edition==='season-2023'?.24:.26);
  material.envMapIntensity=edition==='season-2023'?1.05:1.0;
  material.normalScale?.set(.45,.45);
  if('specularIntensity' in material)material.specularIntensity=.72;
  if('clearcoat' in material){material.clearcoat=.68;material.clearcoatRoughness=.075;}
 }else{
  // Source normals, roughness and decals use the artist's matching UV layout.
  material.metalness=.16;material.roughness=.24;material.envMapIntensity=1.05;
  material.normalScale?.set(.5,.5);
 }
 if(mesh.userData.sourceFit&&mesh.name==='glass'&&options.bannerTexture){
  const tint=material.color.clone().setHex(0x0b0b0b);material.color.setHex(0xffffff);material.map=null;
  material.envMapIntensity=1.5;material.roughness=.06;material.metalness=.15;
  if('clearcoat' in material){material.clearcoat=.8;material.clearcoatRoughness=.04;}
  if('iridescence' in material)material.iridescence=0;
  const image=options.bannerTexture;
  image.colorSpace='srgb';image.flipY=true;
  material.onBeforeCompile=shader=>{
   shader.uniforms.mvTint={value:tint};shader.uniforms.mvBanner={value:image};
   shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 mvPos;').replace('#include <begin_vertex>','#include <begin_vertex>\nmvPos=position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\nvarying vec3 mvPos;uniform vec3 mvTint;uniform sampler2D mvBanner;').replace('#include <map_fragment>',`#include <map_fragment>
    float mvBottom=0.0114-0.0015*pow(clamp(abs(mvPos.x)/0.036,0.0,1.0),2.0);
    float mvTop=0.0167-0.002*pow(clamp(abs(mvPos.x)/0.036,0.0,1.0),2.0);
    float mvBand=smoothstep(mvBottom,mvBottom+0.0004,mvPos.y)*(1.0-smoothstep(mvTop-0.0004,mvTop,mvPos.y))*smoothstep(0.005,0.02,mvPos.z);
    vec2 bannerUv=vec2(0.5+mvPos.x*10.2,mix(1.0-550.0/1200.0,1.0-465.0/1200.0,clamp((mvPos.y-mvBottom)/(mvTop-mvBottom),0.0,1.0)));
    vec3 banner=texture2D(mvBanner,bannerUv).rgb;
    diffuseColor.rgb=mix(mvTint,banner,mvBand);
   `).replace('#include <metalnessmap_fragment>','#include <metalnessmap_fragment>\nmetalnessFactor=mix(0.15,0.02,mvBand);').replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(0.06,0.32,mvBand);');
  };
  material.customProgramCacheKey=()=> 'mv-source-fit-visor-black-1';
 }
 // Retain full 360° 4K UV shell map + ultra-sharp vector front registration & chin vents.
 if(mesh.userData.sourceFit&&mesh.name==='helmet'){
  const art=options.frontArtwork;if(art){art.colorSpace='srgb';art.flipY=true;}
  const prepare=material.onBeforeCompile;
  material.onBeforeCompile=shader=>{
   if(prepare)prepare.call(material,shader);
   shader.uniforms.mvFrontArt={value:art};shader.uniforms.mvFrontArtReady=options.frontArtworkReady||{value:0};
   shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 mvShellPos;').replace('#include <begin_vertex>','#include <begin_vertex>\nmvShellPos=position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\nvarying vec3 mvShellPos;uniform sampler2D mvFrontArt;uniform float mvFrontArtReady;').replace('#include <map_fragment>',`#include <map_fragment>
    float crownMask=(1.0-smoothstep(0.0154,0.0185,abs(mvShellPos.x)))*smoothstep(0.0162,0.0180,mvShellPos.y)*(1.0-smoothstep(0.0308,0.0325,mvShellPos.y))*smoothstep(0.015,0.022,mvShellPos.z);
    vec2 crownUv=vec2(0.5+mvShellPos.x*10.22,1.0-(1150.0-(mvShellPos.y-0.0175)*(370.0/0.013))/3000.0);
    vec3 crown=texture2D(mvFrontArt,crownUv).rgb;
    diffuseColor.rgb=mix(diffuseColor.rgb,crown,crownMask*mvFrontArtReady);
    float chinMask=(1.0-smoothstep(0.0088,0.0128,abs(mvShellPos.x)))*smoothstep(-0.034,-0.0325,mvShellPos.y)*(1.0-smoothstep(-0.016,-0.014,mvShellPos.y))*smoothstep(0.035,0.042,mvShellPos.z);
    vec2 chinUv=vec2(0.5+mvShellPos.x*10.7,1.0-(2405.0-(mvShellPos.y+0.0283)*(300.0/0.0115))/3000.0);
    vec3 chin=texture2D(mvFrontArt,chinUv).rgb;
    diffuseColor.rgb=mix(diffuseColor.rgb,chin,chinMask*mvFrontArtReady);
    float front=smoothstep(0.025,0.04,mvShellPos.z);
    float centre=1.0-smoothstep(0.026,0.031,abs(mvShellPos.x));
    float band=smoothstep(-0.010,-0.0085,mvShellPos.y)*(1.0-smoothstep(-0.001,-0.0002,mvShellPos.y));
    float unwanted=front*centre*band;
    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(0.92,0.94,0.96),unwanted);
    vec2 vent=vec2((abs(mvShellPos.x)-0.012)/0.0053,(mvShellPos.y+0.0054)/0.0017);
    float ventShape=(1.0-smoothstep(0.84,1.0,length(vent)))*front*centre*band;
    vec2 grille=fract(vec2(mvShellPos.x*1800.0,mvShellPos.y*2000.0));
    float holes=step(0.48,grille.x)*step(0.48,grille.y);
    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(0.10+0.18*holes),ventShape*0.9);
   `);
  };
  material.customProgramCacheKey=()=> 'mv-source-fit-shell-360-v2';
 }
 if(options.offscreen){
  const prepare=material.onBeforeCompile;
  const programKey=material.customProgramCacheKey.bind(material);
  const previousKey=programKey();
  material.onBeforeCompile=shader=>{
   if(prepare)prepare.call(material,shader);
   shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`
    ${mesh.name==='helmet'&&!mesh.userData.sourceFit ? 'float mvFacing=abs(dot(normalize(normal),normalize(vViewPosition))); float mvRim=pow(1.0-clamp(mvFacing,0.0,1.0),3.0); outgoingLight*=1.0-0.12*mvRim;' : ''}
    vec3 mvExposed=max(outgoingLight*0.92,vec3(0.0));
    outgoingLight=clamp((mvExposed*(2.51*mvExposed+0.03))/(mvExposed*(2.43*mvExposed+0.59)+0.14),0.0,1.0);
    #include <opaque_fragment>
   `);
  };
  material.customProgramCacheKey=()=>previousKey+'-mv-offscreen-finish-2';
 }
 if(edition==='season-2023' && mesh.name==='helmet' && !mesh.userData.sourceFit){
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

/* Apply full 360° 4K Max Verstappen PBR shell + visor + smoked spoiler materials to secondary 3D scenes (On Track y9, 404 x9). */
window.mv33ApplySceneHelmet = (ctrl) => {
 if(!ctrl||!ctrl.helmet||!ctrl.gl?.assets)return;
 const modelRoot=ctrl.gl.assets.models?.helmet?.scene;
 const origHelmetMesh=modelRoot?.getObjectByName('helmet');
 const origGlassMesh=modelRoot?.getObjectByName('glass');
 const sourceFit=Boolean(origHelmetMesh?.userData?.sourceFit || ctrl.helmet.children.some(o=>o.userData?.sourceFit));
 const loader=ctrl.gl.assets.textureLoader;
 const cache=window._mv33SceneHelmetTextures||(window._mv33SceneHelmetTextures={});
 if(sourceFit&&!cache.ready){
  cache.frontArtworkReady={value:0};
  cache.bannerTexture=loader.load('/max/helmet-2023-front-hq.jpg');
  cache.frontArtwork=loader.load('/max/materials/season-2023-front-flat.png',()=>{cache.frontArtworkReady.value=1;});
  cache.roughnessMap=loader.load('/max/materials/source-fit/season-2023-roughness.webp',t=>{t.flipY=false;t.needsUpdate=true;});
  cache.metalnessMap=loader.load('/max/materials/source-fit/season-2023-metallic.webp',t=>{t.flipY=false;t.needsUpdate=true;});
  cache.zandvoortMap=loader.load('/max/materials/source-fit/zandvoort-2024-helmet.webp',t=>{t.colorSpace='srgb';t.flipY=false;t.needsUpdate=true;});
  cache.ready=true;
 }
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

 ctrl.helmet.traverse(mesh=>{
  if(!mesh.isMesh)return;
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
   frontArtworkReady:sourceFit?cache.frontArtworkReady:null
  });
  for(const key of ['map','normalMap','roughnessMap','metalnessMap']){
   if(mat[key]){mat[key].anisotropy=maxAniso;mat[key].needsUpdate=true;}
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
  const origTranslate=ctrl.translate.bind(ctrl);
  ctrl.translate=function(variant){
   if(this.helmetMaterial&&baseHelmetMap){
    const useZandvoort=(variant==='Dark'||variant==='Google')&&cache.zandvoortMap;
    setTimeout(()=>{
     this.helmetMaterial.map=useZandvoort?cache.zandvoortMap:baseHelmetMap;
     if(cache.frontArtworkReady)cache.frontArtworkReady.value=useZandvoort?0:1;
     this.helmetMaterial.needsUpdate=true;
    },850);
   }
   return origTranslate(variant);
  };
 }
};

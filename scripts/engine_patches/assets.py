"""Asset loading reliability, disco/redundant texture decoupling, on-demand tracks, and WebGL fallback."""
from __future__ import annotations

from pathlib import Path
from .core import patch_exact, patch_span

_BZ_CLASS_REPLACEMENT = r'''class BZ{
constructor(){
 this.gl=new RQ;
 this.dracoLoader=new wY;
 this.dracoLoader.setDecoderPath(window.landoGL.assets.draco);
 this.gltfLoader=new yY;
 this.gltfLoader.setDRACOLoader(this.dracoLoader);
 this.rgbeLoader=new fY;
 this.textureLoader=new OJ;
 this.ktx2TextureLoader=new hE;
 this.ktx2TextureLoader.setTranscoderPath(window.landoGL.assets.ktx2);
 this.ktx2TextureLoader.detectSupport(this.gl.renderer.instance);
 this.fontLoader=new bY;
 this.models={head:null,helmet:null,tracks:null,disco:null};
 this.fonts={brier:{atlas:null,json:null},mona:{atlas:null,json:null}};
 this.textures={
  head:{diffuse:null,shadow:{default:null,softerEdit:null,toZipEdit:null},depth:null,alpha:null,normal:null,roughness:null},
  helmet:{diffuseLime:null,diffuseDark:null,diffuseGrid:null,diffuseDisco:null,diffuseGoogle:null,normal:null,roughness:null,metallic:null},
  glass:{base:null,normal:null,roughness:null,metallic:null},
  plastic:{matcap:null},
  disco:{matcap:null,mask:null,lensFlare:null},
  noise:{texture:null},
  matcaps:{track:null},
  notFound:{diffuse:null}
 };
 this.hdri={dark:null,light:null,faded:null,studio:null};
 this.activeTextureLoader=this.customTextureLoader;
 this._tracksPromise=null;
}
_loadWithRetry(run,url,onSuccess,opts={}){
 const maxRetries=typeof opts.retries==='number'?opts.retries:2;
 const timeoutMs=typeof opts.timeoutMs==='number'?opts.timeoutMs:12000;
 const maxTotalMs=typeof opts.maxTotalMs==='number'?opts.maxTotalMs:15000;
 const critical=Boolean(opts.critical);
 const started=Date.now();
 return new Promise(resolve=>{
  let attempt=0,done=false;
  const finish=(val)=>{if(done)return;done=true;resolve(val);};
  const step=()=>{
   if(done)return;
   const remaining=maxTotalMs-(Date.now()-started);
   if(remaining<=0){
    const msg='Asset budget exceeded ('+(critical?'critical':'optional')+'): '+url+' ('+maxTotalMs+'ms)';
    console.error(msg);window.mv33Errors?.push(msg);
    if(critical)window.mv33ActivateFallback?.(msg);
    finish(null);return;
   }
   const waitMs=Math.max(1,Math.min(timeoutMs,remaining));
   let settled=false;
   const timer=setTimeout(()=>{
    if(settled||done)return;
    onFail(new Error('Timeout loading '+url+' ('+waitMs+'ms)'));
   },waitMs);
   const onOk=res=>{
    if(settled||done)return;
    settled=true;clearTimeout(timer);
    try{
     onSuccess(res);
     finish(res);
    }catch(err){
     const msg='Asset onSuccess failed ('+(critical?'critical':'optional')+'): '+url+' — '+(err?.message||err);
     console.error(msg);window.mv33Errors?.push(msg);
     if(critical)window.mv33ActivateFallback?.(msg);
     finish(null);
    }
   };
   const onFail=err=>{
    if(settled||done)return;
    settled=true;clearTimeout(timer);
    const delay=150*(attempt+1);
    if(attempt<maxRetries&&(Date.now()-started+delay)<maxTotalMs){
     attempt++;
     setTimeout(step,delay);
     return;
    }
    const msg='Asset failed ('+(critical?'critical':'optional')+'): '+url+' — '+(err?.message||err);
    console.error(msg);
    window.mv33Errors?.push(msg);
    if(critical)window.mv33ActivateFallback?.(msg);
    finish(null);
   };
   try{run(url,onOk,onFail);}catch(err){onFail(err);}
  };
  step();
 });
}
async customTextureLoader(A,Q,opts={}){
 const bridgeMs=typeof opts.bridgeTimeoutMs==='number'?opts.bridgeTimeoutMs:Math.min(typeof opts.timeoutMs==='number'?opts.timeoutMs:12000,4000);
 if(window.mv33TextureURL){
  let bTimer;
  try{
   A=await Promise.race([
    Promise.resolve(window.mv33TextureURL(A)),
    new Promise((_,reject)=>{bTimer=setTimeout(()=>reject(new Error('mv33TextureURL timeout ('+bridgeMs+'ms)')),bridgeMs);})
   ]);
  }catch(err){
   const msg='Texture bridge error for '+A+': '+(err?.message||err);
   console.error(msg);window.mv33Errors?.push(msg);
  }finally{clearTimeout(bTimer);}
 }
 return this._loadWithRetry((u,ok,fail)=>this.textureLoader.load(u,ok,void 0,fail),A,Q,opts);
}
customKtx2TextureLoader(A,Q,opts={}){
 return this._loadWithRetry((u,ok,fail)=>this.ktx2TextureLoader.load(u,ok,void 0,fail),A,Q,opts);
}
customModelLoader(A,Q,opts={}){
 return this._loadWithRetry((u,ok,fail)=>this.gltfLoader.load(u,ok,void 0,fail),A,Q,opts);
}
customHdriLoader(A,Q,opts={}){
 return this._loadWithRetry((u,ok,fail)=>this.rgbeLoader.load(u,ok,void 0,fail),A,Q,opts);
}
customFontLoader(A,Q,opts={}){
 return this._loadWithRetry((u,ok,fail)=>this.fontLoader.load(u,ok,void 0,fail),A,Q,opts);
}
ensureTracks(){
 if(this.models.tracks)return Promise.resolve(this.models.tracks);
 if(!this._tracksPromise){
  this._tracksPromise=this.customModelLoader(window.landoGL.assets.models.tracks,Q=>{this.models.tracks=Q;},{critical:false}).then(res=>{
   if(!res)this._tracksPromise=null;
   return this.models.tracks;
  });
 }
 return this._tracksPromise;
}
setTexturesParams(){
 if(this.textures.head.diffuse){
  this.textures.head.diffuse.minFilter=rE,this.textures.head.diffuse.magFilter=q0,
  this.textures.head.diffuse.anisotropy=Math.min(8,this.gl.renderer.instance.capabilities.getMaxAnisotropy()),this.textures.head.diffuse.colorSpace=VB;
 }
 if(this.textures.head.shadow.softerEdit){
  this.textures.head.shadow.softerEdit.minFilter=rE,this.textures.head.shadow.softerEdit.magFilter=q0,
  this.textures.head.shadow.softerEdit.anisotropy=Math.min(8,this.gl.renderer.instance.capabilities.getMaxAnisotropy()),this.textures.head.shadow.softerEdit.colorSpace=VB;
 }
 if(this.gl.isDebug){
  if(this.textures.head.shadow.default)this.textures.head.shadow.default.minFilter=K0,this.textures.head.shadow.default.magFilter=K0,this.textures.head.shadow.default.colorSpace=VB;
  if(this.textures.head.shadow.toZipEdit)this.textures.head.shadow.toZipEdit.minFilter=K0,this.textures.head.shadow.toZipEdit.magFilter=K0,this.textures.head.shadow.toZipEdit.colorSpace=VB;
 }
 if(this.textures.head.depth)this.textures.head.depth.colorSpace=VB;
 if(this.textures.matcaps.track)this.textures.matcaps.track.colorSpace=VB;
 for(let A in this.textures)if(A!="head")for(let Q in this.textures[A]){
  const tex=this.textures[A][Q];
  if(!tex)continue;
  tex.flipY=!1,tex.minFilter=rE,tex.magFilter=q0,tex.wrapS=DC,tex.wrapT=DC;
 }
 if(this.textures.notFound.diffuse)this.textures.notFound.diffuse.flipY=!0;
}
setHDRIParams(){
 if(this.hdri.light)this.hdri.light.mapping=$I;
 if(this.hdri.faded)this.hdri.faded.mapping=$I;
 if(this.gl.isDebug&&this.hdri.dark)this.hdri.dark.mapping=$I;
}
async load(){
 const hasHead=Boolean(document.querySelector('[data-gl="head"]'));
 const hasTracks=Boolean(document.querySelector('[data-gl="tracks"]'));
 const hasHelmetScene=hasHead||Boolean(document.querySelector('[data-gl="helmet-scroll"],[data-gl="not-found"]'));
 this.promises=[
  this.activeTextureLoader(window.landoGL.assets.textures.head.diffuse,Q=>{this.textures.head.diffuse=Q},{critical:hasHead}),
  this.activeTextureLoader(window.landoGL.assets.textures.head.depth,Q=>{this.textures.head.depth=Q},{critical:false}),
  this.activeTextureLoader(window.landoGL.assets.textures.head.alpha,Q=>{this.textures.head.alpha=Q},{critical:hasHead}),
  this.customTextureLoader(window.landoGL.assets.textures.head.normal,Q=>{this.textures.head.normal=Q},{critical:false}),
  this.activeTextureLoader(window.landoGL.assets.textures.head.roughness,Q=>{this.textures.head.roughness=Q},{critical:false}),
  this.activeTextureLoader(window.landoGL.assets.textures.head.shadow.default,Q=>{this.textures.head.shadow.default=Q},{critical:false}),
  this.activeTextureLoader(window.landoGL.assets.textures.head.shadow.softerEdit,Q=>{this.textures.head.shadow.softerEdit=Q},{critical:false}),
  // Decoupled: disabled disco assets (disco-02.glb + disco textures) and unused Lando diffuse/roughness/metallic maps are no longer preloaded.
  this.customTextureLoader(window.landoGL.assets.textures.helmet.normal,Q=>{this.textures.helmet.normal=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.textures.glass.normal,Q=>{this.textures.glass.normal=Q},{critical:false}),
  this.activeTextureLoader(window.landoGL.assets.textures.glass.roughness,Q=>{this.textures.glass.roughness=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.textures.matcaps.track,Q=>{this.textures.matcaps.track=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.textures.noise.texture,Q=>{this.textures.noise.texture=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.textures.plastic.matcap,Q=>{this.textures.plastic.matcap=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.textures.notFound.diffuse,Q=>{this.textures.notFound.diffuse=Q},{critical:false}),
  this.customModelLoader(window.landoGL.assets.models.helmet,Q=>{this.models.helmet=Q},{critical:hasHelmetScene}),
  this.customHdriLoader(window.landoGL.assets.hdri.light,Q=>{this.hdri.light=Q;if(Q)this.hdri.light.mapping=$I},{critical:false}),
  this.customHdriLoader(window.landoGL.assets.hdri.faded,Q=>{this.hdri.faded=Q,this.hdri.studio=Q,this.hdri.faded.mapping=$I},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.fonts.brier.atlas,Q=>{this.fonts.brier.atlas=Q},{critical:false}),
  this.customTextureLoader(window.landoGL.assets.fonts.mona.atlas,Q=>{this.fonts.mona.atlas=Q},{critical:false}),
  this.customFontLoader(window.landoGL.assets.fonts.brier.json,Q=>{this.fonts.brier.json=Q},{critical:false}),
  this.customFontLoader(window.landoGL.assets.fonts.mona.json,Q=>{this.fonts.mona.json=Q},{critical:false})
 ];
 if(this.gl.isDebug){
  this.promises.push(this.activeTextureLoader(window.landoGL.assets.textures.head.shadow.toZipEdit,Q=>{this.textures.head.shadow.toZipEdit=Q},{critical:false}));
  this.promises.push(this.customHdriLoader(window.landoGL.assets.hdri.dark,Q=>{this.hdri.dark=Q;if(Q)this.hdri.dark.mapping=$I},{critical:false}));
 }
 if(hasTracks)this.promises.push(this.ensureTracks());
 await Promise.all(this.promises);
 this.setTexturesParams();
 this.setHDRIParams();
}
}'''


def apply_asset_patches(engine: str, *, public: Path) -> str:
    """Patch asset URLs, HDRIs, loader reliability, disco decoupling, and WebGL fallback."""
    engine = patch_exact(engine, 'https://lando.itsoffbrand.io/gl', '/gl', 'gl base url')
    engine = patch_exact(engine, 'https://assets.itsoffbrand.io/lando/rive/', '/rive/', 'rive assets base url')
    engine = patch_exact(engine, 'https://lando.itsoffbrand.io/rive/', '/rive/', 'rive base url')
    engine = patch_exact(
        engine,
        'f.wasmURL="https://unpkg.com/".concat(C.name,"@").concat(C.version,"/rive.wasm")',
        'f.wasmURL="/rive/rive.wasm"',
        'rive wasm local url',
    )
    engine = patch_exact(
        engine,
        'var s="https://cdn.jsdelivr.net/npm/".concat(C.name,"@").concat(C.version,"/rive_fallback.wasm")',
        'var s="/rive/rive.wasm"',
        'rive fallback wasm local url',
    )
    engine = patch_exact(engine, 'iQ=window.innerWidth>991?"webp":"ktx2"', 'iQ="webp"', 'force webp textures')
    # Neutralize legacy Vimeo stream loader (no external player.vimeo.com requests).
    engine = patch_span(
        engine,
        'var z$=VA(()=>{U_=(()=>{',
        'function PL(){',
        'var z$=VA(()=>{U_={init:()=>Promise.resolve(),destroyAll:()=>{},getPlayers:()=>[]}});',
        'neutralize vimeo stream loader',
    )

    # Neutral & homepage studio HDRIs.
    neutral_hdri = 'max/hdri/studio_small_08_1k--neutral.hdr'
    if not (public / neutral_hdri).is_file() or (public / neutral_hdri).stat().st_size == 0:
        raise SystemExit(f'{neutral_hdri} is missing: run npm run hdri:neutral')
    engine = patch_exact(engine, 'vQ+"/hdri/studio_small_08_1k--light.hdr"', f'"/{neutral_hdri}"', 'neutral studio HDRI')

    studio_hdri = 'max/hdri/studio_small_08_1k--studio.hdr'
    if not (public / studio_hdri).is_file() or (public / studio_hdri).stat().st_size == 0:
        raise SystemExit(f'{studio_hdri} is missing: run npm run hdri:neutral')
    engine = patch_exact(engine, 'vQ+"/hdri/studio_small_08_1k--faded.hdr"', f'"/{studio_hdri}"', 'homepage studio HDRI')

    # Track matcap remap.
    engine = patch_exact(
        engine,
        'vQ+"/textures/tracks/lando__matcap-02.webp"',
        '"/max/materials/mv-track-matcap.webp"',
        'track matcap remap',
    )

    # Replace class BZ with retry/timeout/critical-fallback/decoupled-disco/on-demand-tracks implementation.
    engine = patch_span(engine, 'class BZ{', 'var tM=VA(()=>{', _BZ_CLASS_REPLACEMENT, 'asset loader BZ reliability')

    # Stub disabled disco visual class I8 (also removes its keypress listener).
    engine = patch_span(
        engine,
        'class I8{',
        'var X9=VA(()=>{VQ();LB();n5();_B()});',
        'class I8{constructor(){this.direction=-1;this.instance=new TB;}transition(){}update(){}}',
        'stub disabled disco class I8',
    )

    # Export Three.js symbols + WebGL2 / critical-asset static homepage fallback helper.
    engine = patch_exact(
        engine,
        'if(eR.isWebGL2Available())bI=new RQ({canvas:"canvas.gl"});else console.log("WebGL 2.0 is not available - initializing fallback."),document.documentElement.classList.add("gl-fallback")',
        "window.MV33_THREE={MeshPhysicalMaterial:bE,MeshStandardMaterial:Y0,HalfFloatType:vB,UnsignedByteType:L0,LinearFilter:q0,LinearMipmapLinearFilter:rE,"
        "supportsHalfFloatRT(renderer){const gl=renderer?.getContext?.();return Boolean(gl&&renderer.capabilities?.isWebGL2&&"
        "(gl.getExtension('EXT_color_buffer_float')||gl.getExtension('EXT_color_buffer_half_float')));}};"
        "window.mv33ActivateFallback=function(reason){"
        "if(window.mv33FallbackActive)return;window.mv33FallbackActive=true;"
        "document.documentElement.classList.add('gl-fallback');"
        "if(reason)window.mv33Errors?.push(String(reason));"
        "window.loadingComplete=true;"
        "const openCurtain=()=>{"
        "const tr=window.mv33Transition;"
        "if(tr&&typeof tr.reveal==='function'){if(tr.phase==='idle'&&typeof tr.mount==='function')tr.mount();tr.reveal({force:true});return;}"
        "const el=document.querySelector('.transition-w');"
        "if(el){el.dataset.phase='complete';el.style.visibility='hidden';el.style.pointerEvents='none';el.setAttribute('aria-hidden','true');}"
        "};"
        "setTimeout(openCurtain,150);"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>setTimeout(openCurtain,200),{once:true});"
        "};"
        'if(eR.isWebGL2Available())bI=new RQ({canvas:"canvas.gl"});else console.log("WebGL 2.0 is not available - initializing fallback."),window.mv33ActivateFallback("WebGL 2.0 unavailable")',
        'three.js symbol export and webgl fallback',
    )

    # Guard createCarouselText() against null optional font JSON/atlas so failed font loads never crash scene init.
    engine = patch_exact(
        engine,
        'createCarouselText(A){let Q=new MU({text:A.text.toUpperCase(),font:A.font=="brier"?this.gl.assets.fonts.brier.json.data:this.gl.assets.fonts.mona.json.data,',
        'createCarouselText(A){const mvFont=A.font=="brier"?this.gl.assets.fonts.brier:this.gl.assets.fonts.mona;if(!mvFont?.json?.data||!mvFont?.atlas)return{mesh:new TB,update(){}};let Q=new MU({text:A.text.toUpperCase(),font:mvFont.json.data,',
        'null-safe carousel font consumer',
    )

    # Guard RQ.init() so critical asset failure still leaves a usable static homepage instead of throwing.
    engine = patch_exact(
        engine,
        'init(){if(this.renderer.add(),this.isDebug)this.debug=new t9;if(this.world=new l9,m.ticker.add(this.update.bind(this),!1,!0),this.world.add(),this.isDebug)this.setDebug();this.isLoaded=!0,',
        'init(){if(window.mv33FallbackActive){this.isLoaded=!1;return}try{if(this.renderer.add(),this.isDebug)this.debug=new t9;if(this.world=new l9,m.ticker.add(this.update.bind(this),!1,!0),this.world.add(),this.isDebug)this.setDebug();this.isLoaded=!0;}catch(err){console.error(err);window.mv33ActivateFallback?.("WebGL init failed: "+err);return}',
        'safe RQ.init fallback guard',
    )

    return engine

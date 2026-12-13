/* Unified MV33 Orange (#ef6b19) + Dark Navy (#101b30) transition & loader controller (1:1 with landonorris.com):
   Uses ONE shared live-animating MV logo layer (.mv-intro-poster / .mv-loader-breath) across:
   1. Cold boot (mount -> reveal): #ef6b19 orange curtain, live #101b30 MV emblem + bottom MAX VERSTAPPEN label,
      minimum 2 full integer cycles, loops infinitely while loading, exits on exact integer cycle via
      center MV knockout iris reveal (and permanently hides bottom label for subsequent in-app transitions).
   2. In-app route transition (routeCover -> routeReveal): transparent backdrop -> single bold italic orange "3"
      zooms forward over live outgoing page; at ~22% advance (while the outgoing page is still visible around "3"),
      the SAME live-animating #101b30 MV emblem emerges in the crossbar of "3" ALREADY IN MOTION and scales smoothly
      into the full #ef6b19 curtain hold (zero jump/reset while Taxi.js swaps views) -> center "3" knockout iris
      expands to reveal the destination page.
   3. Standalone 3D helmet / assets handoff: continues the exact same live-animating MV emblem on the orange curtain. */
(() => {
 const CYCLE_MS=1500,MIN_CYCLES=1,BOUNDARY_EPS_MS=8,HANDOFF_KEY='mv33:route-handoff';
 const BG_ORANGE='#ef6b19',INK_NAVY='#101b30';
 const ROUTE_LOGO_SCALE=0.46;
 let root,mask,logo,shade,routeLayer,frame=0,timer=0,helmetGateTimer=0,phase='idle',mode='boot',startedAt=0,cycles=0,coverResolve=null;
 function settleCover(){
  if(coverResolve){const fn=coverResolve;coverResolve=null;fn();}
 }
 const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
 const mvArt='<path d="M561.703 156.65L673.914 268.775H449.493Z"/><path d="M112.21 156.65L224.747 268.775H0Z"/><path d="M336.957 335.725L0 0L213.33 33.475L336.957 156.65L460.584 33.475L673.914 0Z"/>';
 // Single bold motorsport-italic driver number "3" in 112x140 space; solid crossbar centered around (56, 66).
 const digit3='<path d="M16 14H98L108 26L99 58L83 68L96 80L85 116L69 128H6L11 104H65L72 82L64 76H24L29 54H68L76 37H11Z"/>';
 const transformMV=(scale,cx,cy)=>`translate(${cx} ${cy}) scale(${scale}) translate(-337 -${169+(245-169)*Math.min(1,Math.max(0,(scale-.3)/2))})`;
 const transform3=(scale,cx,cy)=>`translate(${cx} ${cy}) scale(${scale}) translate(-56 -70)`;

 function getLoaderAnimations(){
  if(!logo)return [];
  return logo.getAnimations({subtree:true}).filter(a=>typeof a.animationName==='string'&&a.animationName.startsWith('mv-loader-'));
 }
 function getMasterAnimation(){
  const breath=logo?.querySelector('.mv-loader-breath');
  return breath?.getAnimations().find(a=>a.animationName==='mv-loader-cycle')||null;
 }
 function ensureLogoPlaying(reset=false){
  if(!logo||reduced())return;
  const anims=getLoaderAnimations();
  for(const a of anims){
   try{a.effect?.updateTiming({iterations:Infinity,fill:'none'});}catch{}
   if(reset){try{a.cancel();}catch{}}
   try{a.play();}catch{}
  }
 }
 function setLogoTransform(scale,opacity){
  if(!logo)return;
  logo.style.zIndex='3';
  logo.style.pointerEvents='none';
  logo.style.transformOrigin='center';
  logo.style.transform=scale===1?'':`scale(${scale})`;
  logo.style.opacity=String(opacity);
 }
 function renderBootIris(progress){
  const w=innerWidth,h=innerHeight,initial=Math.min(w*.3,210)/674;
  const eased=progress*progress*progress;
  const scale=initial*Math.exp(Math.log(Math.max(w,h)*.07/initial)*eased);
  root.querySelector('.mv-intro').setAttribute('viewBox',`0 0 ${w} ${h}`);
  mask.setAttribute('transform',transformMV(scale,w/2,h/2));
  mask.style.opacity=progress>0?'1':'0';
  shade.setAttribute('fill',BG_ORANGE);
  shade.style.opacity=phase==='revealing'?'1':'0';
  if(logo)logo.style.opacity=String(1-Math.min(1,progress*5));
  root.dataset.progress=progress.toFixed(3);
 }
 function ensureRouteLayer(){
  if(!root)root=document.querySelector('.transition-w');
  if(!root)return null;
  if(!root.querySelector('.mv-route-stage')){
   root.insertAdjacentHTML('beforeend',`
    <div class="mv-route-stage" aria-hidden="true" style="position:absolute;inset:0;z-index:2;overflow:hidden;pointer-events:none;display:none">
     <svg class="mv-route-svg" xmlns="http://www.w3.org/2000/svg" style="position:absolute;inset:0;width:100%;height:100%;display:block">
      <defs>
       <mask id="mv-route-iris-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="100%" height="100%">
        <rect x="0" y="0" width="100%" height="100%" fill="white"/>
        <g class="mv-route-hole" fill="black">${digit3}</g>
       </mask>
      </defs>
      <g class="mv-route-zoom-group">
       <g class="mv-route-num3" fill="${BG_ORANGE}">${digit3}</g>
      </g>
      <rect class="mv-route-curtain" x="0" y="0" width="100%" height="100%" fill="${BG_ORANGE}" mask="url(#mv-route-iris-mask)" style="opacity:0"/>
     </svg>
    </div>
   `);
  }
  routeLayer=root.querySelector('.mv-route-stage');
  return routeLayer;
 }

 function mount(){
  if(root&&phase!=='complete'&&phase!=='idle')return;
  root=document.querySelector('.transition-w');if(!root)return;
  cancelAnimationFrame(frame);clearTimeout(timer);clearTimeout(helmetGateTimer);settleCover();
  startedAt=performance.now();cycles=0;
  logo=root.querySelector('.mv-intro-poster');
  if(!root.querySelector('.mv-intro')){
   root.insertAdjacentHTML('afterbegin',`<svg class="mv-intro" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><defs><mask id="mv-intro-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="100%" height="100%"><rect x="0" y="0" width="100%" height="100%" fill="white"/><g class="mv-intro-hole" fill="black">${mvArt}</g></mask></defs><rect class="mv-intro-shade" width="100%" height="100%" fill="${BG_ORANGE}" mask="url(#mv-intro-mask)"/></svg>`);
  }
  mask=root.querySelector('.mv-intro-hole');shade=root.querySelector('.mv-intro-shade');
  ensureRouteLayer();

  // Seamless handoff when entering/leaving standalone 3D helmet edition / assets pages:
  // continue directly on the solid MV33 Orange curtain with the SAME live-animating MV emblem.
  let handoff=false;
  try{
   const raw=sessionStorage.getItem(HANDOFF_KEY);
   if(raw){
    sessionStorage.removeItem(HANDOFF_KEY);
    if(Date.now()-Number(raw)<12000)handoff=true;
   }
  }catch{}

  if(handoff){
   mode='route';
   shade.style.opacity='0';
   root.style.cssText='visibility:visible;pointer-events:auto;background:transparent';
   root.removeAttribute('aria-hidden');
   showOrangeCurtainHold();
   phase='route-hold';root.dataset.phase=phase;root.dataset.mode='route';
   return;
  }

  mode='boot';root.dataset.mode='boot';
  if(!logo)return;
  const label=logo.querySelector('.mv-loader-label');
  if(label){label.style.display='';label.style.opacity='1';}
  setLogoTransform(1,1);
  ensureLogoPlaying(false);
  if(routeLayer)routeLayer.style.display='none';
  const breath=logo.querySelector('.mv-loader-breath');
  const master=getMasterAnimation();
  cycles=Math.floor(Number(master?.currentTime||0)/CYCLE_MS);root.dataset.cycles=String(cycles);
  delete root.dataset.targetCycles;
  if(breath&&!breath.dataset.mvBound){
   breath.dataset.mvBound='1';
   breath.addEventListener('animationiteration',event=>{
    if(event.target!==event.currentTarget)return;
    const current=getMasterAnimation();
    cycles=Math.max(cycles+1,Math.floor((Number(current?.currentTime||0)+50)/CYCLE_MS));
    root.dataset.cycles=String(cycles);
   });
  }
  root.style.cssText=`visibility:visible;pointer-events:auto;background:${BG_ORANGE}`;
  root.removeAttribute('aria-hidden');
  root.setAttribute('role','status');root.setAttribute('aria-label','正在加载维斯塔潘 / Loading Max Verstappen');
  phase='loading';root.dataset.phase=phase;renderBootIris(0);
 }

 function showOrangeCurtainHold(){
  ensureRouteLayer();
  const w=innerWidth,h=innerHeight;
  const svg=routeLayer.querySelector('.mv-route-svg');
  const zoomG=routeLayer.querySelector('.mv-route-zoom-group');
  const curtain=routeLayer.querySelector('.mv-route-curtain');
  const hole=routeLayer.querySelector('.mv-route-hole');
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  routeLayer.style.display='block';
  zoomG.style.display='none';
  hole.style.opacity='0';
  hole.setAttribute('transform',transform3(0.001,w/2,h/2));
  curtain.style.opacity='1';
  if(logo){
   const label=logo.querySelector('.mv-loader-label');
   if(label){label.style.opacity='0';label.style.display='none';}
   setLogoTransform(ROUTE_LOGO_SCALE,1);
   ensureLogoPlaying(false);
  }
 }

 function finishReady(targetCycles){
  if(phase!=='ready')return;
  clearTimeout(timer);
  cycles=Math.max(cycles,targetCycles);
  root.dataset.cycles=String(cycles);
  runBootReveal();
 }

 function runBootReveal(){
  phase='revealing';root.dataset.phase=phase;renderBootIris(0);root.style.background='transparent';window.dispatchEvent(new Event('mv33:intro-reveal'));
  const label=logo?.querySelector('.mv-loader-label');
  if(label)label.style.opacity='0';
  const duration=reduced()?180:550,start=performance.now();cancelAnimationFrame(frame);
  const tick=now=>{
   if(phase!=='revealing')return;
   const t=Math.max(0,Math.min(1,(now-start)/duration));
   if(reduced())root.style.opacity=String(1-t);else renderBootIris(t);
   if(t<1)frame=requestAnimationFrame(tick);
   else{
    phase='complete';root.dataset.phase=phase;root.style.visibility='hidden';root.style.opacity='1';
    root.style.pointerEvents='none';root.setAttribute('aria-hidden','true');
    if(label)label.style.display='none';
    getLoaderAnimations().forEach(a=>a.pause());
    window.dispatchEvent(new Event('mv33:intro-complete'));
   }
  };
  frame=requestAnimationFrame(tick);
 }

 function lockCyclesAndReveal(minCycles){
  if(!root||phase!=='ready')return;
  if(reduced()){runBootReveal();return;}
  const anims=getLoaderAnimations();
  const master=getMasterAnimation();
  const elapsed=Number(master?.currentTime ?? (performance.now()-startedAt));
  const targetCycles=Math.max(minCycles,Math.ceil(Math.max(1,elapsed-BOUNDARY_EPS_MS)/CYCLE_MS));
  root.dataset.targetCycles=String(targetCycles);
  const remaining=Math.max(0,targetCycles*CYCLE_MS-elapsed);
  let locked=false;
  for(const a of anims){
   try{a.effect?.updateTiming({iterations:targetCycles,fill:'forwards'});locked=true;}catch{}
  }
  if(locked&&master){
   master.finished.then(()=>finishReady(targetCycles)).catch(()=>{});
  }
  clearTimeout(timer);
  timer=setTimeout(()=>finishReady(targetCycles),remaining+(locked?90:0));
 }

 /* Unified in-app single-digit "3" orange zoom-in transition with nested live-animating MV emblem
    (1:1 choreography with landonorris.com page-transition.riv + nested ln-logo 2). */
 function routeCover(options={}){
  if(!root)mount();
  ensureRouteLayer();
  cancelAnimationFrame(frame);clearTimeout(timer);clearTimeout(helmetGateTimer);settleCover();
  mode='route';phase='route-covering';root.dataset.phase=phase;root.dataset.mode='route';
  if(options.handoff){
   try{sessionStorage.setItem(HANDOFF_KEY,String(Date.now()));}catch{}
  }
  if(shade)shade.style.opacity='0';
  root.style.visibility='visible';root.style.opacity='1';root.style.background='transparent';
  root.style.pointerEvents='auto';root.removeAttribute('aria-hidden');

  if(logo){
   const label=logo.querySelector('.mv-loader-label');
   if(label){label.style.opacity='0';label.style.display='none';}
   // Start the shared MV logo cycle IMMEDIATELY so it is already animating when it emerges inside "3".
   setLogoTransform(0.06,0);
   ensureLogoPlaying(true);
  }

  const w=innerWidth,h=innerHeight;
  const svg=routeLayer.querySelector('.mv-route-svg');
  const zoomG=routeLayer.querySelector('.mv-route-zoom-group');
  const curtain=routeLayer.querySelector('.mv-route-curtain');
  const hole=routeLayer.querySelector('.mv-route-hole');
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  routeLayer.style.display='block';
  hole.style.opacity='0';

  if(reduced()){
   zoomG.style.display='none';curtain.style.opacity='0';
   const dur=140,st=performance.now();
   return new Promise(resolve=>{
    coverResolve=resolve;
    const tick=now=>{
     if(phase!=='route-covering'){settleCover();return;}
     const t=Math.max(0,Math.min(1,(now-st)/dur));
     curtain.style.opacity=String(t);
     setLogoTransform(ROUTE_LOGO_SCALE,t);
     if(t<1)frame=requestAnimationFrame(tick);
     else{showOrangeCurtainHold();phase='route-hold';root.dataset.phase=phase;settleCover();}
    };
    tick(st);
   });
  }

  zoomG.style.display='block';
  curtain.style.opacity='0';
  const baseScale=Math.min(w*.22,190)/112;
  // Scale so the solid middle crossbar of "3" at (56, 66) swallows 100% of the viewport cleanly.
  const endScale=Math.hypot(w,h)/8;
  const coverMs=440,start=performance.now();

  return new Promise(resolve=>{
   coverResolve=resolve;
   const tick=now=>{
    if(phase!=='route-covering'){settleCover();return;}
    const elapsed=Math.max(0,now-start);
    const t=Math.max(0,Math.min(1,elapsed/coverMs));
    const grow=Math.pow(t,2.3);
    const scale=baseScale*Math.exp(Math.log(endScale/baseScale)*grow);
    const ay=70-4*Math.min(1,t*1.4);
    zoomG.setAttribute('transform',`translate(${w/2} ${h/2}) scale(${scale}) translate(-56 ${-ay})`);
    root.dataset.coverProgress=t.toFixed(3);

    // Nested live MV logo emerges inside "3"'s crossbar at t=0.22 while outgoing page is still visible,
    // scaling smoothly to ROUTE_LOGO_SCALE by t=0.88 and continuing uninterrupted into page-load-state hold.
    if(t>=0.22){
     const lp=Math.max(0,Math.min(1,(t-0.22)/0.66));
     const lEase=1-Math.pow(1-lp,3);
     const lScale=0.06+(ROUTE_LOGO_SCALE-0.06)*lEase;
     const lOpacity=Math.min(1,lp/0.25);
     setLogoTransform(lScale,lOpacity);
    }

    if(t<1){
     frame=requestAnimationFrame(tick);
    }else{
     phase='route-hold';root.dataset.phase=phase;root.dataset.coverProgress='1.000';
     zoomG.style.display='none';
     curtain.style.opacity='1';
     setLogoTransform(ROUTE_LOGO_SCALE,1);
     settleCover();
    }
   };
   tick(start);
  });
 }

 /* Knockout "3" iris zoom-out through the MV33 Orange curtain (1:1 parity with landonorris.com H$()). */
 function routeReveal(options={}){
  if(!root)return;
  if(document.getElementById('helmet-edition')&&window.mvHelmetPage?.state!=='ready'&&window.mvHelmetPage?.state!=='fallback'&&!options.force){
   if(root.dataset.waitingHelmet==='1')return;
   root.dataset.waitingHelmet='1';
   const resume=()=>{clearTimeout(helmetGateTimer);delete root.dataset.waitingHelmet;routeReveal({...options,force:true});};
   window.addEventListener('mv33:helmet-page-ready',resume,{once:true});
   helmetGateTimer=setTimeout(resume,8000);
   return;
  }
  ensureRouteLayer();
  cancelAnimationFrame(frame);clearTimeout(timer);settleCover();
  phase='route-revealing';root.dataset.phase=phase;
  root.style.background='transparent';
  const w=innerWidth,h=innerHeight;
  const svg=routeLayer.querySelector('.mv-route-svg');
  const zoomG=routeLayer.querySelector('.mv-route-zoom-group');
  const curtain=routeLayer.querySelector('.mv-route-curtain');
  const hole=routeLayer.querySelector('.mv-route-hole');
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  routeLayer.style.display='block';
  zoomG.style.display='none';
  curtain.style.opacity='1';
  const initial=Math.min(w*.05,40)/112;
  const endScale=Math.hypot(w,h)/5;
  const duration=reduced()?160:500,start=performance.now();
  window.dispatchEvent(new Event('mv33:route-reveal'));

  const tick=now=>{
   if(phase!=='route-revealing')return;
   const t=Math.max(0,Math.min(1,(now-start)/duration));
   if(reduced()){
    curtain.style.opacity=String(1-t);
    if(logo)logo.style.opacity=String(1-t);
   }else{
    const eased=t*t*t;
    const scale=initial*Math.exp(Math.log(endScale/initial)*eased);
    hole.style.opacity='1';
    hole.setAttribute('transform',transform3(scale,w/2,h/2));
    if(logo)logo.style.opacity=String(Math.max(0,1-t*5.5));
    root.dataset.progress=t.toFixed(3);
   }
   if(t<1){
    frame=requestAnimationFrame(tick);
   }else{
    phase='complete';mode='idle';root.dataset.phase=phase;
    routeLayer.style.display='none';
    hole.style.opacity='0';curtain.style.opacity='0';
    if(logo){setLogoTransform(1,0);getLoaderAnimations().forEach(a=>a.pause());}
    root.style.visibility='hidden';root.style.opacity='1';
    root.style.pointerEvents='none';root.setAttribute('aria-hidden','true');
    window.dispatchEvent(new Event('mv33:route-complete'));
   }
  };
  frame=requestAnimationFrame(tick);
 }

 function reveal(options={}){
  if(!root)return;
  if(mode==='route'||phase==='route-covering'||phase==='route-hold'){
   routeReveal(options);
   return;
  }
  if(['ready','revealing','complete'].includes(phase))return;
  const minCycles=typeof options.minCycles==='number'?options.minCycles:MIN_CYCLES;
  if(document.getElementById('helmet-edition')&&window.mvHelmetPage?.state!=='ready'&&window.mvHelmetPage?.state!=='fallback'&&!options.force){
   if(root.dataset.waitingHelmet==='1')return;
   root.dataset.waitingHelmet='1';
   const resume=()=>{clearTimeout(helmetGateTimer);delete root.dataset.waitingHelmet;reveal({...options,force:true});};
   window.addEventListener('mv33:helmet-page-ready',resume,{once:true});
   helmetGateTimer=setTimeout(resume,8000);
   return;
  }
  phase='ready';root.dataset.phase=phase;
  lockCyclesAndReveal(minCycles);
 }

 async function bootCover(){
  if(!root)mount();
  cancelAnimationFrame(frame);clearTimeout(timer);clearTimeout(helmetGateTimer);settleCover();
  mode='boot';root.dataset.mode='boot';
  if(routeLayer)routeLayer.style.display='none';
  if(logo){
   const label=logo.querySelector('.mv-loader-label');
   if(label){label.style.display='';label.style.opacity='1';}
   setLogoTransform(1,1);
   ensureLogoPlaying(true);
  }
  root.style.cssText=`visibility:visible;pointer-events:auto;background:${BG_ORANGE}`;
  root.removeAttribute('aria-hidden');
  startedAt=performance.now();cycles=0;root.dataset.cycles='0';delete root.dataset.targetCycles;
  phase='loading';root.dataset.phase=phase;renderBootIris(0);
 }

 window.addEventListener('resize',()=>{
  if(!root)return;
  if(['loading','ready'].includes(phase))renderBootIris(0);
  else if(phase==='route-hold')showOrangeCurtainHold();
 });

 window.mv33Transition={
  mount,reveal,cover:routeCover,routeCover,routeReveal,bootCover,
  CYCLE_MS,MIN_CYCLES,
  get phase(){return phase;},
  get mode(){return mode;},
  get cycles(){return cycles;},
  get elapsed(){return performance.now()-startedAt;}
 };
})();

/* Shared cross-page MV33 view enhancements (idempotent across Taxi.js SPA swaps).
   Strictly mirrors landonorris.com page relationships: no custom modal overlays;
   all page links route through Taxi.js SPA + unified MV33 Orange #3 transitions. */
(() => {
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 let signaturePairs=[],logoPairs=[];

 // Same-page nav links smoothly close menu & scroll to top; in-page hash links (#track-vis, #calendar-upcoming) smooth scroll via Lenis.
 document.addEventListener('click',e=>{
  const link=e.target.closest('a[href]');if(!link)return;
  const href=link.getAttribute('href')||'';
  if(href.startsWith('#')&&href.length>1){
   const target=document.querySelector(href);
   if(target){
    e.preventDefault();e.stopImmediatePropagation();
    window.closeNavigation?.();
    if(window.lenis)window.lenis.scrollTo(target,{duration:1});
    else target.scrollIntoView({behavior:motion.matches?'auto':'smooth'});
   }
   return;
  }
  if(href==='#')return;
  const norm=p=>(p||'').replace(/\/+$/,'')||'/';
  try{
   const url=new URL(link.href,location.href);
   if(url.origin===location.origin&&norm(url.pathname)===norm(location.pathname)&&url.search===location.search){
    e.preventDefault();e.stopImmediatePropagation();
    window.lenis?.scrollTo(0,{duration:1});
    window.closeNavigation?.();
   }
  }catch{}
 },true);

 function mountViewEnhancements(){
  // Sync body subpage marker, active nav aria-current, and initial top-of-page nav theme across SPA swaps.
  const norm=p=>(p||'').replace(/\/+$/,'')||'/';
  const curPath=norm(location.pathname);
  const route=location.pathname.replace(/^\/+|\/+$/g,'');
  if(route)document.body.dataset.mvSubpage=route==='404.html'?'404':route;
  else delete document.body.dataset.mvSubpage;

  document.querySelectorAll('.nav a[href], .nav-menu a[href], .is-footer a[href]').forEach(a=>{
   const href=a.getAttribute('href')||'';
   if(!href.startsWith('/'))return;
   const match=norm(href)===curPath;
   a.classList.toggle('w--current',match);
   if(match)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  });

  const firstThemeEl=document.querySelector('[data-taxi-view][data-nav-theme-target], [data-taxi-view] [data-nav-theme-target]');
  const navEl=document.querySelector('.nav');
  if(navEl&&firstThemeEl&&scrollY<=10)navEl.dataset.navTheme=firstThemeEl.dataset.navThemeTarget;

  // Ensure Rive signature canvases have their MV signature SVG overlay.
  document.querySelectorAll('canvas[data-rive-file="signature"]').forEach(c=>{
   c.style.opacity='0';
   if(!c.parentElement.querySelector('.mv-signature-overlay')){
    const img=document.createElement('img');
    img.src='/max/signature-orange.svg';img.alt='Max Verstappen signature';img.className='mv-signature-overlay';
    c.parentElement.style.position='relative';c.parentElement.append(img);
   }
  });
  signaturePairs=[...document.querySelectorAll('canvas[data-rive-file="signature"]')].map(c=>[c,c.parentElement.querySelector('.mv-signature-overlay')]);
  logoPairs=[...document.querySelectorAll('canvas[data-rive-ln4]')].map(c=>[c,c.parentElement.querySelector('.mv-logo-overlay')]);

  // Bind helmet archive card hover/focus worn-photo reveal (Home, On Track, /helmets/).
  const archiveItems=[...document.querySelectorAll('[data-mv-worn]')];
  window.mvHelmetArchive={items:archiveItems};
  archiveItems.forEach(item=>{
   if(item.dataset.mvArchiveBound==='1')return;
   item.dataset.mvArchiveBound='1';
   const image=item.querySelector('.helmet-grid-item-reveal-img');
   const windowEl=item.querySelector('.mv-helmet-reveal-window');
   const photo=item.querySelector('.mv-helmet-reveal-photo');
   if(!image||!windowEl||!photo)return;
   let hovered=false,ready=false,preparing,player,photoPlayer;
   const duration=650;
   item.dataset.revealState='closed';item.dataset.revealReady='false';
   const intended=()=>hovered||item.matches(':focus-visible');
   function update(){
    if(!ready)return;
    const openState=intended(),time=Math.max(0,Math.min(duration,player.currentTime||0));
    item.dataset.revealActive=String(openState);
    if(motion.matches||(openState&&time>=duration)||(!openState&&time<=0)){
     for(const animation of [player,photoPlayer]){animation.pause();animation.currentTime=openState?duration:0;}
     item.dataset.revealState=openState?'open':'closed';return;
    }
    photoPlayer.currentTime=time;
    for(const animation of [player,photoPlayer]){animation.updatePlaybackRate(openState?1:-1);animation.play();}
    item.dataset.revealState=openState?'opening':'closing';
   }
   function prepare(){
    if(preparing)return preparing;
    preparing=(async()=>{
     try{
      await image.decode();
      const options={duration,easing:'cubic-bezier(.65,0,.25,1)',fill:'both'};
      player=windowEl.animate([{transform:'translate3d(0,-100%,0)'},{transform:'translate3d(0,0,0)'}],options);
      photoPlayer=photo.animate([{transform:'translate3d(0,100%,0)'},{transform:'translate3d(0,0,0)'}],options);
      for(const animation of [player,photoPlayer]){animation.pause();animation.currentTime=0;}
      player.onfinish=()=>{item.dataset.revealState=player.currentTime>=duration-1?'open':'closed';};
      ready=true;item.dataset.revealReady='true';update();
     }catch{item.dataset.revealState='unavailable';}
    })();return preparing;
   }
   item.addEventListener('pointerenter',event=>{if(event.pointerType==='touch')return;hovered=true;prepare();update();});
   item.addEventListener('pointerleave',()=>{hovered=false;update();});
   item.addEventListener('focus',()=>{prepare();update();});
   item.addEventListener('blur',update);
   motion.addEventListener('change',update);
   item._mvPrepare=prepare;
  });
  // Defer decoding of lazy worn photos until helmet archive approaches viewport (0 KB cold-boot blocking).
  const archiveRoot=document.querySelector('.home-helmets');
  if(archiveRoot&&archiveItems.length&&!archiveRoot.dataset.mvObserved){
   archiveRoot.dataset.mvObserved='1';
   if('IntersectionObserver' in window){
    const io=new IntersectionObserver(entries=>{
     if(entries.some(e=>e.isIntersecting)){
      io.disconnect();
      archiveItems.forEach(it=>it._mvPrepare?.());
     }
    },{rootMargin:'500px 0px'});
    io.observe(archiveRoot);
   }else{
    archiveItems.forEach(it=>it._mvPrepare?.());
   }
  }
 }

 mountViewEnhancements();
 window.addEventListener('page-transition-end',mountViewEnhancements);
 window.addEventListener('popstate',()=>setTimeout(mountViewEnhancements,60));

 function syncArtwork(){
  const navEl=document.querySelector('.nav');
  if(navEl&&scrollY<=10){
   const topView=document.querySelector('[data-taxi-view]');
   const topTarget=topView?.getAttribute('data-nav-theme-target')||topView?.querySelector('[data-nav-theme-target]')?.getAttribute('data-nav-theme-target');
   if(topTarget&&navEl.dataset.navTheme!==topTarget)navEl.dataset.navTheme=topTarget;
  }
  document.documentElement.dataset.mvNavTheme=navEl?.dataset.navTheme||'dark';
  document.documentElement.dataset.mvAtEnd=String(scrollY+innerHeight>=document.documentElement.scrollHeight-3&&document.querySelector('button[data-nav-ham]')?.getAttribute('aria-expanded')!=='true');
  for(const [c,logo] of logoPairs){
   if(!logo)continue;
   const active=c.riveInputs?.find(i=>i.name==='logo-active')?.value??scrollY<=10;
   const value=String(active);
   if(logo.dataset.active!==value)logo.dataset.active=value;
  }
  for(const [c,img] of signaturePairs){
   if(!img)continue;
   const input=c.riveInputs?.find(i=>i.name==='scroll');
   const scrollSignature=c.getAttribute('data-rive-state-machine')==='signature_scroll';
   const progress=scrollSignature?(input?Math.min(1,input.value/700):0):1;
   img.style.opacity=String(Math.min(1,progress*4));
   img.style.clipPath=`inset(0 ${(1-progress)*100}% 0 0)`;
  }
  requestAnimationFrame(syncArtwork);
 }
 requestAnimationFrame(syncArtwork);
 window.mv33Errors ??=[];
})();

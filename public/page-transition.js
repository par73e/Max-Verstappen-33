/* Taxi.js in engine.js handles all SPA routes in-place with zero reload.
   Standalone 3D ES-module helmet edition pages (/helmets/season-2023/, /helmets/zandvoort-2024/)
   use sessionStorage handoff with the exact same MV33 Orange "3" + live MV logo transition. */
(() => {
 const STANDALONE_RE=/^\/helmets\/(season-2023|zandvoort-2024)\/?$|^\/(assets|404)\.html$/;
 const isStandalone=pathname=>STANDALONE_RE.test(pathname);

 document.addEventListener('click',async event=>{
  const link=event.target.closest('a[href]');
  if(!link||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||link.hasAttribute('download')||(link.target&&link.target!=='_self')||link.dataset.mvPanel)return;
  const url=new URL(link.href,location.href);
  if(url.origin!==location.origin)return;
  const norm=p=>p==='/'?'/':p.replace(/\/+$/,'');
  if(norm(url.pathname)===norm(location.pathname)&&url.search===location.search)return;

  // Only intercept when leaving OR entering a standalone runtime page (e.g., 3D ES-module viewer);
  // all other internal routes flow directly into Taxi.js SPA router (EL -> swap -> H$).
  if(!isStandalone(location.pathname)&&!isStandalone(url.pathname))return;

  event.preventDefault();
  event.stopImmediatePropagation();
  const tr=window.mv33Transition;
  if(tr&&tr.phase&&tr.phase!=='complete'&&tr.phase!=='idle')return;
  window.closeNavigation?.();
  if(tr?.routeCover){
   await tr.routeCover({handoff:true});
   if(tr.phase&&tr.phase!=='route-hold'){
    try{sessionStorage.removeItem('mv33:route-handoff');}catch{}
    return;
   }
  }
  location.href=url.href;
 },true);

 window.addEventListener('pageshow',event=>{
  if(event.persisted){
   try{sessionStorage.removeItem('mv33:route-handoff');}catch{}
   if(window.mv33Transition&&window.mv33Transition.phase!=='complete'){
    window.mv33Transition.reveal();
   }
  }
 });
})();
